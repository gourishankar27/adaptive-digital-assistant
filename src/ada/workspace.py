"""Owner-bound, separately provisioned Workspace credentials and stateless MCP.

No credential or remote approval ever enters ADA's database. Network methods must
be called outside transactions and only by the bounded connected adapter.
"""

import base64
import json
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from cryptography.exceptions import InvalidTag

from ada import host_security
from ada.connected import Account
from ada.errors import ServiceError
from ada.google_account import TOKEN_URL, GoogleError, _post, authorize, revoke
from ada.google_mcp import DEADLINE_SECONDS, RESPONSE_BYTES, _message
from ada.proposals import fingerprint

PROTOCOL = "2026-07-28"
USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"
AUTH = "https://www.googleapis.com/auth/"
ENDPOINTS = {"calendar": "https://calendarmcp.googleapis.com/mcp/v1"}
ENDPOINTS["calendar_create"] = ENDPOINTS["calendar"]
PERMISSIONS = {"calendar": "calendar.events.readonly", "calendar_create": "calendar.events"}
PERMISSIONS["calendar_change"] = "calendar.events"
TOOLS = {"calendar": {"list_events": True}, "calendar_create": {"create_event": False}}
PERMISSIONS["gmail"] = "gmail.readonly"
ENDPOINTS["gmail"] = "https://gmailmcp.googleapis.com/mcp/v1"
TOOLS["gmail"] = {"search_threads": True, "get_message": True}
PREFIX = "io.modelcontextprotocol/"
META = {
    PREFIX + "protocolVersion": PROTOCOL,
    PREFIX + "clientInfo": {"name": "ADA", "version": "1.0"},
    PREFIX + "clientCapabilities": {"elicitation": {"form": {}}},
}
STORE_ERRORS = (
    ValueError,
    OSError,
    TypeError,
    KeyError,
    InvalidTag,
    host_security.HostError,
    subprocess.SubprocessError,
)


def grant_scopes(purpose):
    return ("openid", AUTH + "userinfo.email", AUTH + PERMISSIONS[purpose])


def verify_scopes(purpose, raw):
    if not isinstance(raw, str) or {
        AUTH + "userinfo.email" if s == "email" else s for s in raw.split()
    } != set(grant_scopes(purpose)):
        raise GoogleError("google_unexpected_permission")


def identity(token, transport, expected_email=None):
    if not isinstance(token, str) or not token:
        raise GoogleError("google_sign_in_expired")
    try:
        with httpx.Client(
            transport=transport, trust_env=False, timeout=8, follow_redirects=False
        ) as client:
            r = client.get(USERINFO, headers={"Authorization": "Bearer " + token})
        if r.status_code != 200 or len(r.content) > 16384:
            raise ValueError
        data = r.json()
        if (
            not isinstance(data["sub"], str)
            or not 1 <= len(data["sub"]) <= 255
            or data["email_verified"] is not True
            or not isinstance(data["email"], str)
            or expected_email is not None
            and data["email"].casefold() != expected_email.casefold()
        ):
            raise ValueError
        return data["sub"]
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise GoogleError("google_identity_unverified") from None


class Workspace:
    def __init__(
        self, root, *, vault=host_security, prepare=host_security.private_directory, transport=None
    ):
        self.root = Path(root)
        self.vault, self.prepare, self.transport = vault, prepare, transport
        self.mutex = threading.RLock()

    def slot(self, owner, purpose):
        if (
            not self.root.is_absolute()
            or str(self.root).startswith(("//", chr(92) * 2))
            or purpose not in PERMISSIONS
        ):
            raise GoogleError("google_storage_unavailable")
        name = f"ada-workspace-v1-{UUID(str(owner))}-{purpose}"
        return host_security.no_redirect(self.root / (name + ".json")), name.encode("ascii")

    def load(self, owner, purpose):
        try:
            path, salt = self.slot(owner, purpose)
            if not path.is_file():
                return None
            if path.stat().st_size > 65536:
                raise ValueError
            raw = base64.b64decode(json.loads(path.read_bytes())["sealed"], validate=True)
            data = json.loads(self.vault.unprotect(raw, salt))
            if data["owner"] != owner or data["purpose"] != purpose:
                raise ValueError
            verify_scopes(purpose, data["scope"])
            UUID(data["account_id"])
            return data
        except STORE_ERRORS:
            raise GoogleError("google_storage_unavailable") from None

    def list(self, owner):
        try:
            result = []
            for purpose in PERMISSIONS:
                data = self.load(owner, purpose)
                if data:
                    result.append(
                        Account(account_id=data["account_id"], label=data["label"], purpose=purpose)
                    )
            return result
        except (GoogleError, ValueError):
            raise ServiceError(503, "connected_storage_unavailable") from None

    def enroll(self, owner, purpose, client, open_url, label, current, *, expected_email=None):
        if not label.strip() or not label.isprintable() or len(label) > 64 or not current():
            raise GoogleError("google_enrollment_invalid")
        try:
            path, salt = self.slot(owner, purpose)
            if path.exists():
                raise GoogleError("google_already_connected")
            self.prepare(self.root)
            if self.vault.unprotect(self.vault.protect(b"check", salt), salt) != b"check":
                raise ValueError
        except STORE_ERRORS:
            raise GoogleError("google_storage_unavailable") from None
        status, data = authorize(client, open_url, grant_scopes(purpose), self.transport)
        refresh = data.get("refresh_token")
        if status != 200 or not isinstance(refresh, str) or not refresh:
            raise GoogleError("google_sign_in_failed")
        try:
            verify_scopes(purpose, data.get("scope"))
            sub = identity(data.get("access_token"), self.transport, expected_email)
            key = uuid4()
            payload = dict(
                **client,
                refresh_token=refresh,
                scope=data["scope"],
                subject=sub,
                label=label.strip(),
                owner=owner,
                purpose=purpose,
                account_id=str(key),
            )
            if not current():
                raise GoogleError("google_session_expired")
            with self.mutex:
                if path.exists():
                    raise GoogleError("google_already_connected")
                raw = self.vault.protect(json.dumps(payload).encode(), salt)
                host_security.atomic_json(path, {"sealed": base64.b64encode(raw).decode("ascii")})
            return key
        except Exception as e:
            try:
                revoke(refresh, self.transport)
            except GoogleError:
                pass
            if isinstance(e, GoogleError):
                raise
            raise GoogleError("google_storage_unavailable") from None

    def disconnect(self, owner, purpose):
        try:
            with self.mutex:
                path, _ = self.slot(owner, purpose)
                try:
                    data = self.load(owner, purpose)
                finally:
                    path.unlink(missing_ok=True)
            return bool(data and revoke(data["refresh_token"], self.transport))
        except STORE_ERRORS:
            raise GoogleError("google_storage_unavailable") from None
        except GoogleError:
            return False

    def check(self, owner, purpose, key):
        data = self.load(owner, purpose)
        if not data or data["account_id"] != str(key):
            raise GoogleError("google_not_connected")
        return data

    def open(self, owner, purpose, key):
        data = self.check(owner, purpose, key)
        status, result = _post(
            self.transport,
            TOKEN_URL,
            {k: data[k] for k in ("client_id", "client_secret", "refresh_token")}
            | {"grant_type": "refresh_token"},
        )
        token = result.get("access_token")
        ttl = result.get("expires_in")
        if status != 200 or type(ttl) is not int or ttl <= 10:
            raise GoogleError("google_sign_in_expired")
        if "scope" in result:
            verify_scopes(purpose, result["scope"])
        if identity(token, self.transport) != data["subject"]:
            raise GoogleError("google_account_changed")
        return WorkspaceSession(
            self, owner, purpose, key, token, time.monotonic() + min(120, ttl - 10)
        )


@dataclass(repr=False)
class Pending:
    title: str
    message: str
    request_state: str
    binding: str
    id: UUID = field(default_factory=uuid4)
    used: bool = False
    lock: object = field(default_factory=threading.Lock)

    def consume(self, binding, choice):
        with self.lock:
            if self.used or self.binding != binding or choice not in ("allow_once", "deny_once"):
                raise GoogleError("google_challenge_invalid")
            self.used = True
            return {
                "requestState": self.request_state,
                "inputResponses": {
                    "approval_choice": {
                        "action": "accept",
                        "content": {"approval_choice": choice.upper()},
                    }
                },
            }


def parse_challenge(result, binding):
    try:
        requests = result["inputRequests"]
        req = requests["approval_choice"]
        p = req["params"]
        state = result["requestState"]
        schema = p["requestedSchema"]
        prop = schema["properties"]["approval_choice"]
        choices = prop["enum"]
        if (
            set(requests) != {"approval_choice"}
            or req["method"] != "elicitation/create"
            or p["mode"] != "form"
            or schema["type"] != "object"
            or set(schema["properties"]) != {"approval_choice"}
            or schema["required"] != ["approval_choice"]
            or prop["type"] != "string"
            or not isinstance(choices, list)
            or not {"ALLOW_ONCE", "DENY_ONCE"} <= set(choices)
            or not isinstance(state, str)
            or not 1 <= len(state) <= 16384
        ):
            raise ValueError
        title = prop.get("title", "Google approval")
        message = p["message"]
        if not all(
            isinstance(s, str)
            and s.strip()
            and len(s) <= 4096
            and all(c.isprintable() or c in "\r\n\t" for c in s)
            for s in [message, title]
        ):
            raise ValueError
        return Pending(title, message, state, binding)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise GoogleError("google_challenge_unsupported") from None


class WorkspaceSession:
    def __init__(self, store, owner, purpose, key, token, expires):
        self.store, self.owner, self.purpose, self.key = store, owner, purpose, key
        self.token, self.expires = token, expires
        self.verified = set()
        self.serial = str(uuid4())

    def rpc(self, method, params):
        self.store.check(self.owner, self.purpose, self.key)
        if time.monotonic() >= self.expires:
            raise GoogleError("google_sign_in_expired")
        rid = str(uuid4())
        packet = {
            "jsonrpc": "2.0",
            "id": rid,
            "method": method,
            "params": params | {"_meta": META},
        }
        headers = {
            "Authorization": "Bearer " + self.token,
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL,
            "Accept-Language": "en",
            # Google answers 400 "Header mismatch" unless these repeat the body.
            "Mcp-Method": method,
        }
        if method == "tools/call":
            headers["Mcp-Name"] = params["name"]
        try:
            started = time.monotonic()
            with (
                httpx.Client(
                    transport=self.store.transport,
                    trust_env=False,
                    follow_redirects=False,
                    timeout=httpx.Timeout(DEADLINE_SECONDS, connect=5),
                ) as client,
                client.stream(
                    "POST", ENDPOINTS[self.purpose], headers=headers, json=packet
                ) as response,
            ):
                if response.status_code != 200:
                    raise GoogleError(
                        {
                            401: "google_sign_in_expired",
                            403: "google_permission_missing",
                            429: "google_rate_limited",
                        }.get(response.status_code, "google_unavailable")
                    )
                raw = bytearray()
                for chunk in response.iter_bytes(65536):
                    raw.extend(chunk)
                    if len(raw) > RESPONSE_BYTES or time.monotonic() - started > DEADLINE_SECONDS:
                        raise ValueError
                kind = response.headers.get("content-type", "")
                if kind.split(";")[0].strip().lower() not in (
                    "application/json",
                    "text/event-stream",
                ):
                    raise ValueError
                value = _message(kind, raw)
                if response.headers.get("MCP-Protocol-Version", PROTOCOL) != PROTOCOL:
                    raise ValueError
            if value.get("id") != rid or value.get("jsonrpc") != "2.0" or "error" in value:
                raise ValueError
            result = value["result"]
            if not isinstance(result, dict) or result.get("isError"):
                raise ValueError
            if result.get("_meta", {}).get(PREFIX + "protocolVersion", PROTOCOL) != PROTOCOL:
                raise ValueError
            return result
        except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
            raise GoogleError("google_response_invalid") from None

    def verify(self, tool):
        permitted = TOOLS.get(self.purpose, {})
        if tool not in permitted:
            raise GoogleError("google_tool_not_allowed")
        if tool in self.verified:
            return
        discovery = self.rpc("server/discover", {})
        if not isinstance(discovery.get("_meta", {}).get(PREFIX + "serverInfo"), dict):
            raise GoogleError("google_protocol_unsupported")
        entries = self.rpc("tools/list", {}).get("tools")
        if not isinstance(entries, list):
            raise GoogleError("google_tool_changed")
        matching = [v for v in entries if isinstance(v, dict) and v.get("name") == tool]
        hints = matching[0].get("annotations") if len(matching) == 1 else None
        if (
            not isinstance(hints, dict)
            or hints.get("readOnlyHint") is not permitted[tool]
            or (permitted[tool] and hints.get("destructiveHint") is True)
        ):
            raise GoogleError("google_tool_changed")
        if tool == "create_event":
            try:
                schema = matching[0]["inputSchema"]["properties"]
                supported = "NONE" in schema["notificationLevel"]["enum"] and all(
                    schema[k]["type"] == "boolean"
                    for k in ("useDefaultReminders", "addGoogleMeetUrl")
                )
            except (KeyError, TypeError):
                supported = False
            if not supported:
                raise GoogleError("google_tool_changed")
        self.verified.add(tool)

    def call(self, tool, arguments, pending=None, choice=None, *, authorize_effect=None):
        self.verify(tool)
        if not TOOLS[self.purpose][tool] and authorize_effect is None:
            raise GoogleError("google_confirmation_required")
        binding = fingerprint([self.serial, tool, arguments])
        params = {"name": tool, "arguments": arguments}
        if pending:
            params.update(pending.consume(binding, choice))
        elif choice is not None:
            raise GoogleError("google_challenge_invalid")
        if authorize_effect:
            authorize_effect()
        result = self.rpc("tools/call", params)
        if result.get("resultType") == "input_required":
            if pending:
                raise GoogleError("google_challenge_unsupported")
            return parse_challenge(result, binding)
        if result.get("resultType", "complete") != "complete" or "inputRequests" in result:
            raise GoogleError("google_response_invalid")
        if choice == "deny_once":
            raise GoogleError("google_denied")
        value = result.get("structuredContent")
        if value is None:
            try:
                value = json.loads(result["content"][0]["text"])
            except (ValueError, KeyError, TypeError, IndexError, RecursionError):
                pass
        if not isinstance(value, dict):
            raise GoogleError("google_response_invalid")
        return value
