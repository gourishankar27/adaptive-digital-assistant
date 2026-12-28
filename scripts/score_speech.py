"""Run with the isolated Windows worker, from a synthetic validation tree only."""

import ctypes
import json
import sys
from pathlib import Path

import numpy as np

from ada.speech_native import recognizer, synthesizer
from ada.speech_score import NAMES, benchmark, corpus


def peak():
    counters = (ctypes.c_size_t * 12)()
    ctypes.c_uint32.from_buffer(counters).value = ctypes.sizeof(counters)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(-1), ctypes.byref(counters), ctypes.sizeof(counters)
    ):
        raise OSError("peak unavailable")
    return round(counters[1] / 1048576, 1)


def main(pack, models):
    tts = synthesizer(pack)

    def render(case):
        if not case.reference:
            return bytearray(64000)
        held = case.split == "held"
        pieces = []
        for part in case.reference.split(", "):
            result = tts.generate(part, sid=2 if held else 1, speed=1.05 if held else 0.96)
            if pieces:
                pieces.append(np.zeros(9600))
            samples = np.asarray(result.samples)
            pieces.append(
                np.interp(
                    np.arange(0, len(samples), result.sample_rate / 16000),
                    np.arange(len(samples)),
                    samples,
                )
            )
        data = np.concatenate([*pieces, np.zeros(8000)])
        if case.kind == "noise":
            data += np.random.default_rng(37 + int(held)).normal(0, 0.018, len(data))
        return bytearray((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())

    fast = recognizer("faster-whisper", models)
    engines = {
        "phone-model-on-cpu": recognizer("zipformer", pack),
        "whisper-onnx": recognizer("whisper-onnx", models),
        "int8": fast,
        "int8-hints": lambda x: fast(x, NAMES),
    }
    print(
        json.dumps(
            benchmark(
                corpus(),
                render,
                {k: lambda data, f=f: (f(data), peak()) for k, f in engines.items()},
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
