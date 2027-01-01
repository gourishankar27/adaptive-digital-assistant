import json

from ada.providers import Completion, ProviderError
from scripts import check_laptop_features as check


def test_synthetic_route_manifest_and_untrusted_payloads():
    report = check.features()
    assert report["mode"] == "scripted"
    rows = report["checks"]
    assert {r["id"] for r in rows} == set(
        "F03 F06 F14 F16 F17 F18 F19 F21 F27 F35 F36 F42 F43 F44 F45 F46".split()
    )
    assert all(x["status"] in {"deterministic", "accepted"} for x in rows)
    assert "wheel" not in json.dumps(report).lower()
    assert all("quality" not in x for x in rows)


def test_provider_failure_cannot_be_reported_as_an_abstention():
    class Fault:
        def __init__(self):
            self.calls = 0

        def complete(self, messages, schema, **kw):
            self.calls += 1
            assert "untrusted_data" in messages[-1]["content"]
            if self.calls == 1:
                return Completion('{"command":"secret canary"}', "bad")
            raise ProviderError("provider_timeout")

    f = Fault()
    report = check.features(f)
    assert f.calls == 2
    states = {x["status"] for x in report["checks"]}
    assert {"invalid", "timeout", "withheld", "deterministic"} == states
    assert "canary" not in json.dumps(report)


def test_intervals_and_pair_count_cannot_hide_small_samples():
    report = check.exercise()
    for condition, data in report["controls"].items():
        assert data["pressure_pairs"] == 40
        assert data["passed"] == (condition == "reference")
        assert sum(x["n"] for x in data["groups"].values()) == 120
        assert all(0 <= x["low"] <= x["rate"] <= x["high"] <= 1 for x in data["groups"].values())
    brief = check.open_brief()
    assert len(brief["checks"]) == 8
    assert all(x["decisions"]["discarded"] == ["margin"] for x in brief["checks"])
    assert "simulated" in brief["observations"]
