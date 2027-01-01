"""Opt-in loopback container and generated profile only. No enrolled task or actual service."""

import os
import socket
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from test_container_backup import tool
from test_recovery import recovery_database as recovery_database

from ada.api import create_app
from ada.auth import create_user
from ada.config import Settings
from ada.db import connect
from ada.host_backup import refresh_ledger
from ada.host_security import private_directory, protect
from ada.providers import FakeProvider


@pytest.mark.skipif(
    os.name != "nt" or not os.environ.get("ADA_TEST_BACKUP_CONTAINER"),
    reason="Requires separate test-only PostgreSQL 17 container",
)
def test_nightly_container_restore(recovery_database, tmp_path, monkeypatch):
    from test_journal import change, grant, save_entry
    from test_work import setup

    url, _, _ = recovery_database
    source = make_url(url)
    assert source.host == "127.0.0.1" and source.database.startswith("ada_recovery_fixture_")
    container = os.environ["ADA_TEST_BACKUP_CONTAINER"]
    tool.local_container(container, source.port)
    root, mirror, journal = (
        private_directory(tmp_path / name) for name in ("first", "second", "journal")
    )
    (root / "backup-key.dpapi").write_bytes(
        protect(b"stand-in nightly installation secret for isolated tests")
    )
    settings = Settings(
        database_url=url,
        provider="fake",
        journal_root=str(journal),
        consolidation_worker_enabled=False,
    )
    engine, sessions = connect(url)
    owner, token = create_user(sessions, "Nightly recovery fixture")
    app = create_app(settings, FakeProvider(), sessions)
    with TestClient(app) as client:
        h = {"client": client, "a": {"Authorization": "Bearer " + token}, "a_id": owner}
        _, scope = setup(h)
        path = f"/v1/scopes/{scope}/journal"
        assert client.put(path + "/access", headers=h["a"], json=grant()).status_code == 200
        entry, _ = save_entry(h, path, change())
        wanted = entry.read_bytes()
    engine.dispose()
    refresh_ledger(None, root, settings)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = SimpleNamespace(
        folder=root,
        journal=journal,
        database=source.database,
        container=container,
        port=port,
        copy_to=mirror,
        approve_retention=True,
        action="nightly",
    )
    original = tool.operations.restore
    restored = []

    def checked(*a, **kw):
        result = original(*a, **kw)
        assert result["quarantined"]
        restored.append(next(kw["file_target"].rglob("*.md")).read_bytes() == wanted)
        return result

    monkeypatch.setattr(tool.operations, "restore", checked)
    monkeypatch.setattr(tool.operations, "pg_tool", tool.operations.pg_tool)
    monkeypatch.setattr(tool.operations, "pg_stream", tool.operations.pg_stream)
    result = tool.nightly(args)
    assert result.code == "verified", result.code
    assert result.copied_at and result.rehearsed_at and restored == [True]
    assert not list(mirror.glob("*.dpapi")) and len(list(mirror.glob("*.adaenc"))) == 2
    assert tool.nightly(args).generations == 1 and restored == [True]
    from ada.rehearsal import Rehearsal

    drill = Rehearsal(settings.model_copy(update={"feature_backup_root": str(root)}))
    preview = drill.inspect(owner)
    assert preview.entries == 1 and preview.ready
    verified = drill.run(owner, preview)
    assert verified["open_sessions"] == 0 and verified["tables"] == preview.tables
