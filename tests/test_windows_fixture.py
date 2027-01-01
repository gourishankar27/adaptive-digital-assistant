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
