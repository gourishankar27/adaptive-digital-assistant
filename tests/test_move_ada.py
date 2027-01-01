"""Disposable migration rehearsals only, never a configured installation."""

import json
import os
import secrets
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from test_recovery import recovery_database as recovery_database

from ada import moving
from ada.auth import create_user
from ada.config import Settings
from ada.db import connect
from ada.host_security import HostError, Singleton, private_directory
from ada.operations import RecoveryError, backup, read_artifact, write_artifact


@pytest.mark.skipif(os.name != "nt", reason="Windows protected authority required")
def test_two_hosts_lose_authority_before_a_ticket_is_issued(tmp_path):
    source = private_directory(tmp_path / "first")
    target = private_directory(tmp_path / "second")
    unrelated = private_directory(tmp_path / "third")
    tag = "c" * 64
    stamp = "3" * 64
    owner = str(uuid4())
    ticket = moving.prepare(target, tag, owner, stamp)
    moving.allowed(source, "source")
    with pytest.raises(HostError):
        moving.allowed(target, "target")
    with pytest.raises(RecoveryError):
        moving.transition(source, ticket, "surrender", "source", False)
    with pytest.raises(RecoveryError):
        moving.transition(target, ticket, "accept", "target", True)
    held = moving.transition(source, ticket, "surrender", "source", True)
    with pytest.raises(HostError):
        moving.allowed(source, "source")
    assert moving.transition(source, ticket, "surrender", "source", True) == held
    with pytest.raises(RecoveryError):
        moving.transition(source, dict(ticket, nonce=str(uuid4())), "surrender", "source", True)
    with pytest.raises(RecoveryError):
        moving.transition(unrelated, held, "accept", "target", True)
    returned = moving.transition(target, held, "return", "target", True)
    with pytest.raises(RecoveryError):
        moving.transition(target, held, "accept", "target", True)
    moving.transition(source, returned, "resume", "source", True)
    moving.allowed(source, "source")
    with pytest.raises(HostError):
        moving.allowed(target, "target")
    with pytest.raises(RecoveryError):
        moving.transition(source, ticket, "surrender", "source", True)
    # A separate fresh handover, this time accepted rather than returned.
    src = private_directory(tmp_path / "other")
    dst = private_directory(tmp_path / "next")
    t = moving.prepare(dst, tag, owner, stamp)
    r = moving.transition(src, t, "surrender", "source", True)
    moving.transition(dst, r, "accept", "target", True)
    moving.allowed(dst, "target")
    with pytest.raises(HostError):
        moving.allowed(dst, "another database")
    with pytest.raises(HostError):
        moving.allowed(src, "source")
    with pytest.raises(RecoveryError):
        moving.transition(dst, r, "return", "target", True)
    with Singleton(dst / "api.lock"), pytest.raises(HostError):
        with moving.exclusive(dst):
            pytest.fail("A busy target admitted a second operator")
    (dst / "move-state.json").write_text("{}")
    with pytest.raises(HostError):
        moving.allowed(dst, "target")


def test_models_paths_versions_disk_and_inventory_rejected_before_writes(tmp_path):
    file = tmp_path / "small.onnx"
    file.write_bytes(b"sample model fixture")
    assets = moving.models([file])
    assert set(assets) == {"small.onnx"} and len(assets["small.onnx"]) == 64
    for bad in (".env", "password.txt", "bad.exe", "sample.cred"):
        path = tmp_path / bad
        path.write_bytes(b"x")
        with pytest.raises(RecoveryError):
            moving.models([path])
    with pytest.raises(RecoveryError):
        moving.models([file, file])
    with pytest.raises(RecoveryError):
        moving.space(tmp_path, 2**61)
    for value in ("0002", "0024", "9999"):
        with pytest.raises(RecoveryError):
            moving.review(dict(head=value))
    for url in [
        "postgresql://host/prod",
        "sqlite:///test",
        "postgresql://localhost/db?options=other",
    ]:
        with pytest.raises(RecoveryError):
            moving.local(url)


@pytest.mark.skipif(os.name != "nt", reason="Real protected files required")
def test_offline_move_validates_database_encryption_and_every_current_table(
    recovery_database, tmp_path
):
    from fastapi.testclient import TestClient
    from test_journal import change, grant, save_entry
    from test_work import setup

    from ada.api import create_app
    from ada.providers import FakeProvider
    from ada.records import POLICIES

    url, binary, owned = recovery_database
    assert make_url(url).database.startswith("ada_recovery_fixture_")
    phrase = secrets.token_urlsafe(40)
    root = private_directory(tmp_path / "source")
    package = private_directory(tmp_path / "package")
    model = tmp_path / "model.onnx"
    model.write_bytes(b"sample")
    journal = private_directory(tmp_path / "entries")
    destination = private_directory(tmp_path / "destination")
    host = private_directory(tmp_path / "newhost")
    engine, sessions = connect(url)
    owner, token = create_user(sessions, "Synthetic test move")
    settings = Settings(
        database_url=url,
        provider="fake",
        journal_root=str(journal),
        consolidation_worker_enabled=False,
    )
    app = create_app(settings, FakeProvider(), sessions)
    with TestClient(app) as client:
        h = {"client": client, "a": {"Authorization": "Bearer " + token}, "a_id": owner}
        _, scope = setup(h)
        route = f"/v1/scopes/{scope}/journal"
        client.put(route + "/access", headers=h["a"], json=grant()).raise_for_status()
        entry, _ = save_entry(h, route, change())
        removed = change(text="Remove this fictional entry before restore.", day="2026-02-15")
        gone, original = save_entry(h, route, removed)
    engine.dispose()
    receipt = backup(url, binary, root, phrase, settings)
    archive = moving.Path(receipt["artifact"])
    with pytest.raises(RecoveryError):
        moving.pack(url, archive, package, phrase, str(uuid4()), [model])
    assert not list(package.iterdir())
    seal = moving.pack(url, archive, package, phrase, owner, [model])
    assert seal["catalog"] == sorted(POLICIES)
    assert seal["journal"] == 2
    assert all(p.suffix == ".adaenc" for p in package.iterdir())
    assert token.encode() not in (package / "move.adaenc").read_bytes()
    with pytest.raises(RecoveryError):
        moving.validate(package, phrase, owner, [])
    with pytest.raises(RecoveryError):
        moving.validate(package, phrase + "x", owner, [model])
    with pytest.raises(RecoveryError):
        moving.validate(package, phrase, str(uuid4()), [model])
    with pytest.raises(RecoveryError):
        moving.pack(url, archive, package, phrase, owner, [model])
    file = package / "move.adaenc"
    old = file.read_bytes()
    for version in ["0024", "9999"]:
        invalid = json.loads(read_artifact(file, phrase))
        invalid["head"] = version
        file.unlink()
        write_artifact(file, json.dumps(invalid).encode(), phrase)
        with pytest.raises(RecoveryError):
            moving.validate(package, phrase, owner, [model])
        file.write_bytes(old)
    model.write_bytes(b"wrong model")
    with pytest.raises(RecoveryError):
        moving.validate(package, phrase, owner, [model])
    model.write_bytes(b"sample")
    name = "ada_restore_" + uuid4().hex[:12]
    owned.append(name)
    floor = private_directory(tmp_path / "independent") / "current.adaenc"
    with TestClient(app) as client:
        from test_journal import plan, post

        h["client"] = client
        delete = change(
            action="delete",
            entry_id=removed["entry_id"],
            expected_hash=original["revision"],
            day=None,
            text=None,
        )
        request, _ = plan(h, route, delete)
        post(h, route + "/confirm", request).raise_for_status()
        assert not gone.exists()
    engine.dispose()
    moving.floor(url, owner, phrase, floor)
    (destination / "occupied").write_text("busy")
    with pytest.raises(RecoveryError):
        moving.stage(url, binary, name, package, phrase, owner, [model], floor, destination, host)
    (destination / "occupied").unlink()
    result = moving.stage(
        url, binary, name, package, phrase, owner, [model], floor, destination, host
    )
    assert result["stage"] == "prepared"
    (restored,) = destination.rglob("*.md")
    assert restored.read_bytes() == entry.read_bytes()
    assert not (destination / gone.name).exists()
    with pytest.raises(HostError):
        moving.allowed(host, name)
    with pytest.raises(RecoveryError):
        moving.stage(url, binary, name, package, phrase, owner, [model], floor, destination, host)
    target = create_engine(make_url(url).set(database=name))
    with target.connect() as conn:
        assert not conn.scalar(text("select count(*) from history_records where not quarantined"))
        assert not conn.scalar(text("select count(*) from login_sessions where revoked_at is null"))
    target.dispose()
    source_host = private_directory(tmp_path / "oldhost")
    travel = private_directory(tmp_path / "receipts")
    prepared = write_artifact(travel / "new.adaenc", moving.canonical(result), phrase)
    held = travel / "held.adaenc"
    back = travel / "returned.adaenc"
    restored_url = make_url(url).set(database=name).render_as_string(hide_password=False)

    def step(action, base, database, ticket, out):
        return moving.finish(base, database, ticket, out, phrase, action, True)

    with moving.access(url, owner), pytest.raises(RecoveryError):
        step("surrender", source_host, url, prepared, held)
    assert step("surrender", source_host, url, prepared, held) == "surrendered"
    with pytest.raises(HostError):
        moving.allowed(source_host, make_url(url).database)
    with pytest.raises(RecoveryError):
        step("accept", host, restored_url, held, back)
    assert step("return", host, restored_url, held, back) == "returned"
    assert step("resume", source_host, url, back, travel / "done.adaenc") == "resumed"
    moving.allowed(source_host, make_url(url).database)
    with pytest.raises(HostError):
        moving.allowed(host, name)
    old = model.read_bytes()
    dbfile = package / "dataset.adaenc"
    with dbfile.open("ab") as f:
        f.write(b"corrupt")
    with pytest.raises(RecoveryError):
        moving.validate(package, phrase, owner, [model])
