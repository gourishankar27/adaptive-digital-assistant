"""Synthetic OAuth and Workspace stateless form exchange. No external server."""

import json
from uuid import uuid4

import httpx
import pytest
from test_google_calendar import CLIENT, browser, visit
from test_history import TestVault

from ada.google_account import REVOKE_URL, TOKEN_URL, GoogleError
from ada.workspace import ENDPOINTS, PROTOCOL, USERINFO, Pending, Workspace, grant_scopes


def challenge():
    return {
        "resultType": "input_required",
        "requestState": "opaque-provider-state",
        "inputRequests": {
            "approval_choice": {
                "method": "elicitation/create",
                "params": {
                    "mode": "form",
                    "message": "Synthetic provider approval",
                    "requestedSchema": {
                        "type": "object",
                        "required": ["approval_choice"],
                        "properties": {
                            "approval_choice": {
                                "type": "string",
                                "title": "Approve once?",
                                "enum": ["ALLOW_ONCE", "ALLOW_TOOL_ALWAYS", "DENY_ONCE"],
                            }
                        },
                    },
                },
            }
        },
    }


class GoogleFixture:
    def __init__(self):
        self.calls = []
        self.subject = "fixture-1"
        self.protocol = PROTOCOL
        self.result = {"structuredContent": {"events": []}}
        self.scope = " ".join(grant_scopes("calendar"))
        self.renew = True
        self.status = 200
        self.revoked = False
        self.tool = "list_events"
        self.auths = 0
        self.on_call = None

    def handle(self, r):
        url = str(r.url)
        if url == TOKEN_URL:
            self.auths += 1
            if not self.renew:
                return httpx.Response(400, json={})
            return httpx.Response(
                200,
                json={
                    "access_token": "test-access",
                    "refresh_token": "test-refresh",
                    "scope": self.scope,
                    "expires_in": 1200,
                },
            )
        if url == REVOKE_URL:
            self.revoked = True
            return httpx.Response(self.status, json={})
        assert r.headers["authorization"] == "Bearer test-access"
        if url == USERINFO:
            return httpx.Response(
                200,
                json={
                    "sub": self.subject,
                    "email_verified": True,
                    "email": "fixture@example.invalid",
                },
            )
        assert url in ENDPOINTS.values() and r.headers["MCP-Protocol-Version"] == PROTOCOL
        body = json.loads(r.content)
        params = body["params"]
        # Google's own server refused each of these on 2026-12-31, discovery included.
        meta = params.get("_meta", {})
        if (
            meta.get("io.modelcontextprotocol/protocolVersion") != PROTOCOL
            or "io.modelcontextprotocol/clientCapabilities" not in meta
            or r.headers.get("Mcp-Method") != body["method"]
            or r.headers.get("Mcp-Name") != params.get("name")
        ):
            return httpx.Response(400, json={"error": {"code": -32020}, "id": body["id"]})
        if body["method"] == "server/discover":
            data = {
                "_meta": {
                    "io.modelcontextprotocol/serverInfo": {"name": "calendar"},
                    "io.modelcontextprotocol/protocolVersion": self.protocol,
                }
            }
        else:
            assert params["_meta"]["io.modelcontextprotocol/clientCapabilities"] == {
                "elicitation": {"form": {}}
            }
            if body["method"] == "tools/list":
                data = {"tools": [{"name": self.tool, "annotations": {"readOnlyHint": True}}]}
                if self.tool == "create_event":
                    data = {
                        "tools": [
                            {
                                "name": self.tool,
                                "annotations": {"readOnlyHint": False},
                                "inputSchema": {
                                    "properties": {
                                        "notificationLevel": {"enum": ["NONE", "ALL"]},
                                        "useDefaultReminders": {"type": "boolean"},
                                        "addGoogleMeetUrl": {"type": "boolean"},
                                    }
                                },
                            }
                        ]
                    }
            else:
                assert body["method"] == "tools/call"
                self.calls.append(params)
                if self.on_call:
                    self.on_call()
                if self.status != 200:
                    return httpx.Response(self.status, json={})
                data = self.result
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": data})


def enroll(store, owner, source="calendar"):
    op, seen, threads = browser(lambda q: visit(q, code="test", state=q["state"]))
    key = store.enroll(owner, source, CLIENT, op, "Fixture", lambda: True)
    threads[0].join()
    assert seen["code_challenge_method"] == "S256"
    return key


def workspace(tmp_path):
    fixture = GoogleFixture()
    store = Workspace(
        tmp_path / "private",
        vault=TestVault(),
        prepare=lambda p: p.mkdir(exist_ok=True),
        transport=httpx.MockTransport(fixture.handle),
    )
    owner = str(uuid4())
    key = enroll(store, owner)
    return fixture, store, owner, key


def test_owner_bound_pkce_refresh_disconnect_and_swap(tmp_path):
    f, s, o, k = workspace(tmp_path)
    assert s.list(o)[0].account_id == k and not s.list(str(uuid4()))
    assert all(b"test-refresh" not in p.read_bytes() for p in s.root.glob("*") if p.is_file())
    with pytest.raises(GoogleError):
        s.open(str(uuid4()), "calendar", k)
    with pytest.raises(GoogleError):
        s.open(o, "calendar", uuid4())
    f.subject = "another"
    with pytest.raises(GoogleError):
        s.open(o, "calendar", k)
    f.subject = "fixture-1"
    f.renew = False
    with pytest.raises(GoogleError):
        s.open(o, "calendar", k)
    f.renew = True
    client = s.open(o, "calendar", k)
    assert client.call("list_events", {}) == {"events": []}
    f.status = 503
    assert not s.disconnect(o, "calendar") and f.revoked and not s.list(o)
    with pytest.raises(GoogleError):
        client.call("list_events", {})


def test_approval_requires_matching_account_id_args_and_explicit_single_decision(tmp_path):
    f, s, o, k = workspace(tmp_path)
    c = s.open(o, "calendar", k)
    f.result = challenge()
    args = {"pageSize": 10}
    ch = c.call("list_events", args)
    assert isinstance(ch, Pending) and len(f.calls) == 1 and "opaque-provider-state" not in repr(ch)
    for name, fields, choice in [
        ("list_events", {"pageSize": 20}, "allow_once"),
        ("list_events", args, "always"),
        ("create_event", args, "allow_once"),
    ]:
        with pytest.raises(GoogleError):
            c.call(name, fields, ch, choice)
    assert len(f.calls) == 1
    f.result = {"structuredContent": {"events": []}}
    assert c.call("list_events", args, ch, "allow_once") == {"events": []}
    reply = f.calls[1]
    assert reply["arguments"] == args and reply["requestState"] == "opaque-provider-state"
    assert reply["inputResponses"]["approval_choice"]["content"] == {
        "approval_choice": "ALLOW_ONCE"
    }
    with pytest.raises(GoogleError):
        c.call("list_events", args, ch, "allow_once")
    assert len(f.calls) == 2


def test_protocol_scope_and_malformed_challenges(tmp_path):
    f, s, o, k = workspace(tmp_path)
    f.protocol = "2025-06-18"
    with pytest.raises(GoogleError):
        s.open(o, "calendar", k).call("list_events", {})
    f.protocol = PROTOCOL
    f.scope += " other"
    with pytest.raises(GoogleError):
        s.open(o, "calendar", k)
    f.scope = " ".join(grant_scopes("calendar"))
    c = s.open(o, "calendar", k)
    for result in [
        challenge() | {"requestState": ""},
        challenge() | {"inputRequests": {"arbitrary": {}}},
        {"isError": True, "content": [{"text": "private-fixture"}]},
        {"structuredContent": {"x": "a" * 1100000}},
    ]:
        f.result = result
        with pytest.raises(GoogleError) as exc:
            c.call("list_events", {})
        assert "private-fixture" not in str(exc.value)
    f.status = 429
    with pytest.raises(GoogleError, match="google_rate_limited"):
        c.call("list_events", {})
    f.tool = "unrelated"
    with pytest.raises(GoogleError):
        s.open(o, "calendar", k).call("list_events", {})


@pytest.mark.parametrize("stale", [False, True])
def test_wrong_selected_identity_or_lost_session_revokes_incomplete_enrollment(tmp_path, stale):
    f = GoogleFixture()
    store = Workspace(
        tmp_path / "private",
        vault=TestVault(),
        prepare=lambda p: p.mkdir(exist_ok=True),
        transport=httpx.MockTransport(f.handle),
    )
    owner = str(uuid4())
    op, _, threads = browser(lambda q: visit(q, code="fixture", state=q["state"]))
    checks = iter((True, False))
    with pytest.raises(GoogleError):
        store.enroll(
            owner,
            "calendar",
            CLIENT,
            op,
            "Synthetic",
            lambda: next(checks),
            expected_email="fixture@example.invalid" if stale else "unrelated@example.invalid",
        )
    threads[0].join()
    assert f.revoked and not store.list(owner)


def test_real_windows_envelope_with_invented_credentials(tmp_path):
    import os

    if os.name != "nt":
        pytest.skip("Windows private user protection")
    f = GoogleFixture()
    store = Workspace(
        tmp_path / "private",
        prepare=lambda p: p.mkdir(exist_ok=True),
        transport=httpx.MockTransport(f.handle),
    )
    owner = str(uuid4())
    key = enroll(store, owner)
    path, _ = store.slot(owner, "calendar")
    assert b"test-refresh" not in path.read_bytes()
    assert store.open(owner, "calendar", key).call("list_events", {}) == {"events": []}
    assert store.disconnect(owner, "calendar")
    assert not path.exists()
