import importlib.util
from pathlib import Path

import pytest

from ada.operations import RecoveryError

SCRIPT = Path(__file__).parents[1] / "scripts" / "container_backup.py"
spec = importlib.util.spec_from_file_location("container_backup", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_the_password_is_never_in_the_command():
    environment = {"PGUSER": "ada", "PGDATABASE": "ada_test", "PGPASSWORD": "made-up-word"}
    command, env = tool.docker_command("box", "x/pg_dump.exe", ["--format=custom"], environment)
    assert "made-up-word" not in " ".join(command)
    assert env["PGPASSWORD"] == "made-up-word"
    assert command[-3:] == ["-d", "ada_test", "--format=custom"]
    command, _ = tool.docker_command("box", "pg_restore", ["--exit-on-error"], environment, True)
    assert "-i" in command and "ada_test" not in command


def test_only_the_two_backup_tools_can_run():
    with pytest.raises(RecoveryError):
        tool.docker_command("box", "psql", ["-c", "select 1"], {"PGUSER": "ada"})


def test_the_newest_backup_needs_its_deletion_list(tmp_path):
    with pytest.raises(RecoveryError):
        tool.newest(tmp_path)
    for name in ("20260101T000000-a", "20260102T000000-b"):
        (tmp_path / f"{name}.adaenc").touch()
    (tmp_path / "20260101T000000-a.ledger.adaenc").touch()
    assert tool.newest(tmp_path).name == "20260101T000000-a.adaenc"


def test_the_second_copy_is_checked_and_never_replaces_a_backup(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    backup, current = first / "backup.adaenc", first / "ledger-current.adaenc"
    backup.write_bytes(b"one")
    current.write_bytes(b"list")
    with pytest.raises(RecoveryError):
        tool.copy_away([(backup, False)], second)
    second.mkdir()
    tool.copy_away([(backup, False), (current, True)], second)
    current.write_bytes(b"newer list")
    tool.copy_away([(current, True)], second)
    assert (second / current.name).read_bytes() == b"newer list"
    backup.write_bytes(b"two")
    with pytest.raises(RecoveryError):
        tool.copy_away([(backup, False)], second)
    assert (second / backup.name).read_bytes() == b"one"
    assert not list(second.glob("*.incomplete"))


def test_a_saved_key_opens_only_with_its_passphrase(tmp_path, monkeypatch):
    monkeypatch.setattr(tool, "key", lambda root: "made-up-backup-key-" * 3)
    target = tmp_path / "key.adaenc"
    words = iter(["short", "a long enough phrase", "a different phrase here"])
    for _ in range(2):
        with pytest.raises(RecoveryError):
            tool.save_key(tmp_path, target, lambda prompt: next(words))
    assert not target.exists()
    tool.save_key(tmp_path, target, lambda prompt: "a long enough phrase")
    assert b"made-up-backup-key" not in target.read_bytes()
    assert tool.open_key(target, "a long enough phrase") == "made-up-backup-key-" * 3
    with pytest.raises(RecoveryError):
        tool.open_key(target, "the wrong phrase entirely")
    with pytest.raises(RecoveryError):
        tool.save_key(tmp_path, target, lambda prompt: "a long enough phrase")


def test_make_refuses_a_database_on_another_computer(tmp_path, monkeypatch):
    class Elsewhere:
        database_url = "postgresql+psycopg://ada:made-up@db.example/ada"

    monkeypatch.setattr(tool, "Settings", Elsewhere)
    with pytest.raises(RecoveryError):
        tool.make(tmp_path, tmp_path, "ada_test", "box")
