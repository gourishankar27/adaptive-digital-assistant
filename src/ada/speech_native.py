"""Loaded only in the isolated offline speech environment. No automatic model fetch."""

import hashlib
import json
import os
from pathlib import Path

FAST = {
    "config.json": "14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5",
    "model.bin": "1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a",
    "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
    "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
}
BASE = {
    "tiny.en-decoder.onnx": "54d5a5fd2a757175aeb70a837a8404fc9c31b659610724694f5a0e2c51715f94",
    "tiny.en-encoder.onnx": "dc7de696432d97a3d64387800b230ac69d18e5e4efea0eec0613209dd8b7b0c9",
    "tiny.en-tokens.txt": "306cd27f03c1a714eca7108e03d66b7dc042abe8c258b44c199a7ed9838dd930",
}
# Included in the pinned faster-whisper wheel. Never fetch a separate VAD model.
VAD = {
    "silero_vad_v6.onnx": "4cbf549b8326f60f80f2536d9eefeb450a9abe83365a098031c89719f1be17d2",
}
CATALOGUE = "403b9e4b16a87eedaec87bcd5219c02f7f2bc44e274092fc2a237cc0a9036038"


def verify(folder, hashes):
    for name, expected in hashes.items():
        file = folder / name
        if not file.resolve().is_relative_to(folder.resolve()):
            raise ValueError("invalid artifact")
        with file.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("invalid artifact")


def pack(folder, group):
    verify(folder, {"catalogue.json": CATALOGUE})
    rows = json.loads((folder / "catalogue.json").read_bytes())["files"]
    files = {r["path"]: r["sha256"] for r in rows if r["path"].startswith(group + "/")}
    if {
        p.relative_to(folder).as_posix() for p in (folder / group).rglob("*") if p.is_file()
    } != set(files):
        raise ValueError("unverified pack")
    verify(folder, files)
    return folder / group


def synthesizer(folder: Path):
    import sherpa_onnx as s

    base = pack(folder, "tts")
    data = s.OfflineTtsKokoroModelConfig(
        model=str(base / "model.onnx"),
        voices=str(base / "voices.bin"),
        tokens=str(base / "tokens.txt"),
        data_dir=str(base / "espeak-ng-data"),
    )
    return s.OfflineTts(
        s.OfflineTtsConfig(
            model=s.OfflineTtsModelConfig(kokoro=data, num_threads=2), max_num_sentences=1
        )
    )


def transcribe_review(engine, samples, vocabulary):
    """Filter long gaps only in finished dictation. Short commands keep the original path."""
    terms = ", ".join(vocabulary)[:240] or None
    segments, _ = engine.transcribe(
        samples,
        language="en",
        beam_size=1,
        condition_on_previous_text=False,
        hotwords=terms,
        vad_filter=len(samples) >= 10 * 16000,
        vad_parameters={"min_silence_duration_ms": 3000, "speech_pad_ms": 550},
    )
    return " ".join(p.text.strip() for p in segments).strip()


def recognizer(kind, folder):
    import numpy as np
    import sherpa_onnx as s

    if kind == "faster-whisper":
        os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
        from faster_whisper import WhisperModel
        from faster_whisper.utils import get_assets_path

        verify(folder, FAST)
        verify(Path(get_assets_path()), VAD)
        if (folder / "preprocessor_config.json").exists():
            raise ValueError("unexpected model configuration")
        engine = WhisperModel(
            str(folder), device="cpu", compute_type="int8", cpu_threads=2, local_files_only=True
        )
    elif kind == "whisper-onnx":
        verify(folder, BASE)
        engine = s.OfflineRecognizer.from_whisper(
            str(folder / "tiny.en-encoder.onnx"),
            str(folder / "tiny.en-decoder.onnx"),
            str(folder / "tiny.en-tokens.txt"),
            num_threads=2,
        )
    elif kind == "zipformer":
        folder = pack(folder, "asr")
        engine = s.OnlineRecognizer.from_transducer(
            str(folder / "tokens.txt"),
            *(
                str(folder / (k + "-epoch-99-avg-1.int8.onnx"))
                for k in ("encoder", "decoder", "joiner")
            ),
            model_type="zipformer",
            enable_endpoint_detection=True,
            rule1_min_trailing_silence=8,
            rule2_min_trailing_silence=2,
            rule3_min_utterance_length=30,
        )
    else:
        raise ValueError("unsupported engine")

    def run(data, vocabulary=()):
        samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
        try:
            if kind == "faster-whisper":
                return transcribe_review(engine, samples, vocabulary)
            stream = engine.create_stream()
            stream.accept_waveform(16000, samples)
            if kind == "zipformer":
                stream.input_finished()
                while engine.is_ready(stream):
                    engine.decode_stream(stream)
                return engine.get_result(stream)
            engine.decode_stream(stream)
            return stream.result.text
        finally:
            samples.fill(0)

    return run


def guard_worker():
    import sys

    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2", MKL_NUM_THREADS="1")

    def local_only(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system"}:
            raise PermissionError()

    sys.addaudithook(local_only)


def main():
    import sys

    guard_worker()

    request = json.loads(sys.stdin.buffer.readline(12000))
    folder = Path(sys.argv[1])
    if request["task"] == "synthesize":
        import base64

        import numpy as np

        phrase = request["meta"]
        if not isinstance(phrase, str) or not 1 <= len(phrase) <= 200:
            raise ValueError()
        result = synthesizer(folder).generate(phrase, sid=1, speed=1.0)
        if result.sample_rate != 24000 or len(result.samples) > 576000:
            raise ValueError()
        data = (np.clip(result.samples, -1, 1) * 32767).astype("<i2")
        try:
            print(json.dumps(dict(pcm=base64.b64encode(data).decode())))
        finally:
            data.fill(0)
        return
    if request["task"] != "recognize":
        raise ValueError("unknown operation")
    data = bytearray(sys.stdin.buffer.read(9600001))
    try:
        if not 32 <= len(data) <= 9600000 or len(data) % 32:
            raise ValueError("invalid size")
        run = recognizer("faster-whisper", folder)
        result = run(data, request["meta"])
        if not result or len(result) > 4000:
            raise ValueError("review unavailable")
        print(json.dumps(dict(text=result)))
    finally:
        data[:] = bytes(len(data))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(1) from None
