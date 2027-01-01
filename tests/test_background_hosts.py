"""Two real, exclusive GPU-free host startup paths using disposable Windows profiles."""

import asyncio
import os
import socket
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
import uvicorn
from sqlalchemy.engine import make_url
from test_recovery import recovery_database  # noqa: F401
from test_reflection import SAFE_RESOURCES

from ada import host_health, host_runtime, host_supervisor
from ada.config import Settings
from ada.host_security import private_directory, timestamp


@pytest.mark.skipif(os.name != "nt", reason="Windows-only host ACL")
@pytest.mark.parametrize("supervised", [False, True])
def test_observer_on_real_listener(recovery_database, tmp_path, monkeypatch, supervised):  # noqa: F811
    url, _, _ = recovery_database
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost") and parsed.database.startswith(
        "ada_recovery_fixture_"
    )
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    settings = Settings(
        _env_file=None,
        provider="fake",
        database_url=url,
        features="background,time_sense",
        scheduler_enabled=False,
        consolidation_worker_enabled=False,
    )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    seen = []

    def sensor(root):
        assert root.is_relative_to(tmp_path)
        seen.append(1)
        return SAFE_RESOURCES

    def snapshot(*args, sampled):
        return {
            "observed_at": timestamp(),
            "resources": sampled,
            "discretionary_pause": None,
            "provider": "synthetic",
            "database": "ready",
        }

    monkeypatch.setattr(host_health, "resources", sensor)
    monkeypatch.setattr(host_supervisor, "observe", snapshot)
    serve = uvicorn.Server.serve
    checked = []

    async def exercise(server, *args, **kw):
        task = asyncio.create_task(serve(server, *args, **kw))
        try:
            for _ in range(400):
                if server.started or task.done():
                    break
                await asyncio.sleep(0.02)
            assert server.started and server.config.workers == 1 and seen == [1]
            async with httpx.AsyncClient(trust_env=False) as c:
                resp = await c.get(f"http://127.0.0.1:{port}/health/ready")
                assert resp.status_code == 200
            app = server.config.app
            assert app.state.reflection.resources() == SAFE_RESOURCES
            checked.append(app.state.features.background)
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=12)
            server.config.app.state.sessions.kw["bind"].dispose()

    monkeypatch.setattr(uvicorn.Server, "serve", exercise)
    if supervised:
        config = SimpleNamespace(port=port, poll_seconds=30, quiet_seconds=200, shutdown_seconds=4)
        host_supervisor.serve(
            config, private_directory(tmp_path / "operations"), settings, str(uuid4())
        )
    else:
        host_runtime.foreground(settings, "127.0.0.1", port)
    assert len(checked) == 1 and not checked[0].thread.is_alive()
