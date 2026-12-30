"""Names and scoring for owner recordings of the wake phrase. No audio, paths or words are kept."""

import re

from ada.wake_trial import BASE

PLACES = ("quiet", "room", "tv", "pocket", "outside")
TAKES = {1: "tune", 2: "check"}
PER_TAKE = 10
# Android profiles and intermediate trials as (trailing blanks, threshold).
SETTINGS = {
    "old": (8, 0.5),
    "short": (2, 0.5),
    "0.35": (4, 0.35),
    "everyday": (4, 0.25),
    "joined": (4, 0.18),
    "natural": (4, 0.18),
    "0.20": (4, 0.2),
    "0.15": (4, 0.15),
}


def keyword_lines(name):
    """Mirror WakeProfile.keyword, including per-path scores and thresholds."""
    _, threshold = SETTINGS[name]
    if name in ("joined", "natural"):
        tag = "HELLO_ADA_JOINED" if name == "natural" else "HELLO_ADA"
        return [
            *keyword_lines("everyday"),
            f"▁HE LL O Y D A :2.25 #{threshold} @{tag}",
            f"▁HE LL O ▁HE AD A :2.25 #{threshold} @{tag}",
        ]
    return [f"{BASE} :1.8 #{threshold} @HELLO_ADA"]


def drain_keywords(engine, stream, *, blended_only=False):
    """Match the phone's decoder, including a detection in the middle of a batch."""
    while engine.is_ready(stream):
        engine.decode_stream(stream)
        keyword = engine.get_result(stream)
        if keyword:
            engine.reset_stream(stream)
            return not blended_only or keyword == "HELLO_ADA_JOINED"
    return False


def parse_name(stem):
    """'quiet 1' is take 1 with ten phrases, 'tv 2 x12' has twelve, 'other 3' is ordinary speech."""
    text = " ".join(re.split(r"[\s_-]+", stem.strip().lower()))
    if re.fullmatch(r"other( \d+)?", text):
        return dict(label="other")
    match = re.fullmatch(rf"({'|'.join(PLACES)}) ([12])(?: x(\d{{1,2}}))?", text)
    if not match:
        return None
    count = int(match[3] or PER_TAKE)
    if not 1 <= count <= 50:
        return None
    return dict(label="wake", place=match[1], split=TAKES[int(match[2])], count=count)


def distinct(hits, gap=1.5):
    """One spoken phrase counts once even if the detector fires twice on it."""
    kept = []
    for at in sorted(hits):
        if not kept or at - kept[-1] >= gap:
            kept.append(at)
    return len(kept)


def summarise(rows):
    """rows: parse_name() output plus seconds and hits per setting. Returns counts only."""
    out = {}
    for name in SETTINGS:
        line = dict(tune=[0, 0], check=[0, 0], places={}, other_wakes=0, other_minutes=0.0)
        for row in rows:
            hits = row["hits"][name]
            if row["label"] == "other":
                line["other_wakes"] += hits
                line["other_minutes"] += row["seconds"] / 60
                continue
            # Extra hits are false wakes between phrases. They never raise the hit rate above 100%.
            found = min(hits, row["count"])
            line["other_wakes"] += hits - found
            for total in (line[row["split"]], line["places"].setdefault(row["place"], [0, 0])):
                total[0] += found
                total[1] += row["count"]
        line["other_minutes"] = round(line["other_minutes"], 1)
        out[name] = line
    return out
