"""Synthetic, isolated transport drills. Never call the installed database or personal folders."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from test_history import TestVault
from test_history_erase import erase, erase_request, linked, preview
from test_private_history import search
from test_work import body, save

from ada.history import History
from ada.history_models import HistoryRecord
from ada.models import now_ms
from ada.operations import RecoveryError, deletion_ledger
from ada.work_models import WorkItem

SECRET = "invented transport phrase 36"


def snapshot(h, root, dest):
    from ada import managed_backup as m

    srv = h["app"].state.private_history
    with h["sessions"]() as db:
        conn = db.connection()
        created = now_ms()
        info = dict(
            head="0023",
            tables={},
            snapshot_at=created,
            history_keys=srv.history.export_keys(conn, SECRET),
            deletion_ledger=deletion_ledger(conn),
        )
        dump = conn.connection.driver_connection.serialize()
        m.write_bundle(dest, SECRET, info, lambda: [dump], conn, root, srv.history)
        return info


def test_delete_restore_preserves_unrelated_goal_and_journal(harness, tmp_path, monkeypatch):
    from ada import managed_backup as m

    h = harness
    if h["backend"] != "sqlite":
        pytest.skip("SQLite byte-transport drill, native test separate")
    j, path, f, keep, first, person = linked(h, tmp_path, monkeypatch)
    root = f.parents[4]
    area = path.split("/")[3]
    goal = str(uuid4())
    assert (
        save(
            h, area, goal, body(fields={"kind": "goal", "description": "Another synthetic goal"})
        ).status_code
        == 200
    )
    artifact = tmp_path / "old.adaenc"
    old = snapshot(h, root, artifact)
    assert b"Synthetic entry" not in artifact.read_bytes()
    assert b"Second drawer" not in artifact.read_bytes()
    body_data, plan = preview(h, path, erase_request(person["record_id"]))
    assert erase(h, path, body_data).json()["state"] == "completed"
    assert keep.exists() and not f.exists() and not search(h, path, "notes")
    with h["sessions"]() as db:
        floor = deletion_ledger(db.connection())
    archive = m.Bundle(artifact, SECRET)
    assert archive.manifest["format"] == "ada-postgres-backup-v10"
    assert len(archive.manifest["members"]) == 3
    for bad in (old["deletion_ledger"], None):
        with pytest.raises(RecoveryError):
            archive.validate_floor(bad, floor)
    with pytest.raises(RecoveryError):
        archive.validate_floor(floor, None)
    archive.validate_floor(floor, floor)
    target = tmp_path / "empty"
    target.mkdir()
    engine = create_engine("sqlite://")
    store = History(TestVault())
    try:
        with engine.begin() as dest:
            dest.connection.driver_connection.deserialize(b"".join(archive.dump()))
            store.recover(dest, archive.manifest["history_keys"], SECRET, floor)
            archive.restore_files(dest, target, floor, store)
            assert dest.scalar(select(WorkItem.id).where(WorkItem.id == goal)) == goal
            assert not dest.scalar(
                select(HistoryRecord.id).where(HistoryRecord.id == person["record_id"])
            )
            assert (
                dest.scalar(
                    select(HistoryRecord.quarantined).where(
                        HistoryRecord.id == plan["operation_id"]
                    )
                )
                is None
            )
            assert dest.scalar(
                select(HistoryRecord.quarantined).where(HistoryRecord.kind == "journal_file")
            )
            assert not dest.scalar(
                select(HistoryRecord.id).where(HistoryRecord.kind == "history_note")
            )
            with pytest.raises(RecoveryError):
                archive.restore_files(dest, target, floor, store)
    finally:
        engine.dispose()
    recovered = list(target.rglob("*.md"))
    assert len(recovered) == 1 and recovered[0].read_bytes() == keep.read_bytes()
    assert not list(target.rglob("*" + first["entry_id"] + "*"))
    newer = tmp_path / "new.adaenc"
    snapshot(h, root, newer)
    receipt = m.retirement(archive, m.Bundle(newer, SECRET), floor)
    assert receipt["pending"] and artifact.exists()
    with pytest.raises(RecoveryError):
        m.retirement(archive, m.Bundle(newer, SECRET), floor, "0" * 64)
    assert artifact.exists()
    assert not m.retirement(
        archive,
        m.Bundle(newer, SECRET),
        floor | {"created_at": now_ms() + 1},
        receipt["preview_hash"],
    )["pending"]
    assert not artifact.exists() and newer.exists()


def test_malformed_chunks_bad_keys_unknown_files_and_safe_paths(harness, tmp_path, monkeypatch):
    from ada import managed_backup as m

    h = harness
    if h["backend"] != "sqlite":
        pytest.skip("SQLite transport mutation fixture")
    j, path, f, keep, first, person = linked(h, tmp_path, monkeypatch)
    root = f.parents[4]
    dest = tmp_path / "test.adaenc"
    snapshot(h, root, dest)
    with pytest.raises(RecoveryError):
        m.Bundle(dest, "another synthetic passphrase")
    data = dest.read_bytes()
    for i in (1, 200, len(data) // 2, len(data) - 20):
        bad = tmp_path / f"bad-{i}.adaenc"
        bad.write_bytes(data[:i] + bytes([data[i] ^ 1]) + data[i + 1 :])
        with pytest.raises(RecoveryError):
            m.Bundle(bad, SECRET)
    with pytest.raises(RecoveryError):
        snapshot(h, root, dest)
    assert dest.read_bytes() == data
    for name in (
        "../outside",
        "/abs",
        "C:/escape",
        "folder\\note.md",
        "a:b",
        "database.dump/..",
        "AUX.md",
    ):
        with pytest.raises(RecoveryError):
            m.validate_member(name)
    f.write_bytes(f.read_bytes() + b" altered")
    missing = tmp_path / "missing.adaenc"
    with pytest.raises(RecoveryError):
        snapshot(h, root, missing)
    assert not missing.exists()
    f.unlink()
    with pytest.raises(RecoveryError):
        snapshot(h, root, missing)
    assert not missing.exists()


def test_chunk_order_duplicate_id_size_and_truncation(tmp_path):
    from ada import managed_backup as m

    path = tmp_path / "chunk.adaenc"
    with m.Writer(path, SECRET) as writer:
        writer.member("database.dump", [b"a" * m.BLOCK, b"b" * 11])
        with pytest.raises(RecoveryError):
            writer.member("database.dump", [b"wrong"])
        writer.close(
            dict(
                head="0023",
                tables={},
                snapshot_at=now_ms(),
                history_keys="wrapped",
                deletion_ledger={},
            )
        )
    bundle = m.Bundle(path, SECRET)
    assert list(map(len, bundle.dump())) == [m.BLOCK, 11]
    payload = path.read_bytes()
    path.write_bytes(payload[:-1])
    with pytest.raises(RecoveryError):
        m.Bundle(path, SECRET)


def test_pg_chunks_avoid_legacy_memory_cap_and_forward_failure(monkeypatch):
    import os
    import sys

    from ada import operations

    monkeypatch.setattr(operations, "MAX_BYTES", 64)
    args = ["-c", "import sys;sys.stdout.buffer.write(bytes(2048))"]
    assert len(b"".join(operations.pg_stream(sys.executable, args, os.environ.copy()))) == 2048
    with pytest.raises(RecoveryError):
        list(operations.pg_stream(sys.executable, ["-c", "raise SystemExit(3)"], os.environ.copy()))
    check = ["-c", "import sys;assert len(sys.stdin.buffer.read())==2048"]
    assert (
        operations.pg_tool(sys.executable, check, os.environ.copy(), iter([bytes(1024)] * 2)) == b""
    )

    def faulty():
        yield b"x"
        raise RecoveryError("fixture")

    with pytest.raises(RecoveryError):
        operations.pg_tool(sys.executable, check, os.environ.copy(), faulty())
