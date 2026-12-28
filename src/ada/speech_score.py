"""Synthetic fixture generator and paired scoring without retaining transcripts."""

import re
from collections import Counter
from dataclasses import dataclass
from math import ceil
from statistics import median
from time import perf_counter

NAMES = ("Kestrel", "Arden", "Alden", "Orion", "Mira", "Myra")


@dataclass(frozen=True)
class Clip:
    key: str
    split: str
    kind: str
    reference: str


def corpus():
    labels = {
        "short": [
            "start the timer",
            "open the folder",
            "stop now",
            "cancel that",
            "show my agenda",
            "pause the music",
        ],
        "pause": [
            "after lunch, remind me",
            "wait, I meant tomorrow",
            "next time, ask first",
            "on Friday, check again",
            "show me, the second one",
            "look up, the next train",
        ],
        "term": [
            "estimate the covariance",
            "tune the Kalman filter",
            "what is odometry",
            "try a quaternion",
            "explain lidar",
            "check the Jacobian",
        ],
        "names": [
            "meet Arden",
            "meet Alden",
            "Mira called",
            "Myra called",
            "project Kestrel",
            "find Orion",
        ],
        "noise": [
            "ask Arden",
            "call Myra",
            "stop the timer",
            "check my notes",
            "when is lunch",
            "open the last draft",
        ],
        "negative": [
            "nothing for today",
            "I need fresh air",
            "count the birds",
            "write a short story",
            "how far away",
            "the table is clear",
        ],
        "silence": ["", ""],
    }
    return [
        Clip(f"{s}-{k}-{i}", s, k, t)
        for s in ("tune", "held")
        for k, ts in labels.items()
        for i, t in enumerate(ts)
    ]


def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold())


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a):
        prev, row = row, [i + 1]
        for j, y in enumerate(b):
            row.append(min(row[-1] + 1, prev[j + 1] + 1, prev[j] + (x != y)))
    return row[-1]


def score(cases, records):
    if set(records) != {c.key for c in cases}:
        raise ValueError("unpaired clips")
    report = {}
    names = {n.casefold() for n in NAMES}
    for split in sorted({r.split for r in cases}):
        errors = total = miss = added = silence = peak = 0
        times = []
        duration = 0.0
        for c in cases:
            if c.split != split:
                continue
            text, seconds, elapsed, mib = records[c.key]
            if seconds <= 0 or elapsed < 0:
                raise ValueError("invalid timing")
            a, b = tokens(c.reference), tokens(text)
            expected, actual = (Counter(x for x in xs if x in names) for xs in (a, b))
            miss += sum((expected - actual).values())
            added += sum((actual - expected).values())
            if not a:
                silence += len(b)
            errors += distance(a, b)
            total += len(a)
            duration += seconds
            times.append(elapsed)
            peak = max(peak, mib)
        report[split] = dict(
            n=len(times),
            wer=errors / max(total, 1),
            names_missed=miss,
            names_inserted=added,
            silent_words=silence,
            rtf=sum(times) / duration,
            median_s=median(times),
            p95_s=sorted(times)[ceil(0.95 * len(times)) - 1],
            peak_mib=peak,
        )
    return report


def benchmark(cases, render, engines):
    records = {name: {} for name in engines}
    for clip in cases:
        data = render(clip)
        try:
            for name, run in engines.items():
                start = perf_counter()
                text, peak = run(memoryview(data).toreadonly())
                records[name][clip.key] = (text, len(data) / 32000, perf_counter() - start, peak)
        finally:
            data[:] = bytes(len(data))
    return {k: score(cases, v) for k, v in records.items()}
