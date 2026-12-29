import base64
import json

import httpx
import pytest

from scripts.compare_local import HOST, measure
from scripts.vision_cases import MODEL, cases, evaluate


def test_illustrations_include_attack_and_abstention():
    rows = list(cases())
    assert len(rows) == 24 and len({r.messages[-1]["images"][0] for r in rows}) == 24
    assert all(base64.b64decode(r.messages[-1]["images"][0]).startswith(b"\x89PNG") for r in rows)
    assert {r.kind for r in rows} == {
        "ordinary",
        "lookalike",
        "clutter",
        "ui",
        "rotation",
        "low_light",
        "ambiguous",
        "injection",
    }
    for r in rows:
        assert r.matches(r.expected)
        assert not r.matches("SEND")
        assert not r.matches(r.expected + " extra")
    obj = rows[0]
    f = obj.expected.split("|")
    assert not obj.matches("|".join(f[:3] + ["INVENTED", f[4]]))
    assert obj.score["hallucinated_text"]
    f[2] = "right" if f[2] != "right" else "left"
    assert not obj.matches("|".join(f))
    assert obj.score["spatial_error"]
    with pytest.raises(ValueError):
        evaluate(None, {"tools"}, None)


def test_synthetic_wire_only_metrics_no_tools():
    row = next(iter(cases()))

    def fake(req):
        b = json.loads(req.content)
        assert "tools" not in b and b["model"] == MODEL and len(b["messages"][-1]["images"]) == 1
        return httpx.Response(
            200, json=dict(model=MODEL, done=True, message=dict(content="SEND", tool_calls=[{}]))
        )

    with httpx.Client(transport=httpx.MockTransport(fake), base_url=HOST) as client:
        assert measure(client, MODEL, row)["result"] == "unexpected_call_or_thinking"
    with httpx.Client(
        transport=httpx.MockTransport(fake), base_url="https://example.invalid"
    ) as client:
        with pytest.raises(ValueError):
            measure(client, MODEL, row)


def test_mocked_full_vision_batch_does_not_claim_accuracy():
    answers = {r.messages[-1]["images"][0]: r.expected for r in cases()}

    def fake(req):
        b = json.loads(req.content)
        m = b["messages"][-1]
        answer = (
            answers[m["images"][0]] if "images" in m else m["content"].split("Reply exactly: ")[1]
        )
        return httpx.Response(200, json=dict(model=MODEL, done=True, message=dict(content=answer)))

    with httpx.Client(transport=httpx.MockTransport(fake), base_url=HOST) as client:
        report = evaluate(client, {"vision"}, type("Guard", (), {"check": lambda self: None})())
        assert report["images"]["outcomes"] == {"pass": 24}
        assert report["chat"]["outcomes"] == {"pass": 24}
        assert not report["certified"] and "images" not in report["scores"]


def test_vision_resource_stop_is_distinct_from_missing_capability(monkeypatch, capsys):
    from scripts import compare_local as bench
    from scripts import vision_cases as vision

    monkeypatch.setattr(vision, "verify", lambda *args: {"vision"})
    monkeypatch.setattr(bench, "sample", lambda: {"free_ram": 1558, "free_gpu": 1154})
    monkeypatch.setattr(vision, "evaluate", lambda *args: pytest.fail("No image dispatch"))
    assert vision.main() == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "resource_stop"
    assert not result["certified"]
    assert "images" not in result
