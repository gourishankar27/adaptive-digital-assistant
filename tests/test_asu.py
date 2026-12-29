"""Exercise the normal provider path. No external account or network is used."""

import json
import os
from threading import Event

import httpx
import pytest
from pydantic import ValidationError

from ada.config import Settings
from ada.providers import Completion, ProviderError

CHAT = "qwen4-35b-a3b"
VISION = "qwen38-27b"
KEY = "fixture-asu-credential"
THOUGHT = "synthetic private reasoning"
MESSAGES = [
    {"role": "system", "content": "Synthetic memory 72"},
    {"role": "user", "content": "First question"},
    {"role": "assistant", "content": "First answer"},
    {"role": "user", "content": "Second question"},
]


def config(**kw):
    return Settings(_env_file=None, provider="asu", AI_MODEL_API_KEY=KEY, **kw)


def provider(handler):
    from ada.asu import AsuProvider

    return AsuProvider(config(), httpx.MockTransport(handler))


def response(model=CHAT, content="Test result", finish="stop", **extra):
    return {
        "model": model,
        "choices": [
            {
                "index": 0,
                "finish_reason": finish,
                "message": {"role": "assistant", "content": content, "reasoning": THOUGHT, **extra},
            }
        ],
        "usage": {"prompt_tokens": 22, "completion_tokens": 91},
    }


def events(*rows):
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream; charset=utf-8"},
        content=": heartbeat\n\n"
        + "".join(
            "data: " + (json.dumps(r) if isinstance(r, dict) else r) + "\r\n\r\n" for r in rows
        ),
    )


def chunk(content=None, finish=None, **fields):
    return {
        "model": CHAT,
        "choices": [{"index": 0, "finish_reason": finish, "delta": {"content": content, **fields}}],
    }


def test_key_alone_never_switches_and_secret_is_excluded(tmp_path, monkeypatch):
    for name in ("AI_MODEL_API_KEY", "ADA_PROVIDER", "ADA_ASU_MODEL"):
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / "test-settings"
    env.write_text(f'AI_MODEL_API_KEY="{KEY}"\n', encoding="utf8")
    cfg = Settings(_env_file=env)
    assert cfg.asu_api_key.get_secret_value() == KEY
    assert cfg.provider == "ollama"
    assert config().chat_context_tokens == 262144
    assert config().chat_output_tokens == 8192
    assert KEY not in repr(cfg) and "asu_api_key" not in cfg.model_dump()
    for kwargs in (
        {"AI_MODEL_API_KEY": None},
        {"AI_MODEL_API_KEY": "bad\nkey"},
        {"AI_MODEL_API_KEY": KEY, "asu_model": "auto"},
    ):
        with pytest.raises(ValidationError) as error:
            Settings(_env_file=None, provider="asu", **kwargs)
        assert KEY not in str(error.value)


@pytest.mark.skipif(os.environ.get("ADA_ASU_PROBE") != "1", reason="Explicit ASU probe only")
@pytest.mark.parametrize("tool", ["calculator", "memory_lookup", "source_lookup"])
def test_live_asu_tool_flow(harness, tool):
    from test_agent_ollama_probe import check_tool_flow

    from ada.agent_provider import agent_provider

    if harness["backend"] != "postgres":
        pytest.skip("The live probe runs once with PostgreSQL")
    check_tool_flow(harness, tool, agent_provider(Settings(provider="asu")))


def test_full_context_and_safe_transport(caplog):
    seen = []

    def upstream(request):
        seen.append(request)
        return httpx.Response(200, json=response())

    result = provider(upstream).complete(MESSAGES)
    assert result == Completion("Test result", CHAT, 22, 91)
    (call,) = seen
    assert str(call.url) == "https://openai.rc.asu.edu/v1/chat/completions"
    assert call.headers["authorization"] == "Bearer " + KEY
    assert call.headers["x-obleth-boons"] == "off"
    body = json.loads(call.content)
    assert body["messages"] == MESSAGES and body["model"] == CHAT
    assert body["reasoning_effort"] == "high" and body["max_tokens"] == 8192
    assert not body.get("tools") and not body.get("stream")
    assert all(x not in caplog.text for x in (KEY, THOUGHT, "Synthetic memory"))


def test_stream_uses_only_final_answer_and_usage():
    def upstream(request):
        data = json.loads(request.content)
        assert data["stream"] and data["stream_options"]["include_usage"]
        return events(
            chunk(reasoning=THOUGHT),
            chunk("Hi"),
            chunk(" there"),
            chunk(finish="stop"),
            {"model": CHAT, "choices": [], "usage": response()["usage"]},
            "[DONE]",
        )

    assert list(provider(upstream).stream(MESSAGES, Event())) == [
        "Hi",
        " there",
        Completion("Hi there", CHAT, 22, 91),
    ]
    stop = Event()
    gen = provider(upstream).stream(MESSAGES, stop)
    assert next(gen) == "Hi"
    stop.set()
    assert list(gen) == []


@pytest.mark.parametrize(
    "parts",
    [
        [chunk("partial")],
        [chunk("partial"), "[DONE]"],
        [chunk(finish="stop", reasoning="thought"), "[DONE]"],
        [chunk("cut", finish="length"), "[DONE]"],
        [chunk("ok", finish="stop")],
        [chunk("ok", finish="stop"), chunk("more"), "[DONE]"],
        [chunk("ok", finish="stop") | dict(model=VISION), "[DONE]"],
        [chunk("ok", finish="stop", tool_calls=[{}]), "[DONE]"],
        [chunk("x" * 17000, finish="stop"), "[DONE]"],
    ],
)
def test_incomplete_or_unsafe_stream_cannot_commit(parts):
    with pytest.raises(ProviderError):
        list(provider(lambda _: events(*parts)).stream(MESSAGES, Event()))


def test_http_error_and_malformed_output_never_leak_or_retry(caplog):
    for reply in [
        httpx.Response(302, headers={"location": "https://wrong.invalid/"}),
        httpx.Response(401, text=KEY),
        httpx.Response(429, text=THOUGHT),
        httpx.Response(500, text=THOUGHT),
        httpx.Response(200, content=b"\xff"),
        httpx.Response(200, content=b" " * 600000),
        *[
            httpx.Response(200, json=r)
            for r in (
                response(VISION),
                response(content=""),
                response(content="<think>secret</think>"),
                response(content=KEY),
                response(finish="length"),
                response(tool_calls=[{}]),
                response() | {"usage": {"prompt_tokens": True}},
                response() | {"choices": []},
            )
        ],
    ]:
        seen = []

        def bad(request):
            seen.append(request)
            return reply

        with pytest.raises(ProviderError) as err:
            provider(bad).complete(MESSAGES)
        assert len(seen) == 1
        assert all(x not in repr(err.value) + caplog.text for x in (KEY, THOUGHT, "wrong.invalid"))


def tool(arguments):
    return {
        "id": "opaque",
        "type": "function",
        "function": {"name": "calculator", "arguments": arguments},
    }


def test_tool_roundtrip_converts_both_directions_without_execution():
    from ada.asu import AsuAgent

    calls = []

    def reply(request):
        data = json.loads(request.content)
        assert data["model"] == VISION and data["tools"]
        calls.append(data)
        if len(calls) == 1:
            return httpx.Response(
                200,
                json=response(
                    VISION, None, "tool_calls", tool_calls=[tool('{"expression":"1+2"}')]
                ),
            )
        prior, result = data["messages"][-2:]
        (tc,) = prior["tool_calls"]
        assert result["tool_call_id"] == tc["id"] and "tool_name" not in result
        assert json.loads(tc["function"]["arguments"]) == {"expression": "1+2"}
        assert result["content"] == "synthetic receipt"
        return httpx.Response(200, json=response(VISION, "3"))

    p = AsuAgent(config(), httpx.MockTransport(reply))
    tools = [{"type": "function", "function": {"name": "calculator"}}]
    proposed = p.complete(MESSAGES, tools)
    assert len(calls) == 1
    assert proposed["tool_calls"][0]["function"]["arguments"] == {"expression": "1+2"}
    receipt = {"role": "tool", "tool_name": "calculator", "content": "synthetic receipt"}
    assert p.complete(MESSAGES + [proposed, receipt], tools) == {
        "role": "assistant",
        "content": "3",
    }
    assert "id" not in proposed["tool_calls"][0]


@pytest.mark.parametrize("bad", [[tool('{"x":1,"x":2}')], [tool("[]")], [tool("{}"), tool("{}")]])
def test_bad_tool_proposals_fail(bad):
    from ada.asu import AsuAgent

    reply = httpx.Response(200, json=response(VISION, None, "tool_calls", tool_calls=bad))
    with pytest.raises(ProviderError):
        AsuAgent(config(), httpx.MockTransport(lambda _: reply)).complete(MESSAGES, [{}])


def test_schema_and_model_selection():
    from ada.asu import AsuConsolidator, AsuExtractor
    from ada.extraction import ExtractionResult

    schema = ExtractionResult.model_json_schema()

    def reply(request):
        data = json.loads(request.content)
        assert data["model"] == CHAT and data["response_format"]["json_schema"]["schema"] == schema
        assert data["reasoning_effort"] == "none"
        return httpx.Response(200, json=response(content='{"candidates":[]}'))

    t = httpx.MockTransport(reply)
    cfg = config(asu_model=VISION)
    assert AsuExtractor(cfg, t).complete(MESSAGES).text == '{"candidates":[]}'
    assert AsuConsolidator(cfg, t).complete(MESSAGES, schema).model == CHAT


def test_health_checks_metadata_only_and_uses_configured_model():
    from ada.monitoring import ProviderProbe

    seen = []

    def inventory(request):
        seen.append(request)
        assert request.method == "GET" and request.url.path == "/v1/models"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": m,
                        "model_type": "chat",
                        "supports_function_calling": True,
                        "supports_response_schema": m == CHAT,
                        "supports_vision": m == VISION,
                    }
                    for m in (CHAT, VISION)
                ]
            },
        )

    probe = ProviderProbe(provider(inventory))
    assert probe.get()["model_available"] is True
    assert probe.get()["reachability"] == "reachable" and len(seen) == 1


def test_cancelled_request_never_dispatches_and_incomplete_answer_is_distinct():
    def no_call(_):
        pytest.fail("cancelled call reached transport")

    cancel = Event()
    cancel.set()
    assert list(provider(no_call).stream(MESSAGES, cancel)) == []
    partial = response(content=None, finish="length")
    with pytest.raises(ProviderError, match="response_truncated"):
        provider(lambda _: httpx.Response(200, json=partial)).complete(MESSAGES)
    with pytest.raises(ProviderError, match="provider_timeout"):
        provider(no_call).request(None, timeout=0)


def test_diagnostic_defaults_to_metadata_and_missing_capabilities_fail_closed(capsys):
    from ada.monitoring import ProviderProbe
    from scripts.check_asu import check

    def inventory(req):
        assert req.method == "GET"
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": CHAT, "model_type": "chat", "supports_response_schema": True},
                    {
                        "id": VISION,
                        "model_type": "chat",
                        "supports_function_calling": True,
                        "supports_vision": False,
                    },
                ]
            },
        )

    assert check(config(), transport=httpx.MockTransport(inventory)) == 0
    assert check(config(one_shot=True), transport=httpx.MockTransport(inventory)) == 1
    assert KEY not in capsys.readouterr().out
    health = ProviderProbe(provider(lambda _: httpx.Response(401, text=KEY))).get()
    assert health["reachability"] == "unreachable" and KEY not in repr(health)


def test_derived_vision_can_never_replace_native_input():
    from ada.asu import AsuVision

    def helper(_):
        return httpx.Response(200, headers={"x-obleth-boons": "vision"}, json=response(VISION))

    with pytest.raises(ProviderError):
        AsuVision(config(asu_vision_model=VISION), httpx.MockTransport(helper)).describe(
            "AA==", "Fixture", Event()
        )


def test_idle_summary_has_separate_readiness_and_cancellation():
    from ada.asu import AsuReflection

    cancel = Event()
    cancel.set()
    idle = AsuReflection(
        config(), httpx.MockTransport(lambda _: pytest.fail("unexpected dispatch"))
    )
    assert len(idle.key) == 64
    with pytest.raises(ProviderError):
        idle.complete(MESSAGES, {}, cancel=cancel, timeout=2)


def test_application_provider_selection_and_completed_replay(harness):
    from conftest import make_conversation, send
    from fastapi.testclient import TestClient

    from ada.api import create_app
    from ada.asu import AsuAgent, AsuConsolidator, AsuExtractor, AsuProvider, AsuReflection

    h = harness
    cid, _ = make_conversation(h)
    app = create_app(
        config(database_url=h["settings"].database_url, consolidation_worker_enabled=False),
        sessions=h["sessions"],
    )
    assert isinstance(app.state.chat.provider, AsuProvider)
    assert app.state.research.provider is app.state.chat.provider
    assert isinstance(app.state.proposals.provider, AsuExtractor)
    assert isinstance(app.state.agents.provider, AsuAgent)
    assert isinstance(app.state.consolidation.provider, AsuConsolidator)
    assert isinstance(app.state.reflection.provider, AsuReflection)
    seen = []

    def reply(r):
        seen.append(json.loads(r.content))
        return httpx.Response(200, json=response())

    app.state.chat.provider.transport = httpx.MockTransport(reply)
    from uuid import uuid4

    rid = str(uuid4())
    with TestClient(app) as client:
        work = h | {"client": client, "app": app}
        r = send(work, cid, "Synthetic ASU replay", rid)
        assert r.status_code == 200 and r.json()["model"] == CHAT and r.json()["provider"] == "asu"
        assert THOUGHT not in r.text
        assert send(work, cid, "Synthetic ASU replay", rid).status_code == 200
    assert len(seen) == 1 and "Synthetic ASU replay" in json.dumps(seen)


@pytest.mark.parametrize("image_model", [VISION, "mistral-5-nano"])
def test_native_vision_is_one_reviewed_frame_and_an_untrusted_answer(
    harness, monkeypatch, image_model
):
    import base64

    from fastapi.testclient import TestClient
    from test_desktop_voice import create
    from test_frame import PIXELS, data, prepare
    from test_selected_png import picture
    from test_work import setup as work

    from ada.api import create_app

    h = harness
    cfg = config(
        database_url=h["settings"].database_url,
        consolidation_worker_enabled=False,
        one_shot=True,
        asu_vision_model=image_model,
    )
    app = create_app(cfg, sessions=h["sessions"])
    seen = []

    def reply(r):
        req = json.loads(r.content)
        assert req["model"] == image_model and not req.get("tools")
        text, pic = req["messages"][-1]["content"]
        assert text["type"] == "text" and pic["type"] == "image_url"
        url = pic["image_url"]["url"]
        assert url.startswith("data:image/png;base64,")
        width, height, rgb = picture(monkeypatch).decode(base64.b64decode(url.split(",")[1]))
        assert (width, height) == (40, 30) and bytes(rgb) == PIXELS
        seen.append(text["text"])
        return httpx.Response(200, json=response(image_model, "A blue rectangle"))

    app.state.frames.vision.transport = httpx.MockTransport(reply)
    with TestClient(app) as client:
        v = h | {"client": client, "app": app, "settings": cfg}
        send, opening, service = prepare(v)
        assert send("open", opening).status_code == 409
        opening["processor"] = "asu"
        b = data(opening, send("open", opening))
        assert not seen
        got = send("frame", b)
        assert got.status_code == 200 and got.json()["basis"] == "asu" and got.json()["uncertain"]
        assert seen == [b["question"]] and service.current is None
        assert send("frame", b).status_code in (404, 410)
        cid, _ = work(v)
        mod, user, _, _ = create(v)
        user.select(cid)
        assert user.caps["frame_protocol"] == "ada-frame-asu-v1"
        frame = (40, 30, bytearray(PIXELS))
        with pytest.raises(mod.Refused):
            user.frame(frame, "color?", False, lambda: True)
        assert user.frame(frame, "color?", True, lambda: True)["basis"] == "asu"
        assert seen == [b["question"], "color?"] and not any(frame[2])
