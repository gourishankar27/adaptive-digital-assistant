"""Closed client for Google's hosted MCP servers. Only listed read tools can be called."""

import json
import time

import httpx

from ada.google_account import GoogleError

PROTOCOL_VERSION = "2025-06-18"
DEADLINE_SECONDS = 20
RESPONSE_BYTES = 1024 * 1024
SERVERS = {"calendar": "https://calendarmcp.googleapis.com/mcp/v1"}
READ_TOOLS = {
    "calendar": frozenset({"list_calendars", "list_events", "search_events", "get_event"})
}


def _message(content_type, raw):
    text = raw.decode("utf-8")
    if content_type.split(";")[0].strip().lower() == "text/event-stream":
        # One stateless request has one response event; join its data lines.
        text = "\n".join(
            line[5:].removeprefix(" ") for line in text.splitlines() if line.startswith("data:")
        )
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("invalid message")
    return value


class GoogleMcp:
    def __init__(self, account, transport=None):
        self.account, self.transport = account, transport

    def _request(self, service, method, params, token=None):
        started = time.monotonic()
        headers = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            with httpx.Client(
                timeout=httpx.Timeout(DEADLINE_SECONDS, connect=5),
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                with client.stream(
                    "POST",
                    SERVERS[service],
                    headers=headers,
                    json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                ) as response:
                    if response.status_code != 200:
                        return response.status_code, None
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw.extend(chunk)
                        if len(raw) > RESPONSE_BYTES:
                            raise GoogleError("google_response_too_large")
                        if time.monotonic() - started > DEADLINE_SECONDS:
                            raise GoogleError("google_timeout")
                    message = _message(response.headers.get("content-type", ""), raw)
            result = message.get("result")
            if message.get("id") != 1 or not isinstance(result, dict):
                raise GoogleError("google_request_rejected")
            return 200, result
        except httpx.TimeoutException:
            raise GoogleError("google_timeout") from None
        except (httpx.HTTPError, ValueError):
            raise GoogleError("google_unavailable") from None

    def verify(self, service):
        """Refuse to continue if Google no longer describes our tools as read-only."""
        status, result = self._request(service, "tools/list", {})
        if status != 200:
            raise GoogleError("google_unavailable")
        found = {
            tool.get("name"): tool.get("annotations")
            for tool in result.get("tools") or []
            if isinstance(tool, dict)
        }
        for name in READ_TOOLS[service]:
            hints = found.get(name)
            if (
                not isinstance(hints, dict)
                or hints.get("readOnlyHint") is not True
                or hints.get("destructiveHint") is True
            ):
                raise GoogleError("google_tool_changed")

    def call(self, service, tool, arguments):
        if service not in SERVERS or tool not in READ_TOOLS[service]:
            raise GoogleError("google_tool_not_allowed")
        params = {"name": tool, "arguments": arguments}
        token = self.account.access_token()
        status, result = self._request(service, "tools/call", params, token)
        if status == 401:
            # Reads are safe to repeat once with a fresh token.
            token = self.account.access_token(rejected=token)
            status, result = self._request(service, "tools/call", params, token)
        if status != 200:
            raise GoogleError(
                {
                    401: "google_access_rejected",
                    403: "google_permission_missing",
                    404: "google_item_not_found",
                    429: "google_rate_limited",
                }.get(status, "google_unavailable")
            )
        if result.get("isError"):
            raise GoogleError("google_request_rejected")
        value = result.get("structuredContent")
        if value is None:
            try:
                value = json.loads(result["content"][0]["text"])
            except (KeyError, IndexError, TypeError, ValueError):
                value = None
        if not isinstance(value, dict):
            raise GoogleError("google_response_invalid")
        return value
