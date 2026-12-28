"""Small personalized keyword detector for explicitly annotated isolated clips only."""

import math
import re
import wave
from statistics import median

from ada.wake_trial import validate_sessions


def fit(positive, negative):
    if min(len(positive), len(negative)) < 3:
        raise ValueError("need both classes")

    def distance(a, b):
        return math.dist(a, b)

    def prototype(group):
        return min(group, key=lambda v: sum(distance(v, q) for q in group))

    pos, neg = map(prototype, (positive, negative))
    if distance(pos, neg) <= 1e-9:
        raise ValueError("ambiguous examples")
    radius = min(
        distance(pos, neg) * 0.65, max(1e-8, median(distance(pos, q) for q in positive) * 2.5)
    )

    def predict(x):
        d = distance(x, pos)
        return d <= radius and d < distance(x, neg)

    return predict


def load_trial(root, data):
    if not isinstance(data, dict) or data.get("version") != 1 or data.get("consent") is not True:
        raise ValueError("enrollment required")
    rows = data.get("clips")
    if not isinstance(rows, list) or not 8 <= len(rows) <= 400:
        raise ValueError("invalid set size")
    splits = {"tune": [], "held": []}
    files = set()
    result = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"file", "day", "room", "session", "split", "label"}
            or any(not isinstance(s, str) or not 1 <= len(s) <= 80 for s in row.values())
        ):
            raise ValueError("invalid training fields")
        label, split = row["label"], row["split"]
        if (
            label not in ("wake", "negative")
            or split not in splits
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}\.wav", row["file"])
        ):
            raise ValueError("invalid clip")
        file = root / row["file"]
        if (
            file.is_symlink()
            or not file.is_file()
            or file.resolve().parent != root.resolve()
            or file.stat().st_size > 192512
            or file.stat().st_nlink != 1
        ):
            raise ValueError("invalid recording")
        if file.resolve() in files:
            raise ValueError("duplicate")
        files.add(file.resolve())
        splits[split].append((row["day"], row["room"], row["session"]))
        result.append((split, label, file))
    validate_sessions(splits["tune"], splits["held"])
    return result


def features(data):
    import numpy as np

    frames = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    try:
        if len(frames) < 8000 or len(frames) > 80000:
            raise ValueError("clip length")
        windowed = np.lib.stride_tricks.sliding_window_view(frames, 400)[::160]
        bins = np.abs(np.fft.rfft(windowed * np.hanning(400), n=512))[:, 3:195]
        energy = np.log1p(bins.reshape(len(bins), 24, 8).sum(axis=2))
        active = np.flatnonzero(energy.sum(axis=1) > 0.15 * energy.sum(axis=1).max())
        if len(active) < 24:
            raise ValueError("insufficient speech")
        words = energy[active[0] : active[-1] + 1]
        words -= words.mean(axis=0)
        blocks = np.stack([x.mean(axis=0) for x in np.array_split(words, 20)]).ravel()
        return tuple(blocks / max(np.linalg.norm(blocks), 1e-9))
    finally:
        frames.fill(0)


def compare(root, manifest):
    import hashlib

    groups = {(s, label): [] for s in ("tune", "held") for label in ("wake", "negative")}
    seen = set()
    for split, label, file in load_trial(root, manifest):
        with wave.open(str(file), "rb") as f:
            if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getcomptype()) != (
                1,
                2,
                16000,
                "NONE",
            ):
                raise ValueError("invalid format")
            data = bytearray(f.readframes(80001))
            try:
                key = hashlib.sha256(data).digest()
                if key in seen or len(data) != f.getnframes() * 2:
                    raise ValueError("duplicate or truncated clip")
                seen.add(key)
                groups[split, label].append(features(data))
            finally:
                data[:] = bytes(len(data))
    predict = fit(groups["tune", "wake"], groups["tune", "negative"])
    results = {}
    for label in ("wake", "negative"):
        clips = groups["held", label]
        if not clips:
            raise ValueError("holdout incomplete")
        results[label] = dict(clips=len(clips), detections=sum(map(predict, clips)))
    return results
