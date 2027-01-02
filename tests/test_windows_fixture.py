import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest

_script = Path(__file__).parents[1] / "scripts" / "windows_test_server.py"
spec = importlib.util.spec_from_file_location("windows_fixture", _script)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def test_isolated_folder_is_bound_to_one_run(tmp_path):
    run = uuid4().hex
    root = tmp_path / "scenario"
    assert fixture.fixture_folder(root, run) == root
    assert fixture.fixture_folder(root, run) == root
    with pytest.raises(ValueError):
        fixture.fixture_folder(root, uuid4().hex)
    with pytest.raises(ValueError):
        fixture.fixture_folder(root, "not-valid")


@pytest.mark.parametrize("existing", [".env", "ada-windows-test.db", "settings.json", "journal"])
def test_fixture_refuses_existing_personal_data(tmp_path, existing):
    (tmp_path / existing).write_text("canary")
    with pytest.raises(ValueError):
        fixture.fixture_folder(tmp_path, uuid4().hex)
    assert list(tmp_path.iterdir()) == [tmp_path / existing]


def test_fixture_does_not_follow_external_sqlite_file(tmp_path):
    key = uuid4().hex
    root = fixture.fixture_folder(tmp_path / "fixture", key)
    foreign = tmp_path / "outside.db"
    foreign.write_text("keep")
    (root / "ada-windows-test.db").hardlink_to(foreign)
    with pytest.raises(ValueError):
        fixture.fixture_folder(root, key)
    assert foreign.read_text() == "keep"


def test_identity_route_is_only_in_the_isolated_runner(harness):
    assert harness["client"].get("/__test__/identity").status_code == 404


def test_fixture_heartbeat_waits_out_a_burst_of_foreground_writes(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    engine, sessions = fixture.fixture_database(tmp_path / "run", uuid4().hex)
    ready = Event()

    def heartbeat():
        with sessions.begin() as poll:
            connection = poll.connection()
            ready.set()
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            return connection.exec_driver_sql("SELECT revision FROM simulated_grant").scalar_one()

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            with sessions.begin() as saving:
                write = saving.connection()
                write.exec_driver_sql("BEGIN IMMEDIATE")
                write.exec_driver_sql("CREATE TABLE simulated_grant (revision INTEGER)")
                write.exec_driver_sql("INSERT INTO simulated_grant VALUES (5)")
                future = executor.submit(heartbeat)
                assert ready.wait(3)
                # The shared test backend normally abandons the lock at five seconds.
                with pytest.raises(TimeoutError):
                    future.result(timeout=7)
            assert future.result(timeout=5) == 5
        with engine.connect() as db:
            assert db.exec_driver_sql("PRAGMA journal_mode").scalar_one() == "wal"
            assert db.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert db.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 15000
    finally:
        engine.dispose()
