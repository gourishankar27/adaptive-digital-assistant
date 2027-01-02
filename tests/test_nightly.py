"""Disposable retention exercise. No installed task or user key."""

import json
import os
from datetime import UTC, datetime

import pytest

from ada import nightly as n
from ada.host_security import HostError, Singleton

DAY = 86400000
pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows host profile receipts")


@pytest.fixture
def fake(tmp_path, monkeypatch):
    root = tmp_path / "root"
    copy = tmp_path / "second"
    root.mkdir()
    copy.mkdir()
    now = [1700000000000]
    made = []
    verified = []
    drills = []

    def create():
        path = root / f"20271101T120000-{len(made):016x}.adaenc"
        path.write_bytes(b"test")
        n.companion(path).write_bytes(b"companion")
        made.append(path)
        return path

    def verify(path):
        assert path.read_bytes() == b"test" and n.companion(path).read_bytes() == b"companion"
        verified.append(path.parent)

    def drill(path):
        drills.append(path)

    monkeypatch.setattr(n, "acl", lambda path: None)

    def run(**options):
        cfg = dict(
            now=lambda: now[0], rotate=True, mirror=copy, create=create, verify=verify, drill=drill
        )
        return n.run(root, **(cfg | options))

    return run, root, copy, now, made, verified, drills


def test_gaps_overlap_and_no_guessing(fake):
    run, root, copy, time, made, verified, drills = fake
    unknown = root / "20260101T120000-1234567890abcdef.adaenc"
    unknown.write_bytes(b"untouched")
    times = []
    for i in range(60):
        time[0] += DAY if i % 11 else DAY * 3
        times.append(datetime.fromtimestamp(time[0] / 1000, UTC).date())
        assert run().code == "verified"
        assert run().verified_at == time[0]
    assert len(made) == 60 and len(drills) >= 8 and copy in verified
    daily, weekly = {}, {}
    for day, path in reversed(list(zip(times, made))):
        daily.setdefault(day, path)
        weekly.setdefault(day.isocalendar()[:2], path)
    keep = set(list(daily.values())[:7] + list(weekly.values())[:4])
    assert {p for p in made if p.exists()} == keep
    assert {p for p in made if (copy / p.name).exists()} == keep
    assert made[-1] in keep
    assert unknown.read_bytes() == b"untouched"
    assert not any(
        "adaenc" in k or "path" in k for k in json.loads((root / "backup-state.json").read_bytes())
    )
    assert "adaenc" not in (root / "backup-state.json").read_text()


def test_lock_and_dry_run(fake):
    run, root, copy, time, made, verified, drills = fake
    assert run(dry_run=True).code == "due"
    assert not list(root.iterdir())
    with Singleton(root / "backup.lock"), pytest.raises(HostError):
        run()
    assert not made
    assert run().code == "verified"
    time[0] += 20 * 3600000 - 1
    assert run().code == "verified" and len(made) == 1
    time[0] += 1
    assert run().code == "verified" and len(made) == 2


def fail(*a):
    raise OSError("private-error")


def test_disk_full_and_interruption(fake, monkeypatch):
    run, root, copy, time, made, verified, drills = fake
    assert run().code == "verified"
    time[0] += DAY
    assert run(create=fail).code == "snapshot_failed"
    assert run(verify=fail).code == "verification_failed"
    assert made[0].exists()
    path = root / "backup-state.json"
    before = path.read_bytes()
    (root / "backup-state.json.dead.tmp").write_text("incomplete")
    with monkeypatch.context() as m:
        m.setattr(n, "atomic_json", fail)
        with pytest.raises(OSError):
            run()
    assert before == path.read_bytes()
    assert "private-error" not in path.read_text()
    assert run().code == "verified"


def test_no_pruning_on_corruption_failed_copy_rehearsal_or_redirect(fake):
    run, root, copy, time, made, verified, drills = fake
    for _ in range(14):
        time[0] += DAY
        assert run(rotate=False).code == "verified"
    time[0] += DAY * 7
    assert run(drill=fail).code == "rehearsal_failed"
    assert all(p.exists() for p in made)
    copy.rename(root.parent / "hold")
    time[0] += DAY
    result = run()
    assert (
        result.code == "copy_failed"
        and result.verified_at == time[0]
        and result.copied_at != time[0]
    )
    copy.mkdir()
    assert run().code == "copy_failed" and not list(copy.iterdir())
    copy.rmdir()
    (root.parent / "hold").rename(copy)
    n.companion(made[0]).write_bytes(b"bad")
    assert run().code == "verification_failed"
    assert all(p.exists() for p in made)


def test_no_invention_on_malformed_index_or_key_mixup(fake):
    run, root, copy, time, made, verified, drills = fake
    assert run().code == "verified"
    marker = root / "nightly-index.json"
    marker.write_bytes(b"{}")
    time[0] += DAY
    assert run().code == "verification_failed"
    assert len(made) == 1 and made[0].exists()


def test_probe_privacy(harness, tmp_path):
    from test_features import change, put, setup

    h = harness
    s = setup(h, "backup_state,trace,status")
    h["settings"].feature_backup_root = str(tmp_path)
    put(h, change(h, s, "status"))
    put(h, change(h, s, "trace"))

    def get(who, status=200):
        r = h["client"].get(f"/v1/me/checkup?scope_id={s}&component=backup", headers=h.get(who, {}))
        assert r.status_code == status
        return r.json()

    get(None, 401)
    get("b", 404)
    assert get("a")["nightly"]["code"] == "missing"
    put(h, change(h, s, "backup_state", False))
    assert not get("a").get("nightly")
    put(h, change(h, s, "backup_state"))
    assert get("a")["nightly"]["code"] == "missing"
    (tmp_path / "backup-state.json").write_text('{"code":"bad","file":"private"}')
    assert "private" not in str(get("a"))


def test_default_task_preview_and_explicit_retention(tmp_path):
    import subprocess
    from pathlib import Path

    command = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-File",
        str(Path("scripts/install-nightly-backup.ps1").resolve()),
        "-Folder",
        str(tmp_path),
        "-Journal",
        str(tmp_path.parent),
        "-Database",
        "ada_test",
        "-Container",
        "fixture-only",
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0 and "Interactive" in result.stdout and "False" in result.stdout


def test_identical_unowned_mirror_is_not_adopted(fake):
    run, root, copy, time, made, verified, drills = fake
    assert run(mirror=None).code == "verified"
    target = copy / made[-1].name
    target.write_bytes(made[-1].read_bytes())
    assert run().code == "copy_failed"
    assert target.exists() and not n.companion(target).exists()
