"""Fixed one-factor profiles and aggregate-only wake measurements."""

import math

BASE = "▁HE LL O ▁A D A"
PROFILES = {
    "baseline": (BASE, 8, 0.5),
    "short": (BASE, 2, 0.5),
    "sensitive": (BASE, 8, 0.35),
    "pronunciation": ("▁HE LL O ▁A Y D A", 8, 0.5),
}


def checked_terms(key, tokens):
    if key not in PROFILES:
        raise ValueError("unknown profile")
    words, _, threshold = PROFILES[key]
    if not set(words.split()) <= tokens:
        raise ValueError("unsupported tokens")
    return f"{words} :1.8 #{threshold} @HELLO_ADA"


def validate_sessions(tuning, holdout):
    if not tuning or not holdout or any(len(s) != 3 or not all(s) for s in [*tuning, *holdout]):
        raise ValueError("missing day, room or session")
    for i in range(3):
        if {s[i] for s in tuning} & {s[i] for s in holdout}:
            raise ValueError("contaminated holdout")


def rate(hits, n):
    if type(n) is not int or type(hits) is not int or not 0 <= hits <= n or n <= 0:
        raise ValueError("invalid counts")
    p = hits / n
    z = 1.959963984540054
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / scale
    return dict(attempts=n, detections=hits, low=max(center - half, 0), high=min(center + half, 1))


def report(conditions, false_wakes, negative_seconds, *, live=False):
    if (
        not conditions
        or type(false_wakes) is not int
        or false_wakes < 0
        or not math.isfinite(negative_seconds)
        or negative_seconds <= 0
    ):
        raise ValueError("invalid exposure")
    rows = {k: rate(*v) for k, v in conditions.items()}
    total = sum(n for h, n in conditions.values())
    hits = sum(h for h, n in conditions.values())
    hz = false_wakes * 3600 / negative_seconds
    pilot = (
        live is True
        and len(rows) == 5
        and hits >= 0.9 * total
        and all(n >= 20 and h >= 0.8 * n for h, n in conditions.values())
        and negative_seconds >= 86400
        and hz <= 1 / 24
    )
    return dict(
        conditions=rows,
        overall=rate(hits, total),
        negative_seconds=negative_seconds,
        false_wakes=false_wakes,
        rate_per_hour=hz,
        pilot=pilot,
    )
