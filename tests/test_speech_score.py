import pytest

from ada.speech_score import benchmark, corpus, score


def test_laptop_long_pause_filter_runs_at_review_and_keeps_both_parts():
    from types import SimpleNamespace

    from ada.speech_native import transcribe_review

    calls = []

    class Engine:
        def transcribe(self, samples, **options):
            calls.append((samples, options))
            return iter(
                [SimpleNamespace(text="  Start here"), SimpleNamespace(text=" keep going ")]
            ), None

    # The input is complete when the owner presses Stop. Never endpoint the mic here.
    samples = range(25 * 16000)
    assert transcribe_review(Engine(), samples, ["Kestrel"]) == "Start here keep going"
    [(received, options)] = calls
    assert received is samples
    assert options["vad_filter"] is True
    assert options["vad_parameters"] == {"min_silence_duration_ms": 3000, "speech_pad_ms": 550}
    assert options["hotwords"] == "Kestrel"
    assert not options["condition_on_previous_text"]


def test_short_dictation_keeps_original_decoder_and_empty_output_stays_empty():
    from ada.speech_native import transcribe_review

    class NoSpeech:
        def transcribe(self, samples, **options):
            assert options["vad_filter"] is False
            assert options["hotwords"] is None
            return iter(()), None

    assert transcribe_review(NoSpeech(), range(2 * 16000), ()) == ""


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
