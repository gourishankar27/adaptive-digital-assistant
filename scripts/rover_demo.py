"""Standalone fictional rover. Called through a private pipe by the Windows demo."""

import json
import os
import re
import secrets
import socket
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
KIND = "ada-rover-fiction-v1"
ID = r"[0-9a-f-]{36}"
FEATURES = ("mind", "said_by", "ideas", "honest_friend", "drawings")


def valid(profile):
    return bool(re.fullmatch(r"Rover[0-9a-f]{32}", profile) and UUID(hex=profile[5:]).version == 4)


_internal = threading.local()


def offline(event, args):
    if (
        event == "socket.connect"
        and getattr(_internal, "pair", False)
        and args[1][0] in ("127.0.0.1", "::1")
    ):
        return
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "subprocess.Popen",
        "os.system",
    }:
        raise PermissionError("offline_demo")


def allowed(method, path):
    only = {
        "GET": rf"/(__demo__/identity|v1/(me|me/features|capabilities|scopes/{ID}/decisions|requests/{ID}/delivery))",
        "POST": rf"/v1/(auth/(login|logout|refresh)|conversations/{ID}/messages|requests/{ID}/(idea|second-look)|scopes/{ID}/drawings)",
        "PUT": rf"/v1/requests/{ID}/said-by",
    }
    return method in only and bool(re.fullmatch(only[method], path))


def seed(app, token):
    from fastapi.testclient import TestClient

    client = TestClient(app)
    client.headers["Authorization"] = f"Bearer {token}"

    def call(method, path, **body):
        response = client.request(method, "/v1/" + path, json=body or None)
        response.raise_for_status()
        return response.json()

    sid = call("POST", "scopes", name="Rover lab", kind="personal")["id"]
    for key in FEATURES:
        state = call("GET", "me/features?scope_id=" + sid)
        call(
            "PUT",
            "me/features",
            feature=key,
            enabled=True,
            scope_id=sid,
            home_id=state["home_id"],
            epoch=state["epoch"],
            expected_revision=state["revision"],
            operation_id=str(uuid4()),
        )
    style = call("POST", "personalities", name="ADA", warmth="warm", detail="balanced")
    cid = call(
        "POST", "conversations", scope_id=sid, personality_id=style["id"], title="The glass rover"
    )["id"]
    return sid, cid


@contextmanager
def box(profile, password):
    if not valid(profile) or not re.fullmatch(r"[A-Za-z0-9_-]{32,80}", password):
        raise ValueError("demo_identity")
    from alembic import command
    from alembic.config import Config
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from fastapi import FastAPI, Response

    from ada.api import create_app
    from ada.auth import create_user
    from ada.config import Settings
    from ada.db import connect
    from ada.providers import Completion, FakeProvider

    class Script(FakeProvider):
        model = "fictional-rover-v1"

        def complete(self, messages):
            return Completion("The rover is on the test track.", self.model)

    class Answer:
        def complete(self, messages, schema, **kwargs):
            if schema["title"] != "Suggestion":
                raise ValueError("unscripted_scene")
            current = json.loads(messages[-1]["content"])["items"]["current"]
            value = (
                None
                if "already" in current
                else dict(
                    source="current",
                    text="What if we cast a shadow beside each wheel and compare both paths?",
                )
            )
            return Completion(json.dumps({"proposal": value}), Script.model)

    class Seal:
        key = AESGCM(secrets.token_bytes(32))

        def protect(self, value, purpose):
            nonce = secrets.token_bytes(12)
            return nonce + self.key.encrypt(nonce, value, purpose)

        def unprotect(self, value, purpose):
            return self.key.decrypt(value[:12], value[12:], purpose)

    previous = os.environ.get("ADA_DATABASE_URL")
    with tempfile.TemporaryDirectory(prefix=profile) as folder:
        url = "sqlite:///" + (Path(folder) / "rover.db").as_posix()
        os.environ["ADA_DATABASE_URL"] = url
        try:
            cfg = Config(str(ROOT / "alembic.ini"))
            cfg.set_main_option("script_location", (ROOT / "migrations").as_posix())
            command.upgrade(cfg, "head")
        finally:
            if previous is None:
                os.environ.pop("ADA_DATABASE_URL", None)
            else:
                os.environ["ADA_DATABASE_URL"] = previous
        engine, sessions = connect(url)
        try:
            settings = Settings(
                _env_file=None,
                database_url=url,
                features=",".join(FEATURES),
                provider="fake",
                consolidation_worker_enabled=False,
                scheduler_enabled=False,
            )
            app = create_app(settings, Script(), sessions)
            app.state.features.history.vault = Seal()
            app.state.features.generation.provider = Answer()
            owner, token = create_user(sessions, "Rover pilot")
            sid, cid = seed(app, token)
            app.state.passwords.set_password(owner, "rover", password)

            gateway = FastAPI(openapi_url=None)

            @gateway.get("/__demo__/identity", include_in_schema=False)
            def identity():
                return dict(kind=KIND, instance=profile)

            @gateway.middleware("http")
            async def limit(request, next_call):
                if not allowed(request.method, request.url.path):
                    return Response(status_code=404)
                return await next_call(request)

            gateway.mount("/", app)
            yield gateway, sid, cid
        finally:
            engine.dispose()


def main():
    if not sys.flags.isolated or sys.stdin.isatty():
        return 2
    profile, password = sys.stdin.readline(160).strip().split(" ")
    if not valid(profile):
        return 2
    for name in list(os.environ):
        if name.upper() not in {"TEMP", "TMP", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE"}:
            del os.environ[name]
    sys.path.insert(0, str(ROOT / "src"))
    import uvicorn

    with tempfile.TemporaryDirectory(prefix="Rover") as folder:
        previous = Path.cwd()
        os.chdir(folder)
        try:
            # On Windows asyncio creates its wakeup socket pair over loopback.
            pair = socket.socketpair

            def internal_pair(*a, **kw):
                _internal.pair = True
                try:
                    return pair(*a, **kw)
                finally:
                    _internal.pair = False

            socket.socketpair = internal_pair
            sys.addaudithook(offline)
            with box(profile, password) as (app, sid, cid), socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
                if port in (8000, 18764) or port < 1024:
                    return 2

                class Service(uvicorn.Server):
                    async def startup(self, sockets=None):
                        await super().startup(sockets)
                        if self.started:
                            print(f"{KIND} {port} {sid} {cid}", flush=True)

                server = Service(
                    uvicorn.Config(
                        app,
                        host="127.0.0.1",
                        port=port,
                        workers=1,
                        access_log=False,
                        log_level="error",
                        ws="none",
                        proxy_headers=False,
                    )
                )

                def watch():
                    sys.stdin.read(1)
                    server.should_exit = True

                threading.Thread(target=watch, daemon=True).start()
                server.run(sockets=[listener])
        finally:
            os.chdir(previous)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
