"""CPU replay of synthetic wake streams. Never opens a microphone or stores audio."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import sherpa_onnx as sherpa

from ada.speech_native import pack, synthesizer
from ada.wake_trial import PROFILES, checked_terms, report


def detector(folder, name, root):
    kws = pack(folder, "kws")
    vocab = {
        line.split()[0]
        for line in (kws / "tokens.txt").read_text(encoding="utf8").splitlines()
        if line.strip()
    }
    words = root / (name + ".txt")
    words.write_text(checked_terms(name, vocab) + "\n", encoding="utf8", newline="\n")
    _, blanks, threshold = PROFILES[name]
    engine = sherpa.KeywordSpotter(
        str(kws / "tokens.txt"),
        *(
            str(kws / (kind + "-epoch-12-avg-2-chunk-16-left-64.int8.onnx"))
            for kind in ("encoder", "decoder", "joiner")
        ),
        keywords_file=str(words),
        keywords_threshold=threshold,
        num_trailing_blanks=blanks,
    )

    def test(samples):
        stream = engine.create_stream()
        count = 0
        for start in range(0, len(samples), 320):
            stream.accept_waveform(16000, samples[start : start + 320])
            while engine.is_ready(stream):
                engine.decode_stream(stream)
            if engine.get_result(stream):
                count += 1
                engine.reset_stream(stream)
        return count

    return test


def run(folder, scratch):
    tts = synthesizer(folder)

    def say(line, voice, speed=1.0):
        audio = tts.generate(line, sid=voice, speed=speed)
        return np.interp(
            np.arange(0, len(audio.samples), audio.sample_rate / 16000),
            np.arange(len(audio.samples)),
            np.asarray(audio.samples),
        )

    rng = np.random.default_rng(38)
    profiles = {k: detector(folder, k, scratch) for k in PROFILES}
    rooms = ("clear", "soft", "noise", "echo", "far")
    rows = {k: {r: [0, 0] for r in rooms} for k in profiles}
    pauses = {k: {"continuous": 0, "pause": 0} for k in profiles}
    false = dict.fromkeys(profiles, 0)
    seconds = 0

    def test(x):
        samples = np.concatenate((np.zeros(8000), x, np.zeros(20000))).astype(np.float32)
        return {k: fn(samples) for k, fn in profiles.items()}, len(samples) / 16000

    for voice in (1, 2):
        for speed in (0.84, 0.92, 1.0, 1.08, 1.16):
            for pause, x in [
                ("continuous", say("Hello Ada what time is it", voice, speed)),
                (
                    "pause",
                    np.concatenate(
                        (
                            say("Hello Ada", voice, speed),
                            np.zeros(8000),
                            say("what time is it", voice, speed),
                        )
                    ),
                ),
            ]:
                for room, signal in zip(
                    rooms,
                    (
                        x,
                        x * 0.18,
                        x + rng.normal(0, 0.012, len(x)),
                        x + 0.42 * np.roll(x, 1400),
                        x * 0.16 + rng.normal(0, 0.006, len(x)),
                    ),
                    strict=True,
                ):
                    detections, _ = test(signal)
                    for name, n in detections.items():
                        rows[name][room][0] += int(n > 0)
                        rows[name][room][1] += 1
                        pauses[name][pause] += int(n > 0)
        for phrase in (
            "hello there",
            "hello data",
            "yellow paper",
            "hello Ava",
            "see you later",
            "Ada",
            "what did you say",
        ):
            found, length = test(say(phrase, voice))
            seconds += length
            for name, n in found.items():
                false[name] += n
    return {
        k: dict(profile=k, pause=pauses[k], **report(rows[k], false[k], seconds)) for k in profiles
    }


if __name__ == "__main__":
    with TemporaryDirectory() as scratch:
        print(json.dumps(run(Path(sys.argv[1]), Path(scratch)), indent=2))
