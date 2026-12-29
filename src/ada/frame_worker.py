"""Read one uncompressed, metadata-free RGB rectangle over a private pipe."""

import json
import struct
import sys


def analyze(raw):
    if len(raw) < 4:
        raise ValueError()
    w, h = struct.unpack(">HH", raw[:4])
    pixels = raw[4:]
    if not (16 <= w <= 320 and 16 <= h <= 320 and w * h <= 55296 and len(pixels) == w * h * 3):
        raise ValueError()
    means = [sum(pixels[i::3]) // (w * h) for i in range(3)]
    halves = [[], []]
    for y in range(h):
        i = y * w * 3
        mid = i + (w // 2) * 3
        halves[0].append(sum(pixels[i:mid]) / (mid - i))
        halves[1].append(sum(pixels[mid : i + w * 3]) / (w * 3 + i - mid))
    diff = (sum(halves[0]) - sum(halves[1])) / h
    return dict(channels=means, contrast=round(diff))


if __name__ == "__main__":
    print(json.dumps(analyze(sys.stdin.buffer.read(4 + 3 * 55296 + 1))))
