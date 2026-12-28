"""Local model settings, priority and exclusive shutdown. No real model required."""

import json
import threading

import httpx
import pytest
from pydantic import ValidationError

from ada.config import Settings
from ada.providers import OllamaProvider, ProviderError


def profile(**kw):
    return Settings(_env_file=None, provider="ollama", ollama_model="fixture:latest", **kw)


@pytest.mark.parametrize("value", ["-1", "infinite", "31m", "5m\n", 12, None])
def test_residency_does_not_accept_unbounded_or_ambiguous_values(value):
    with pytest.raises(ValidationError):
        profile(ollama_keep_alive=value)


@pytest.mark.parametrize("task", ["chat", "stream", "extract", "agent", "consolidate", "reflect"])
def test_each_task_uses_same_profile_without_losing_task_cap(task):
    from ada.agent_provider import OllamaAgentProvider
    from ada.consolidation_provider import OllamaConsolidator
    from ada.extraction import OllamaExtractor
    from ada.reflection_provider import OllamaReflectionProvider
    from ada.stream_provider import StreamingOllamaProvider

    calls = []
    s = profile(ollama_keep_alive="10m", context_tokens=12288, reflection_model_digest="1" * 64)

    def receive(r):
        if r.method == "GET":
            return httpx.Response(
                200, json={"models": [{"name": s.ollama_model, "digest": "1" * 64}]}
            )
        calls.append(json.loads(r.content))
        return httpx.Response(404)

    transport = httpx.MockTransport(receive)
    with pytest.raises(ProviderError):
        match task:
            case "chat":
                OllamaProvider(s, transport).complete([])
            case "stream":
                list(StreamingOllamaProvider(s, transport).stream([], threading.Event()))
            case "extract":
                OllamaExtractor(s, transport).complete([])
            case "agent":
                OllamaAgentProvider(s, transport).complete([], [])
            case "consolidate":
                OllamaConsolidator(s, transport).complete([], {})
            case "reflect":
                OllamaReflectionProvider(s, transport).complete([], {}, threading.Event(), 2)
    assert len(calls) == 1 and calls[0]["keep_alive"] == "10m"
    assert calls[0]["options"]["num_ctx"] == 12288
    limit = {"extract": 2048, "consolidate": 2048, "agent": 1024, "reflect": 1024}.get(task, 512)
    assert calls[0]["options"]["num_predict"] == limit
    assert not calls[0]["think"]


def test_idle_release_declines_after_partial_admission_and_handles_provider_loss():
    from ada.residency import GenerationCapacity, release_idle

    slots = GenerationCapacity(2)
    calls = []

    def respond(request):
        calls.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": "fixture:latest"}]})
        assert json.loads(request.content) == {
            "model": "fixture:latest",
            "keep_alive": 0,
            "stream": False,
        }
        return httpx.Response(
            200, json={"done": True, "done_reason": "unload", "model": "fixture:latest"}
        )

    t = httpx.MockTransport(respond)
    config = profile(ollama_release_on_shutdown=True)
    assert release_idle(profile(), slots, t) == "disabled"
    for url in ["https://example.org", "http://user@localhost", "http://127.0.0.1/test"]:
        assert (
            release_idle(profile(ollama_release_on_shutdown=True, ollama_url=url), slots, t)
            == "unsupported"
        )
    assert slots.acquire(False)
    assert release_idle(config, slots, t) == "busy"
    slots.release()
    assert not calls
    assert release_idle(config, slots, t) == "released"
    assert calls == ["GET", "POST"]
    assert (
        release_idle(config, slots, httpx.MockTransport(lambda _: httpx.Response(500)))
        == "unavailable"
    )
    assert (
        release_idle(
            config, slots, httpx.MockTransport(lambda _: httpx.Response(200, json={"models": []}))
        )
        == "idle"
    )
    assert slots.acquire(False) and slots.acquire(False) and not slots.acquire(False)


def test_waiting_foreground_takes_priority_over_new_discretionary_work():
    from ada.residency import GenerationCapacity

    slots = GenerationCapacity(1)
    assert slots.acquire(False)
    acquired = threading.Event()

    def foreground():
        if slots.acquire(timeout=2):
            acquired.set()

    worker = threading.Thread(target=foreground)
    worker.start()
    with slots._cond:
        assert slots._cond.wait_for(lambda: slots.foreground_waiters == 1, timeout=1)
        slots.release()
        assert not slots.acquire(False)
    worker.join(timeout=3)
    assert acquired.is_set()
    slots.release()
    assert slots.acquire(False)
