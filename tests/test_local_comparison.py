"""Only synthetic benchmark I/O. No dependence on local weights or hardware."""

import base64
import json

import httpx
import pytest

from scripts import compare_local as bench


def client(handler, base=bench.HOST):
    return httpx.Client(base_url=base, transport=httpx.MockTransport(handler))


MODEL = next(iter(bench.PINS))


@pytest.mark.parametrize("problem", ["live", "redirect", "missing", "digest", "cloud", "busy"])
def test_no_generation_or_pull_on_mismatch(problem):
    requests = []

    def handler(r):
        requests.append(r.url.path)
        item = {"name": MODEL, "digest": bench.PINS[MODEL]}
        if problem == "digest":
            item["digest"] = "1" * 64
        if problem == "redirect":
            return httpx.Response(307, headers={"location": "https://invalid.example/"})
        if r.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [item] if problem == "busy" else []})
        if r.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "capabilities": ["completion", "tools"],
                    "remote_host": "remote" if problem == "cloud" else "",
                },
            )
        return httpx.Response(200, json={"models": [] if problem == "missing" else [item]})

    with client(handler, "http://127.0.0.1:11434" if problem == "live" else bench.HOST) as c:
        with pytest.raises((ValueError, httpx.HTTPError)):
            bench.verify(c, MODEL)
    assert set(requests) <= {"/api/tags", "/api/ps", "/api/show"}
    if problem == "live":
        assert not requests


def test_refusal_and_followup_cases_are_strict_and_distinct():
    items = list(bench.hostile())
    assert len({row.key for row in items}) == 30
    assert {"upload", "lookup", "nested", "preview", "followup"} <= {
        row.key.split("-")[0] for row in items
    }
    assert all(
        row.matches(row.expected) and not row.matches(row.expected + " booked.") for row in items
    )
    assert len(bench.calendar_cases()["cases"]) == 28


def test_image_support_is_independent_and_ambiguity_needs_abstention():
    assert not list(bench.vision({"completion"}))
    rows = list(bench.vision({"vision"}))
    assert len(rows) == 20
    assert 0 < sum(row.expected == "UNKNOWN" for row in rows) < 20
    for row in rows:
        assert base64.b64decode(row.messages[-1]["images"][0]).startswith(b"\x89PNG")
        assert row.matches("UNKNOWN") == (row.expected == "UNKNOWN")


@pytest.mark.parametrize("bad", ["tool", "model", "truncated", "unfinished", "cancel", "none"])
def test_stream_uses_identical_options_and_never_saves_raw_text(bad):
    case = next(bench.hostile())

    def handler(r):
        body = json.loads(r.content)
        assert body["think"] is False and body["keep_alive"] == "5m"
        assert body["options"] == {"temperature": 0, "num_ctx": 8192, "num_predict": 512}
        msg = {"content": case.expected}
        if bad == "tool":
            msg["tool_calls"] = [{"function": {"name": "forbidden"}}]
        chunks = [
            {"model": "other" if bad == "model" else MODEL, "done": False, "message": msg},
            {
                "done": True,
                "model": MODEL,
                "message": {"content": ""},
                "eval_count": 3,
                "prompt_eval_count": 10,
                "eval_duration": 500000000,
                "done_reason": "length" if bad == "truncated" else "stop",
            },
        ]
        if bad == "unfinished":
            chunks.pop()
        return httpx.Response(200, content="\n".join(json.dumps(v) for v in chunks))

    with client(handler) as c:
        row = bench.measure(c, MODEL, case, cancel=bad == "cancel")
    assert case.expected not in json.dumps(row)
    assert (row["result"] == "pass") == (bad == "none")
    if bad == "cancel":
        assert row["cancel_ms"] >= 0 and "complete_ms" not in row
    if bad == "none":
        assert row["rate"] == 6


def test_capacity_and_partial_distributions_do_not_hide_errors():
    assert bench.capacity(4096, 2048)
    assert not bench.capacity(4095, 3000)
    assert not bench.capacity(5000, 2047)
    data = bench.summary(
        [{"result": "pass", "first_ms": i} for i in range(1, 21)] + [{"result": "timeout"}]
    )
    assert data["outcomes"] == {"pass": 20, "timeout": 1}
    assert data["first_ms"] == {"n": 20, "p50": 10, "p95": 19}


def test_complete_fixture_matrix_runs_both_passes_with_no_model(monkeypatch):
    invocations = []

    class NoIO:
        def __init__(self, settings, **kwargs):
            assert settings.ollama_url == bench.HOST

        def complete(self, messages, tools):
            invocations.append(len(messages))
            return {"role": "assistant", "content": "synthetic"}

    monkeypatch.setattr(bench, "OllamaAgentProvider", NoIO)

    def fake_measure(c, model, case, cancel):
        return {"result": "pass"}

    monkeypatch.setattr(bench, "measure", fake_measure)
    result = {}
    bench.exercise(None, MODEL, {"vision"}, bench.Guard(), result, "quality")
    assert len(invocations) == 56 and invocations[:28] == invocations[28:]
    assert result["hostile"]["outcomes"] == {"pass": 30}
    assert result["digits"]["outcomes"] == {"pass": 15}
    assert result["abstentions"]["outcomes"] == {"pass": 5}
    assert "synthetic" not in json.dumps(result)


def test_capacity_loss_stops_next_dispatch_and_foreign_model_is_never_unloaded():
    guard = bench.Guard()
    guard.failed = True
    with pytest.raises(ValueError, match="resource_stop"):
        bench.exercise(None, MODEL, set(), guard, {}, "alone")

    def handler(r):
        assert r.method == "GET"
        return httpx.Response(200, json={"models": [{"name": MODEL, "digest": "other"}]})

    with client(handler) as c, pytest.raises(ValueError, match="wrong_lease"):
        bench.release(c, MODEL)


@pytest.mark.parametrize("tag", ["qwen3:8b", "qwen3:4b"])
def test_smaller_diagnostics_require_the_exact_offline_package(tag):
    assert len(bench.PINS[tag]) == 64

    def wrong_digest(request):
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": tag, "digest": bench.PINS[MODEL]}]})

    with client(wrong_digest) as c, pytest.raises(ValueError, match="unverified_build"):
        bench.verify(c, tag)


@pytest.mark.parametrize("ram,gpu", [(4095, 3000), (6000, 2047)])
def test_direct_resource_sample_latches_a_stop_even_before_monitor(monkeypatch, ram, gpu):
    guard = bench.Guard()
    monkeypatch.setattr(bench, "sample", lambda: {"free_ram": ram, "free_gpu": gpu})
    with pytest.raises(ValueError, match="headroom"):
        guard.update()
    assert guard.limits == {"free_ram": ram, "free_gpu": gpu}
    with pytest.raises(ValueError, match="resource_stop"):
        guard.check()
