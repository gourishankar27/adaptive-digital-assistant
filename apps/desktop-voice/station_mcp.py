"""Pinned MCP server and caller. Local byte transport, no ambient server discovery."""

import hashlib
import json
import time
from uuid import UUID, uuid4

PROTOCOL = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"
META = {
    PREFIX + "protocolVersion": PROTOCOL,
    PREFIX + "clientInfo": {"name": "ADA", "version": "1.0.0"},
    PREFIX + "clientCapabilities": {},
}
DISCOVERY = dict(
    resultType="complete",
    supportedVersions=[PROTOCOL],
    capabilities={"tools": {}},
    _meta={PREFIX + "serverInfo": {"name": "ada-text-measure", "version": "1.0.0"}},
)
TOOL = dict(
    name="measure_text",
    description="Count words and characters in supplied text.",
    annotations=dict(
        readOnlyHint=True, destructiveHint=False, openWorldHint=False, idempotentHint=True
    ),
    inputSchema={
        "type": "object",
        "properties": {"text": {"type": "string", "maxLength": 65536}},
        "required": ["text"],
        "additionalProperties": False,
    },
    outputSchema={
        "type": "object",
        "properties": {
            k: {"type": "integer", "minimum": 0, "maximum": 65536} for k in ("words", "characters")
        },
        "required": ["words", "characters"],
        "additionalProperties": False,
    },
)
LISTING = dict(resultType="complete", tools=[TOOL])
PIN = "731f16f214bd19868ec5a22778c701016b555a0c00a45a739d992718d1caf6ed"


class Unavailable(Exception):
    pass


def guard(ok):
    if not ok:
        raise Unavailable()


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def decode(data, limit):
    guard(type(data) is bytes and len(data) <= limit)

    def unique(fields):
        result = dict(fields)
        guard(len(result) == len(fields))
        return result

    return json.loads(data.decode("utf-8"), object_pairs_hook=unique)


def measured(text):
    return dict(
        resultType="complete",
        content=[],
        structuredContent=dict(words=len(text.split()), characters=len(text)),
        isError=False,
    )


def server(frame):
    """Exactly one request and response. No streaming, callbacks or external transports."""
    req = decode(frame, 150000)
    guard(set(req) == {"jsonrpc", "id", "method", "params"} and req["jsonrpc"] == "2.0")
    ident = req["id"]
    guard(isinstance(ident, str) and str(UUID(ident)) == ident)
    params = req["params"]
    guard(params.get("_meta") == META)
    method = req["method"]
    if method in ("server/discover", "tools/list"):
        guard(len(params) == 1)
        result = DISCOVERY if method == "server/discover" else LISTING
    else:
        guard(
            method == "tools/call"
            and set(params) == {"_meta", "name", "arguments"}
            and params["name"] == "measure_text"
        )
        args = params["arguments"]
        guard(
            set(args) == {"text"}
            and type(args["text"]) is str
            and len(args["text"].encode()) <= 65536
        )
        result = measured(args["text"])
    return encode({"jsonrpc": "2.0", "id": ident, "result": result})


def run(text, live, exchange=server, clock=time.monotonic):
    try:
        guard(hashlib.sha256(encode([PROTOCOL, DISCOVERY, LISTING])).hexdigest() == PIN)
        guard(type(text) is str and 0 < len(text.encode()) <= 65536)
        deadline = clock() + 1.0

        def request(method, expected, **args):
            guard(live() and clock() < deadline)
            key = str(uuid4())
            frame = encode(
                dict(jsonrpc="2.0", id=key, method=method, params={"_meta": META, **args})
            )
            reply = decode(exchange(frame), 4096)
            guard(live() and clock() < deadline)
            # Compare canonical bytes, including type, identity and all metadata.
            guard(encode(reply) == encode(dict(jsonrpc="2.0", id=key, result=expected)))
            return reply["result"]

        request("server/discover", DISCOVERY)
        request("tools/list", LISTING)
        return request("tools/call", measured(text), name="measure_text", arguments={"text": text})[
            "structuredContent"
        ]
    except Exception:
        raise Unavailable() from None
