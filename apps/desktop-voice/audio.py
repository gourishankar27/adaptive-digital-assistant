"""One local utterance. The only optional native packages are pinned speech wheels."""

import importlib.util
from array import array
from importlib.metadata import version
from pathlib import Path


def collect(frames, active):
    utterance = bytearray()
    quiet = 0
    spoken = 0
    for i, frame in enumerate(frames):
        if not active() or i >= 2949 or len(frame) != 640:
            break
        utterance.extend(frame)
        samples = array("h", frame)
        if sum(v * v for v in samples) > 320 * 320**2:
            quiet = 0
            spoken += 1
        else:
            quiet += 1
        if spoken >= 8 and quiet >= 90:
            return utterance
        if spoken < 8 and i >= 399:
            break
    utterance[:] = bytes(len(utterance))
    return None


class Speech:
    def __init__(self, models, whisper=None):
        if version("sherpa-onnx") != "1.13.8":
            raise ValueError("Version mismatch")
        import sherpa_onnx as sh

        # Only the hash checker and standalone offline audio adapter are shared.
        path = Path(__file__).resolve().parents[2] / "src/ada/speech_native.py"
        spec = importlib.util.spec_from_file_location("local_pcm", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.asr = module.recognizer("zipformer", models)
        self.dictation = module.recognizer("whisper-onnx", whisper) if whisper else None
        kws = module.pack(models, "kws")
        self.engine = sh.KeywordSpotter(
            str(kws / "tokens.txt"),
            *(
                str(kws / (k + "-epoch-12-avg-2-chunk-16-left-64.int8.onnx"))
                for k in ("encoder", "decoder", "joiner")
            ),
            keywords_file=str(kws / "keywords.txt"),
            keywords_threshold=0.5,
            num_trailing_blanks=8,
        )
        self.module, self.models = module, models

    def cue(self):
        # An optional public cue never uses a reply or personal text.
        import winsound

        winsound.Beep(760, 125)

    def wake(self, frames, active):
        import numpy as np

        stream = self.engine.create_stream()
        for frame in frames:
            if not active():
                return False
            samples = np.frombuffer(frame, dtype="<i2").astype(np.float32) / 32768.0
            try:
                stream.accept_waveform(16000, samples)
                while self.engine.is_ready(stream):
                    self.engine.decode_stream(stream)
                if self.engine.get_result(stream):
                    return True
            finally:
                samples.fill(0)
        return False

    def capture(self, frames, active, *, manual=False):
        data = collect(frames, active)
        if not data:
            raise ValueError("No complete utterance")
        try:
            if not active():
                raise ValueError("Stopped")
            if manual and self.dictation is not None:
                if len(data) > 30 * 32000:
                    raise ValueError("Use a shorter reviewed turn")
                text = self.dictation(data).strip()
            else:
                text = self.asr(data).strip()
            if not text or len(text) > 4000 or not active():
                raise ValueError("Use the keyboard")
            return text, len(data) // 32
        finally:
            data[:] = bytes(len(data))
