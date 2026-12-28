import os
from pathlib import Path

from test_journal import change, journal, plan, post, save_entry


def test_linked_redirected_and_corrupt_entries_are_never_followed(harness, tmp_path, monkeypatch):
    from ada import journal_files

    h = harness
    path, root = journal(h, tmp_path, monkeypatch)
    for word in ["OneDrive - Example", "Dropbox", "Documents", "Desktop"]:
        bad = tmp_path / word / "folder"
        bad.mkdir(parents=True)
        h["settings"].journal_root = str(bad)
        assert post(h, path + "/preview", change()).json()["detail"] == "journal_unsafe_folder"
    h["settings"].journal_root = str(root)
    v = change()
    b, p = plan(h, path, v)
    monkeypatch.setenv("OneDrive", str(root.parent))
    assert post(h, path + "/confirm", b).status_code == 409
    monkeypatch.delenv("OneDrive")
    f, _ = save_entry(h, path, v)
    (f.parent / "broken.md").write_bytes(b"\xff")
    assert post(h, path + "/search", {}).json()["invalid"] == 1
    other = tmp_path / "synthetic"
    other.write_bytes(f.read_bytes())
    f.unlink()
    os.link(other, f)
    assert not post(h, path + "/search", {}).json()["items"]
    assert h["client"].get(path + "/entries/" + v["entry_id"], headers=h["a"]).status_code in (
        404,
        409,
    )
    assert other.exists()
    assert journal_files.safe_root(root) == root.resolve()


def test_partial_commit_and_disk_error_preserve_authoritative_file(harness, tmp_path, monkeypatch):
    from ada import journal_files

    h = harness
    path, _ = journal(h, tmp_path, monkeypatch)
    v = change()
    f, old = save_entry(h, path, v)
    action = change(
        action="edit", entry_id=v["entry_id"], expected_hash=old["revision"], text="Updated"
    )
    b, _ = plan(h, path, action)
    content = f.read_bytes()
    with monkeypatch.context() as patch:

        def broken(*args, **kwargs):
            raise OSError("synthetic-disk-full")

        patch.setattr(journal_files.os, "fsync", broken)
        result = post(h, path + "/confirm", b)
        assert result.status_code == 503 and "synthetic-disk" not in result.text
    assert f.read_bytes() == content
    assert (
        post(h, path + "/confirm", b | {"change": action | {"text": "Different"}}).status_code
        == 409
    )
    with monkeypatch.context() as patch:
        original = journal_files.install

        def lost(*args, **kwargs):
            original(*args, **kwargs)
            raise OSError("lost after install")

        patch.setattr(journal_files, "install", lost)
        assert post(h, path + "/confirm", b).status_code == 503
    assert "Updated" in f.read_text(encoding="utf8")
    receipt = h["client"].get(path + "/receipts/" + action["operation_id"], headers=h["a"])
    assert receipt.json()["state"] == "completed"
    assert post(h, path + "/confirm", b).json() == receipt.json()
    assert len(list(f.parent.glob("*.md"))) == 1


def test_expired_review_or_root_change_requires_new_tap(harness, tmp_path, monkeypatch):
    h = harness
    path, root = journal(h, tmp_path, monkeypatch)
    b, p = plan(h, path, change())
    srv = h["app"].state.journal
    other = tmp_path / "other"
    other.mkdir()
    h["settings"].journal_root = str(other)
    assert post(h, path + "/confirm", b).status_code == 409
    h["settings"].journal_root = str(root)
    srv.clock = lambda: p["issued_at"] + 120001
    assert post(h, path + "/confirm", b).status_code == 409
    assert not Path(p["destination"]).exists()


def test_recover_interrupted_replacement_with_exact_tap(harness, tmp_path, monkeypatch):
    from ada import journal_files
    from ada.journal import Journal

    h = harness
    path, _ = journal(h, tmp_path, monkeypatch)
    v = change()
    f, old = save_entry(h, path, v)
    original = f.read_bytes()
    action = change(
        action="edit", entry_id=v["entry_id"], expected_hash=old["revision"], text="After"
    )
    b, p = plan(h, path, action)
    with monkeypatch.context() as patch:

        def broken(*args):
            raise OSError("interrupt")

        patch.setattr(journal_files, "install", broken)
        assert post(h, path + "/confirm", b).status_code == 503
    op = action["operation_id"]
    before = f.with_name("." + op + ".previous")
    part = f.with_name("." + op + ".part")
    f.rename(before)
    part.write_bytes(p["content"].encode())
    service = h["app"].state.journal
    service.signing_key = Journal(service.scheduler, h["settings"]).signing_key

    def pending():
        return h["client"].get(path + "/pending", headers=h["a"]).json()

    review = pending()[0]
    assert review["operation_id"] == op and "restore" in review["description"].lower()
    confirm = {k: review[k] for k in ["operation_id", "issued_at", "preview_hash"]} | {
        "review": "confirm"
    }
    assert post(h, path + "/recover", confirm, "b").status_code == 404
    f.write_bytes(b"external")
    assert post(h, path + "/recover", confirm).status_code == 409
    assert f.read_bytes() == b"external"
    f.unlink()
    assert post(h, path + "/recover", confirm).json()["state"] == "cancelled"
    assert f.read_bytes() == original and not before.exists() and not part.exists()
    assert not pending()
    assert post(h, path + "/confirm", b).status_code == 409


def test_private_directory_and_real_loopback_reopen_after_external_edit(harness, tmp_path):
    import httpx
    import pytest
    from test_coach_http import loopback
    from test_journal import grant
    from test_work import setup

    from ada.host_security import private_directory

    if os.name != "nt":
        pytest.skip("Windows protected directory and DPAPI integration")
    root = private_directory(tmp_path / "local-only")
    h = harness
    h["settings"].journal_root = str(root)
    _, area = setup(h)
    base = f"/v1/scopes/{area}/journal"
    with loopback(h["app"]) as url, httpx.Client(base_url=url, trust_env=False, timeout=25) as c:
        assert c.put(base + "/access", headers=h["a"], json=grant()).status_code == 200
        v = change()
        f, _ = save_entry(h | {"client": c}, base, v)
        assert f.is_relative_to(root)
        with f.open("ab") as out:
            out.write(b" external")
        result = c.get(base + "/entries/" + v["entry_id"], headers=h["a"])
        assert result.status_code == 200 and not result.json()["reviewed"]
        assert result.json()["text"].endswith("external")
