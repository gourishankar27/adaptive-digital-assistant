"""Score the owner's own recordings against the phone's wake settings. Local and read-only.

Run with the isolated speech environment (docs/LAPTOP-SPEECH.md):
  python scripts/score_wake_recordings.py <verified speech-models folder> <recordings folder>
The recordings folder must be outside this repository. Nothing is copied, uploaded or saved.
"""

import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import sherpa_onnx as sherpa

from ada.speech_native import pack
from ada.wake_recordings import (
    SETTINGS,
    distinct,
    drain_keywords,
    keyword_lines,
    parse_name,
    summarise,
)

AUDIO = {".m4a", ".wav", ".mp3", ".aac", ".flac", ".ogg", ".3gp", ".mp4"}


def load(path):
    import av

    parts = []
    with av.open(str(path)) as source:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in source.decode(audio=0):
            parts += [out.to_ndarray().reshape(-1) for out in resampler.resample(frame)]
        parts += [out.to_ndarray().reshape(-1) for out in resampler.resample(None)]
    return np.concatenate(parts).astype(np.float32) / 32768.0


def models(folder):
    kws = pack(folder, "kws")
    kinds = ("encoder", "decoder", "joiner")
    files = [str(kws / f"{k}-epoch-12-avg-2-chunk-16-left-64.int8.onnx") for k in kinds]
    return str(kws / "tokens.txt"), files


def spotter(tokens, files, scratch, name):
    blanks, threshold = SETTINGS[name]
    words = scratch / "words.txt"
    words.write_text("\n".join(keyword_lines(name)) + "\n", encoding="utf8", newline="\n")
    return sherpa.KeywordSpotter(
        tokens,
        *files,
        keywords_file=str(words),
        num_threads=2,
        keywords_threshold=threshold,
        num_trailing_blanks=blanks,
    )


def detections(engine, samples, *, staggered=False):
    stream, hits = engine.create_stream(), []
    offset = engine.create_stream() if staggered else None
    if offset is not None:
        offset.accept_waveform(16000, np.zeros(2560, np.float32))
        drain_keywords(engine, offset, blended_only=True)
    tail = np.concatenate((samples, np.zeros(16000, np.float32)))
    for start in range(0, len(tail), 320):
        block = tail[start : start + 320]
        stream.accept_waveform(16000, block)
        found = drain_keywords(engine, stream)
        if offset is not None:
            offset.accept_waveform(16000, block)
            second = drain_keywords(engine, offset, blended_only=True)
            found = (found or second) and (not hits or start / 16000 - hits[-1] >= 1)
        if found:
            hits.append(start / 16000)
    return hits


def heard(tokens, files, samples):
    """How the small wake model spells each phrase. Used only for files that hold the wake phrase."""
    engine = sherpa.OnlineRecognizer.from_transducer(
        tokens,
        *files,
        num_threads=2,
        model_type="zipformer2",
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=1.0,
        rule2_min_trailing_silence=0.8,
        rule3_min_utterance_length=8,
    )
    stream, words = engine.create_stream(), Counter()
    tail = np.concatenate((samples, np.zeros(24000, np.float32)))
    for start in range(0, len(tail), 1600):
        stream.accept_waveform(16000, tail[start : start + 1600])
        while engine.is_ready(stream):
            engine.decode_stream(stream)
        if engine.is_endpoint(stream):
            text = engine.get_result(stream).strip()
            if text:
                words[text] += 1
            engine.reset(stream)
    return words


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    folder, root = Path(argv[1]), Path(argv[2])
    repository = Path(__file__).resolve().parents[1]
    if not root.is_dir() or str(root).startswith(("//", "\\\\")):
        print("Choose a local folder of recordings.")
        return 2
    if root.resolve().is_relative_to(repository):
        print("Keep voice recordings outside this repository, because the repository is public.")
        return 2
    clips, skipped = [], 0
    for path in sorted(root.iterdir()):
        if path.suffix.lower() not in AUDIO:
            continue
        info = parse_name(path.stem)
        if info is None:
            skipped += 1
            continue
        clips.append((info, load(path)))
    if not clips:
        print("No named recordings found. See docs/HELLO-ADA-RECORDING.md.")
        return 1
    tokens, files = models(folder)
    rows = [dict(info, seconds=len(audio) / 16000, hits={}) for info, audio in clips]
    with TemporaryDirectory() as scratch:
        for name in SETTINGS:
            engine = spotter(tokens, files, Path(scratch), name)
            for row, (_, audio) in zip(rows, clips, strict=True):
                row["hits"][name] = distinct(detections(engine, audio, staggered=name == "natural"))
    print(f"{len(clips)} recordings scored, {skipped} skipped because of their name.")
    for name, line in summarise(rows).items():
        places = ", ".join(f"{place} {hit}/{n}" for place, (hit, n) in line["places"].items())
        print(
            f"{name:>9}: tune {line['tune'][0]}/{line['tune'][1]}, "
            f"check {line['check'][0]}/{line['check'][1]} ({places}); "
            f"{line['other_wakes']} false in {line['other_minutes']} min of other speech"
        )
    spelled = Counter()
    for info, audio in clips:
        if info["label"] == "wake" and info["split"] == "tune":
            spelled += heard(tokens, files, audio)
    print("How the wake model spells the tuning takes:")
    for words, count in spelled.most_common(8):
        print(f"  {count:3} {words}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
