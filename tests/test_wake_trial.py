import pytest

from ada.wake_trial import PROFILES, checked_terms, rate, report, validate_sessions


def test_original_one_variable_at_a_time():
    base = PROFILES["baseline"]
    assert base == ("▁HE LL O ▁A D A", 8, 0.5)
    for name, settings in PROFILES.items():
        if name != "baseline":
            assert sum(x != y for x, y in zip(base, settings, strict=True)) == 1
    assert ":1.8 #0.5 @HELLO_ADA" in checked_terms("baseline", set(base[0].split()))
    with pytest.raises(ValueError):
        checked_terms("baseline", {"A"})
    with pytest.raises(ValueError):
        checked_terms("unknown", set())


def test_live_gate_and_uncertainty():
    counts = {k: (19, 20) for k in "abcde"}
    observed = report(counts, 1, 86400, live=True)
    assert observed["pilot"] and observed["rate_per_hour"] == 1 / 24
    assert not report(counts, 1, 86400, live=False)["pilot"]
    assert not report(counts, 2, 86400, live=True)["pilot"]
    assert not report(counts, 0, 86399, live=True)["pilot"]
    assert not report(counts | {"b": (15, 20)}, 0, 86400, live=True)["pilot"]
    assert not report(counts | {"b": (19, 19)}, 0, 86400, live=True)["pilot"]
    assert 0.76 < rate(19, 20)["low"] < 0.77 and 0.99 < rate(19, 20)["high"] <= 1
    for pair in [(-1, 1), (5, 0), (10, 8)]:
        with pytest.raises(ValueError):
            rate(*pair)


@pytest.mark.parametrize("column", [0, 1, 2])
def test_never_reuse_training_sessions(column):
    first = ("day-a", "room-a", "session-a")
    other = ["day-b", "room-b", "session-b"]
    validate_sessions([first], [tuple(other)])
    other[column] = first[column]
    with pytest.raises(ValueError):
        validate_sessions([first], [tuple(other)])


def test_template_classifier_uses_hard_negatives_and_rejects_unsafe_input(tmp_path):
    from ada.wake_fit import fit, load_trial

    p = [(0.0, 1.0), (0.1, 0.9), (0.05, 0.95)]
    n = [(1.0, 0.0), (0.9, 0.1), (0.95, 0.05)]
    predict = fit(p, n)
    assert predict((0.08, 0.92)) and not predict((0.97, 0.03)) and not predict((5.0, 7.0))
    with pytest.raises(ValueError):
        fit(p, [])
    with pytest.raises(ValueError):
        fit(p, p)
    for data in [
        {},
        {"version": 1, "consent": True, "clips": []},
        {
            "version": 1,
            "consent": True,
            "clips": [
                dict(file="../clip.wav", label="wake", split="tune", day="a", room="b", session="c")
            ],
        },
    ]:
        with pytest.raises(ValueError):
            load_trial(tmp_path, data)
