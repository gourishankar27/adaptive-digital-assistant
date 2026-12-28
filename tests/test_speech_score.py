import pytest

from ada.speech_score import benchmark, corpus, score


def test_two_independent_sessions():
    cases = corpus()
    assert len(cases) >= 60 and {r.split for r in cases} == {"tune", "held"}
    assert all(len({c.kind for c in cases if c.split == s}) >= 6 for s in ("tune", "held"))
    assert len({r.key for r in cases}) == len(cases)
    exact = {r.key: (r.reference, 2.0, 0.25, 128) for r in cases}
    assert score(cases, exact)["held"]["wer"] == 0
    wrong = {r.key: ("Kestrel", 2.0, 0.25, 128) for r in cases}
    result = score(cases, wrong)["held"]
    assert (
        result["names_missed"] > 0 and result["names_inserted"] > 0 and result["silent_words"] > 0
    )
    assert result["rtf"] == 0.125 and result["peak_mib"] == 128 and result["p95_s"] == 0.25
    with pytest.raises(ValueError):
        score(cases, {})


def test_same_audio_and_no_clip_storage():
    cases = corpus()
    seen = []
    report = benchmark(
        cases,
        lambda c: bytearray([1]) * 32000,
        {k: lambda b: seen.append(b) or ("", 1) for k in ("one", "two")},
    )
    assert len(seen) == 2 * len(cases) and all(not any(x) for x in seen)
    assert all(a.obj is b.obj for a, b in zip(seen[::2], seen[1::2], strict=True))
    assert set(report) == {"one", "two"}
