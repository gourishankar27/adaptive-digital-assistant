"""Authenticated encryption and native PostgreSQL restore rehearsal, never a live DB."""

import json
import os
import time
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from ada.api import create_app
from ada.auth import create_user, rotate_token
from ada.config import Settings
from ada.db import connect
from ada.operations import (
    RecoveryError,
    backup,
    deletion_ledger,
    read_artifact,
    restore,
    seal,
    unpack,
    unseal,
    write_artifact,
)


def test_native_conversation_restore_with_current_floor(recovery_database, tmp_path, monkeypatch):
    from conftest import RecordingProvider, make_conversation, send
    from sqlalchemy import select
    from test_chat_library import call, uid
    from test_history import TestVault
    from test_memory import add

    from ada import host_security
    from ada.models import Claim, Conversation, Event, SourceVersion

    url, binary, owned = recovery_database
    settings = Settings(
        database_url=url,
        provider="fake",
        conversation_controls_enabled=True,
        conversation_deletion_enabled=True,
        consolidation_worker_enabled=False,
        scheduler_enabled=False,
    )
    vault = TestVault()
    monkeypatch.setattr(host_security, "protect", vault.protect)
    monkeypatch.setattr(host_security, "unprotect", vault.unprotect)
    engine, sessions = connect(url)
    provider = RecordingProvider()
    app = create_app(settings, provider, sessions)
    password = "synthetic-recovery-case-library"
    try:
        owner, token = create_user(sessions, "Test library owner")
        with TestClient(app) as client:
            h = dict(sessions=sessions, client=client, a=dict(Authorization="Bearer " + token))
            cid, pid = make_conversation(h)
            other, _ = make_conversation(h)
            rid = uid()
            saved = send(h, other, "preserve reply", rid).json()
            private = call(h, "/new", dict(operation_id=uid(), mode="private"))["id"]
            call(h, "/private", dict(id=private, revision=0, request_id=uid(), content="sealed"))
            msg = "left-marker Python right-marker"
            assert send(h, cid, msg).status_code == 200
            with sessions() as db:
                source = db.scalar(select(SourceVersion).filter_by(content=msg))
                source_id, sid = source.id, source.scope_id
            claim = add(h, sid, dict(id=source_id, content=msg), span_start=12, span_end=18).json()
            archive = backup(url, binary, tmp_path, password, settings)["artifact"]
            plan = call(
                h, "/preview", dict(ids=[cid, private], keep=[claim["id"]], operation_id=uid())
            )
            assert not plan["blockers"]
            call(h, "/confirm", {k: plan[k] for k in ("token", "operation_id")})
            with sessions() as db:
                latest = deletion_ledger(db.connection())
            ledger = write_artifact(
                tmp_path / "floor.adaenc", json.dumps(latest).encode(), password
            )
            target = "ada_restore_" + uid().replace("-", "")[:12]
            owned.append(target)
            assert restore(url, binary, target, archive, ledger, password)["quarantined"]
            isolated, restored = connect(
                make_url(url).set(database=target).render_as_string(hide_password=False)
            )
            try:
                with restored() as db:
                    assert db.get(Conversation, cid) is None
                    assert not db.scalar(select(Event).filter_by(conversation_id=cid))
                    assert db.get(SourceVersion, source_id) is None
                    assert (
                        db.get(SourceVersion, db.get(Claim, claim["id"]).source_version_id).content
                        == "Python"
                    )
                    assert (
                        deletion_ledger(db.connection())["conversations"] == latest["conversations"]
                    )
                new_token = rotate_token(restored, "Test library owner")
                after = RecordingProvider()
                with TestClient(
                    create_app(
                        settings.model_copy(update={"database_url": str(isolated.url)}),
                        after,
                        restored,
                    )
                ) as fresh:
                    new = dict(client=fresh, a=dict(Authorization="Bearer " + new_token))
                    assert send(new, other, "preserve reply", rid).json() == saved
                    assert not after.calls
                    call(new, "/open", dict(id=private), status=410)
            finally:
                isolated.dispose()
    finally:
        engine.dispose()


def test_artifact_authentication_bounds_and_exclusive_creation(tmp_path, monkeypatch):
    from ada.operations import default_destination

    phrase = "Synthetic recovery phrase only"
    payload = b"Synthetic private content"
    encrypted = seal(payload, phrase)
    assert unseal(encrypted, phrase) == payload
    assert payload not in encrypted
    with pytest.raises(RecoveryError):
        unseal(encrypted, "wrong synthetic phrase")
    with pytest.raises(RecoveryError):
        unseal(encrypted[:-1] + bytes([encrypted[-1] ^ 1]), phrase)
    with pytest.raises(RecoveryError):
        seal(payload, "short")
    path = tmp_path / "backup.adaenc"
    write_artifact(path, payload, phrase)
    with pytest.raises(FileExistsError):
        write_artifact(path, b"replacement", phrase)
    assert read_artifact(path, phrase) == payload
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert default_destination() == tmp_path / "ADA" / "backups"
    with pytest.raises(RecoveryError):
        unpack(b"not a zip archive")


def test_standalone_recovery_import_registers_entire_private_inventory():
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from ada.inventory import content_tables; assert len(content_tables()) == 69",
        ],
        capture_output=True,
        timeout=15,
    )
    if result.returncode:
        raise AssertionError("Standalone recovery inventory registration failed")


def test_released_0015_artifact_restores_quarantined_then_upgrades(
    recovery_database, tmp_path, monkeypatch
):
    url, binary, owned = recovery_database
    config = Config("alembic.ini")
    command.downgrade(config, "0015")
    engine, sessions = connect(url)
    owner, legacy = create_user(sessions, "Public 0015 recovery owner")
    phrase = "Public synthetic recovery passphrase"
    try:
        receipt = backup(url, binary, tmp_path, phrase, Settings(database_url=url))
        manifest, _ = unpack(read_artifact(receipt["artifact"], phrase))
        assert manifest["head"] == "0015" and manifest["format"] == "ada-postgres-backup-v1"
        assert len(manifest["tables"]) == 54
        with sessions() as db:
            ledger = deletion_ledger(db.connection())
        ledger_path = write_artifact(
            tmp_path / "ledger.adaenc", json.dumps(ledger).encode(), phrase
        )
        target = "ada_restore_" + uuid4().hex[:12]
        owned.append(target)
        restore(url, binary, target, receipt["artifact"], ledger_path, phrase)
        restored_url = make_url(url).set(database=target).render_as_string(hide_password=False)
        monkeypatch.setenv("ADA_DATABASE_URL", restored_url)
        command.upgrade(config, "head")
        command.check(config)
        restored, restored_sessions = connect(restored_url)
        try:
            from ada.auth import token_hash
            from ada.login_models import PasswordCredential
            from ada.models import User

            with restored_sessions() as db:
                assert db.get(User, owner).token_hash != token_hash(legacy)
                assert db.get(PasswordCredential, owner) is None
        finally:
            restored.dispose()
    finally:
        engine.dispose()


@pytest.fixture
def recovery_database(monkeypatch):
    raw = os.environ.get("ADA_TEST_DATABASE_URL")
    binary = os.environ.get("ADA_TEST_PG_BIN")
    if not raw or not binary:
        pytest.skip("Native isolated PostgreSQL URL and binary folder required")
    source_name = "ada_recovery_fixture_" + uuid4().hex[:12]
    parsed = make_url(raw).set(query={})
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    owned = [source_name]
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{source_name}" TEMPLATE template0'))
    source_url = parsed.set(database=source_name).render_as_string(hide_password=False)
    monkeypatch.setenv("ADA_DATABASE_URL", source_url)
    command.upgrade(Config("alembic.ini"), "head")
    try:
        yield source_url, binary, owned
    finally:
        with admin.connect() as conn:
            for name in owned:
                conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_populated_restore_replay_revocation_and_latest_deletion_ledger(
    recovery_database, tmp_path
):
    from conftest import RecordingProvider
    from test_document_api import upload
    from test_memory import add, note
    from test_security import conversation, device_header, enroll

    url, binary, owned = recovery_database
    engine, sessions = connect(url)
    settings = Settings(database_url=url, provider="fake", consolidation_worker_enabled=False)
    provider = RecordingProvider()
    app = create_app(settings, provider, sessions)
    a_id, a_token = create_user(sessions, "Recovery Alice")
    b_id, b_token = create_user(sessions, "Recovery Bob")
    phrase = "Synthetic recovery phrase only"
    with TestClient(app) as client:
        h = {
            "client": client,
            "app": app,
            "settings": settings,
            "sessions": sessions,
            "provider": provider,
            "a_id": a_id,
            "b_id": b_id,
            "a": {"Authorization": "Bearer " + a_token},
            "b": {"Authorization": "Bearer " + b_token},
        }
        a = conversation(h)
        b = conversation(h, h["b"])
        source = note(h, a["scope_id"], "Synthetic recovery atlas uses cobalt.")
        claim = add(h, a["scope_id"], source, subject="atlas", predicate="color", value="cobalt")
        assert claim.status_code == 201
        document = upload(h, a["scope_id"], b"Synthetic recovery document cobalt.\n")
        assert document.status_code == 201
        device = enroll(h)
        assert device.status_code == 201
        key = device.json()["credential"]["id"]
        assert (
            client.post(f"/v1/security/credentials/{key}/revoke", headers=h["a"]).status_code == 200
        )
        assert client.get("/v1/me", headers=device_header(device)).status_code == 401
        rid, bid = str(uuid4()), str(uuid4())
        body = {"request_id": rid, "content": "Which color does the atlas use?"}
        original = client.post(f"/v1/conversations/{a['id']}/messages", headers=h["a"], json=body)
        assert original.status_code == 200
        original_json = original.json()
        peer_body = {"request_id": bid, "content": "Synthetic peer recovery"}
        peer = client.post(
            f"/v1/conversations/{b['id']}/messages", headers=h["b"], json=peer_body
        ).json()
        import importlib

        from test_security import FEATURE_SEEDS

        for number, (module, function) in enumerate(FEATURE_SEEDS):
            # Existing feature invariants require an initially empty database. Populate
            # each isolated schema, then copy its UUID-bound graph into the drill DB.
            schema = "recovery_seed_" + uuid4().hex[:12]
            with engine.begin() as conn:
                conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            seed_url = (
                make_url(url)
                .update_query_dict({"options": f"-csearch_path={schema}"})
                .render_as_string(hide_password=False)
            )
            with pytest.MonkeyPatch.context() as patch:
                patch.setenv("ADA_DATABASE_URL", seed_url)
                command.upgrade(Config("alembic.ini"), "head")
            seed_engine, seed_sessions = connect(seed_url)
            seed_settings = Settings(
                database_url=seed_url, provider="fake", consolidation_worker_enabled=False
            )
            seed_provider = RecordingProvider()
            seed_app = create_app(seed_settings, seed_provider, seed_sessions)
            owner, token = create_user(seed_sessions, f"Recovery feature {number}")
            other, other_token = create_user(seed_sessions, f"Recovery peer {number}")
            try:
                with TestClient(seed_app) as seed_client:
                    seeded = {
                        "client": seed_client,
                        "app": seed_app,
                        "sessions": seed_sessions,
                        "settings": seed_settings,
                        "provider": seed_provider,
                        "backend": "postgres",
                        "a_id": owner,
                        "b_id": other,
                        "a": {"Authorization": "Bearer " + token},
                        "b": {"Authorization": "Bearer " + other_token},
                    }
                    getattr(importlib.import_module(module), function)(seeded)
                    if module == "test_semantic_retrieval":
                        semantic = importlib.import_module(module)
                        _, scope, _, _ = semantic.setup(seeded)
                        assert semantic.rebuild(seeded, scope).json()["indexed"] == 1
                from ada.inventory import CONTENT_TABLES
                from ada.models import Base

                with engine.begin() as conn:
                    for table in Base.metadata.sorted_tables:
                        if table.name == "users" or table.name in CONTENT_TABLES:
                            conn.execute(
                                text(
                                    f'INSERT INTO public."{table.name}" SELECT * FROM "{schema}"."{table.name}"'
                                )
                            )
            finally:
                seed_engine.dispose()
                with engine.begin() as conn:
                    conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        app.state.passwords.set_password(a_id, "recovery-alice", "Public recovery passphrase only")
        password_session = app.state.passwords.login(
            "recovery-alice", "Public recovery passphrase only"
        )
        receipt = backup(url, binary, tmp_path, phrase, settings)
        artifact = Path(receipt["artifact"])
        manifest, _ = unpack(read_artifact(artifact, phrase))
        assert manifest["tables"]["requests"]["rows"] >= 2
        assert manifest["tables"]["document_uploads"]["rows"] >= 1
        for table in ("voice_inputs", "consolidation_jobs", "agent_runs", "embedding_entries"):
            assert manifest["tables"][table]["rows"] > 0
        with sessions() as db:
            ledger = deletion_ledger(db.connection())
        ledger_path = write_artifact(
            tmp_path / "ledger.adaenc", json.dumps(ledger).encode(), phrase
        )
        target = "ada_restore_" + uuid4().hex[:12]
        owned.append(target)
        recovered = restore(url, binary, target, artifact, ledger_path, phrase)
        assert recovered["quarantined"]
        restored_url = make_url(url).set(database=target).render_as_string(hide_password=False)
        restored_engine, restored_sessions = connect(restored_url)
        try:
            with restored_sessions() as db:
                assert (
                    db.scalar(
                        text("SELECT verifier FROM password_credentials WHERE owner_id=:owner"),
                        {"owner": a_id},
                    )
                    is None
                )
                assert (
                    db.scalar(
                        text("SELECT revoked_at FROM login_sessions WHERE id=:session"),
                        {"session": password_session["session_id"]},
                    )
                    is not None
                )
                assert (
                    db.scalar(
                        text("SELECT revoked_at FROM device_credentials WHERE id=:key"),
                        {"key": key},
                    )
                    is not None
                )
            restored_token = rotate_token(restored_sessions, "Recovery Alice")
            restored_provider = RecordingProvider()
            restored_provider.error = RuntimeError("Completed replay must not call inference")
            restored_app = create_app(
                Settings(
                    database_url=restored_url, provider="fake", consolidation_worker_enabled=False
                ),
                restored_provider,
                restored_sessions,
            )
            with TestClient(restored_app) as restored_client:
                headers = {"Authorization": "Bearer " + restored_token}
                assert restored_client.get("/v1/me", headers=h["a"]).status_code == 401
                replay = restored_client.post(
                    f"/v1/conversations/{a['id']}/messages", headers=headers, json=body
                )
                assert replay.status_code == 200 and replay.json() == original_json
                assert not restored_provider.calls
        finally:
            restored_engine.dispose()
        settings.deletion_worker_enabled = True
        preview = client.post("/v1/security/deletion-previews", headers=h["a"]).json()
        deletion_body = {
            "job_id": str(uuid4()),
            "preview_id": preview["id"],
            "confirmation": "erase_saved_content",
        }
        assert (
            client.post("/v1/security/deletions", headers=h["a"], json=deletion_body).status_code
            == 202
        )
        assert app.state.deletion.process_one()
        with sessions() as db:
            latest = deletion_ledger(db.connection())
        latest_path = write_artifact(
            tmp_path / "latest-ledger.adaenc", json.dumps(latest).encode(), phrase
        )
        target2 = "ada_restore_" + uuid4().hex[:12]
        owned.append(target2)
        restore(url, binary, target2, artifact, latest_path, phrase)
        recovered_engine, recovered_sessions = connect(
            make_url(url).set(database=target2).render_as_string(hide_password=False)
        )
        try:
            with recovered_sessions() as db:
                assert (
                    db.scalar(
                        text("SELECT COUNT(*) FROM requests WHERE owner_id=:owner"), {"owner": a_id}
                    )
                    == 0
                )
                assert (
                    db.scalar(
                        text("SELECT COUNT(*) FROM deleted_requests WHERE owner_id=:owner"),
                        {"owner": a_id},
                    )
                    == 1
                )
                assert (
                    db.scalar(text("SELECT response FROM requests WHERE id=:key"), {"key": bid})
                    is not None
                )
                assert (
                    db.scalar(
                        text("SELECT status FROM deletion_jobs WHERE owner_id=:owner"),
                        {"owner": a_id},
                    )
                    == "completed"
                )
            restored_peer = rotate_token(recovered_sessions, "Recovery Bob")
            with TestClient(
                create_app(
                    Settings(
                        database_url=make_url(url)
                        .set(database=target2)
                        .render_as_string(hide_password=False),
                        provider="fake",
                        consolidation_worker_enabled=False,
                    ),
                    RecordingProvider(),
                    recovered_sessions,
                )
            ) as check:
                assert (
                    check.get(
                        f"/v1/requests/{bid}", headers={"Authorization": "Bearer " + restored_peer}
                    ).json()
                    == peer
                )
        finally:
            recovered_engine.dispose()
        # Authentication/tamper failures happen before database creation; no overwrite allowed.
        with pytest.raises(RecoveryError):
            restore(url, binary, target, artifact, latest_path, phrase)
        with pytest.raises(RecoveryError):
            restore(url, binary, "production", artifact, latest_path, phrase)
        with pytest.raises(RecoveryError):
            restore(
                url, binary, "ada_restore_wrong", artifact, latest_path, "wrong synthetic phrase"
            )
        (tmp_path / "recovery-metrics.json").write_text(
            json.dumps(
                {
                    "backup_seconds": receipt["seconds"],
                    "restore_seconds": recovered["seconds"],
                    "snapshot_at": receipt["snapshot_at"],
                    "measured_at": int(time.time() * 1000),
                    "tables": receipt["tables"],
                    "data_loss_boundary": "committed exported snapshot; latest supplied deletion ledger",
                }
            )
        )
    engine.dispose()


def test_real_backup_size_boundary_never_overwrites_prior_pair(tmp_path):
    from ada.operations import MAX_BYTES

    phrase = "Synthetic size boundary fixture"
    original = write_artifact(tmp_path / "previous.adaenc", b"prior snapshot", phrase)
    assert MAX_BYTES == 256 * 1024 * 1024
    target = write_artifact(tmp_path / "boundary.adaenc", bytes(MAX_BYTES), phrase)
    assert len(read_artifact(target, phrase)) == MAX_BYTES
    with pytest.raises(RecoveryError):
        write_artifact(tmp_path / "too-large.adaenc", bytes(MAX_BYTES + 1), phrase)
    assert not (tmp_path / "too-large.adaenc").exists()
    assert read_artifact(original, phrase) == b"prior snapshot"


def test_0023_native_restore_checks_independent_deletions_and_rewraps_history(
    recovery_database, tmp_path, monkeypatch
):
    from test_history import TestVault

    from ada import host_security
    from ada.history import History
    from ada.history_models import HistoryRecord
    from ada.models import Scope, User

    url, binary, owned = recovery_database
    source, sessions = connect(url)
    settings = Settings(database_url=url, provider="fake", consolidation_worker_enabled=False)
    initial = TestVault()
    monkeypatch.setattr(host_security, "protect", initial.protect)
    monkeypatch.setattr(host_security, "unprotect", initial.unprotect)
    try:
        owner, _ = create_user(sessions, "Synthetic recovery fixture")
        scope, first, second = (str(uuid4()) for _ in range(3))
        with sessions.begin() as db:
            db.add(Scope(id=scope, owner_id=owner, kind="personal", name="Synthetic history"))
            db.flush()
            for key in (first, second):
                History().add(
                    db, db.get(User, owner), scope, key, "test_note", {"value": "invented"}
                )
        phrase = "independent fixture recovery phrase"
        artifact = backup(url, binary, tmp_path, phrase, settings)["artifact"]
        with sessions.begin() as db:
            old = deletion_ledger(db.connection())
            History().erase(db, db.get(User, owner), [db.get(HistoryRecord, (owner, first))])
        with sessions() as db:
            current = deletion_ledger(db.connection())
        path = write_artifact(tmp_path / "old.adaenc", json.dumps(old).encode(), phrase)
        target = "ada_restore_" + uuid4().hex[:12]
        owned.append(target)
        with pytest.raises(RecoveryError, match="ledger"):
            restore(url, binary, target, artifact, path, phrase)
        path = write_artifact(tmp_path / "current.adaenc", json.dumps(current).encode(), phrase)
        destination = TestVault()
        monkeypatch.setattr(host_security, "protect", destination.protect)
        monkeypatch.setattr(host_security, "unprotect", destination.unprotect)
        assert restore(url, binary, target, artifact, path, phrase)["quarantined"]
        engine, restored = connect(
            make_url(url).set(database=target).render_as_string(hide_password=False)
        )
        try:
            with restored() as db:
                assert db.get(HistoryRecord, (owner, first)) is None
                kept = db.get(HistoryRecord, (owner, second))
                assert kept.quarantined
                assert History().read(db, db.get(User, owner), scope, kept) == {"value": "invented"}
        finally:
            engine.dispose()
    finally:
        source.dispose()


def test_history_upgrade_retains_v8_archive_reader():
    import hashlib
    import io
    import zipfile

    from ada.recovery_policy import SUPPORTED_TABLES, validate_inventory

    old = SUPPORTED_TABLES["0022"]
    assert len(old) == 77 and SUPPORTED_TABLES["0023"] - old == {
        "history_keys",
        "history_records",
        "history_erasures",
    }
    dump = b"public fixture"
    manifest = {
        "head": "0022",
        "format": "ada-postgres-backup-v8",
        "tables": dict.fromkeys(old, {}),
        "snapshot_at": 1,
        "dump_sha256": hashlib.sha256(dump).hexdigest(),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("database.dump", dump)
    loaded, payload = unpack(buffer.getvalue())
    validate_inventory(loaded["head"], loaded["tables"])
    assert payload == dump and loaded == manifest


def test_native_managed_restore_journal_recovery_and_empty_target(recovery_database, tmp_path):
    from test_journal import change, grant, save_entry
    from test_work import setup

    from ada.host_backup import verify_pair
    from ada.host_security import private_directory

    if os.name != "nt":
        pytest.skip("Native Windows DPAPI required")
    url, binary, owned = recovery_database
    engine, sessions = connect(url)
    folder = private_directory(tmp_path / "private")
    settings = Settings(
        database_url=url,
        provider="fake",
        journal_root=str(folder),
        consolidation_worker_enabled=False,
    )
    from ada.providers import FakeProvider

    phrase = "synthetic managed restore passphrase"
    owner, token = create_user(sessions, "Recovery files fixture")
    app = create_app(settings, FakeProvider(), sessions)
    with TestClient(app) as client:
        h = {"client": client, "a": {"Authorization": "Bearer " + token}, "a_id": owner}
        _, scope = setup(h)
        path = f"/v1/scopes/{scope}/journal"
        assert client.put(path + "/access", headers=h["a"], json=grant()).status_code == 200
        f, _ = save_entry(h, path, change())
        from test_spoken import ask, body, lease, ready, reserve, wait_state

        h.update(app=app, settings=settings)
        cid, area, p = ready(h)
        turn = body(area)
        p.release.set()
        assert reserve(h, area, lease(turn)).status_code == 200
        assert ask(h, cid, turn).status_code == 202
        wait_state(h, turn["request_id"], "completed")
    try:
        archive = backup(url, binary, tmp_path / "archives", phrase, settings)["artifact"]
        with sessions() as db:
            latest = deletion_ledger(db.connection())
        ledger = write_artifact(tmp_path / "latest.adaenc", json.dumps(latest).encode(), phrase)
        assert verify_pair(archive, ledger, phrase)["coverage"]["journal"] == 1
        name = "ada_restore_" + uuid4().hex[:12]
        owned.append(name)
        with pytest.raises(RecoveryError):
            restore(url, binary, name, archive, ledger, phrase)
        target = private_directory(tmp_path / "rehearsal")
        result = restore(url, binary, name, archive, ledger, phrase, file_target=target)
        assert result["quarantined"]
        assert next(target.rglob("*.md")).read_bytes() == f.read_bytes()
        from ada.models import Request, RetrievalTrace
        from ada.service import public_request

        recovered, reader = connect(
            make_url(url).set(database=name).render_as_string(hide_password=False)
        )
        try:
            with reader() as db:
                key = (owner, turn["request_id"])
                request = db.get(Request, key)
                assert request.spoken_input["text_hash"]
                assert (
                    public_request(request, db.get(RetrievalTrace, key))["input_trust"]
                    == "spoken_unreviewed"
                )
        finally:
            recovered.dispose()
    finally:
        engine.dispose()
