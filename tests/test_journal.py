"""Readable local files behind independent, explicitly reviewed owner authority."""

import io
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_history import TestVault
from test_work import setup

from ada.history import History
from ada.history_models import HistoryRecord
from ada.operations import unseal


def grant(enabled=True, revision=0, **kw):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_sequence=0,
            expected_revision=revision,
            enabled=enabled,
            review="confirm",
        )
        | kw
    )


def change(**kw):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_sequence=0,
            expected_revision=1,
            action="create",
            entry_id=str(uuid4()),
            day="2026-02-14",
            text="Synthetic entry α\n[External](file:///x) <script>ignore</script>",
        )
        | kw
    )


def journal(h, tmp_path, monkeypatch, enable=True):
    from ada import journal_files

    monkeypatch.setattr(journal_files, "check_root_acl", lambda root: None)
    _, scope = setup(h)
    root = tmp_path / "owner-fixture"
    root.mkdir()
    path = f"/v1/scopes/{scope}/journal"
    service = h["app"].state.journal
    service.history = History(TestVault())
    h["settings"].journal_root = str(root)
    if enable:
        result = h["client"].put(path + "/access", headers=h["a"], json=grant())
        assert result.status_code == 200
    return path, root


def post(h, path, data, who="a"):
    return h["client"].post(path, headers=h[who], json=data)


def plan(h, path, value):
    result = post(h, path + "/preview", value)
    assert result.status_code == 200
    p = result.json()
    return dict(
        change=value, issued_at=p["issued_at"], preview_hash=p["preview_hash"], review="confirm"
    ), p


def save_entry(h, path, value):
    b, p = plan(h, path, value)
    r = post(h, path + "/confirm", b)
    assert r.status_code == 200 and r.json()["state"] == "completed"
    return Path(p["destination"]), r.json()


def test_journal_grant_no_chat_and_explicit_preview(harness, tmp_path, monkeypatch):
    h = harness
    c = h["client"]
    assert c.get("/v1/capabilities", headers=h["a"]).json()["journal_protocol"] == "disabled"
    path, root = journal(h, tmp_path, monkeypatch, False)
    assert c.get(path + "/access").status_code == 401
    assert c.get(path + "/access", headers=h["b"]).status_code == 404
    assert post(h, path + "/search", {}).status_code == 409
    req = grant()
    assert (
        c.put(path + "/access", headers=h["a"], json=req | {"review": "guess"}).status_code == 422
    )
    access = c.put(path + "/access", headers=h["a"], json=req).json()
    assert access["enabled"] and access["revision"] == 1 and access["warning"]
    assert c.put(path + "/access", headers=h["a"], json=req).json() == access
    assert c.put(path + "/access", headers=h["a"], json=req | {"enabled": False}).status_code == 409
    draft = post(h, path + "/draft", {"text": "   A line  \n\n", "day": "2026-02-14"}).json()
    assert draft["text"] == "A line" and draft["diff"]
    v = change()
    assert post(h, path + "/preview", v | {"filename": "../never"}).status_code == 422
    assert post(h, path + "/preview", v | {"expected_epoch": 1}).status_code == 410
    b, p = plan(h, path, v)
    assert not list(root.rglob("*.md")) and not p["overwrite"]
    assert v["text"] in p["content"] and v["day"] in p["destination"]
    assert post(h, path + "/confirm", b, "b").status_code == 404
    assert post(h, path + "/confirm", b | {"review": "voice"}).status_code == 422
    assert post(h, path + "/confirm", b | {"change": v | {"text": "other"}}).status_code == 409
    result = post(h, path + "/confirm", b).json()
    assert post(h, path + "/confirm", b).json() == result
    assert result["state"] == "completed"
    assert c.get(path + "/receipts/" + v["operation_id"], headers=h["a"]).json() == result
    f = Path(p["destination"])
    assert f.read_text(encoding="utf8") == p["content"] and len(list(root.rglob("*.md"))) == 1
    assert post(h, path + "/search", {"query": "α"}).json()["items"][0]["reviewed"]
    assert not post(h, path + "/search", {"start": "2026-02-15"}).json()["items"]
    assert c.get(path + "/entries/" + v["entry_id"], headers=h["b"]).status_code == 404
    with h["sessions"]() as db:
        assert all(b"Synthetic entry" not in r.sealed for r in db.scalars(select(HistoryRecord)))
    assert not h["provider"].calls


def test_external_rename_conflict_duplicates_revocation_and_deletion(
    harness, tmp_path, monkeypatch
):
    h = harness
    path, root = journal(h, tmp_path, monkeypatch)
    v = change()
    f, receipt = save_entry(h, path, v)
    edit = change(
        entry_id=v["entry_id"], action="edit", expected_hash=receipt["revision"], text="Correction"
    )
    b, p = plan(h, path, edit)
    assert p["overwrite"] and p["diff"]
    f = f.rename(f.with_name("手記.md"))
    f.write_bytes(f.read_bytes() + b" outside edit")
    assert post(h, path + "/confirm", b).status_code == 409
    assert plan(h, path, edit)[1]["conflict"]
    uri = path + "/entries/" + v["entry_id"]
    current = h["client"].get(uri, headers=h["a"]).json()
    assert not current["reviewed"] and "outside edit" in current["text"]
    dup = f.with_name("duplicate.md")
    dup.write_bytes(f.read_bytes())
    assert h["client"].get(uri, headers=h["a"]).status_code == 409
    dup.unlink()
    edit["expected_hash"] = current["revision"]
    target, after = save_entry(h, path, edit)
    assert target == f and "Correction" in f.read_text(encoding="utf8")
    delete = change(
        action="delete",
        entry_id=v["entry_id"],
        expected_hash=after["revision"],
        day=None,
        text=None,
    )
    b, p = plan(h, path, delete)
    assert "Correction" in p["content"]
    assert (
        h["client"].put(path + "/access", headers=h["a"], json=grant(False, 1)).status_code == 200
    )
    assert post(h, path + "/confirm", b).status_code == 409 and f.exists()
    assert h["client"].put(path + "/access", headers=h["a"], json=grant(True, 2)).status_code == 200
    assert post(h, path + "/confirm", b).status_code == 409
    save_entry(h, path, delete | {"expected_revision": 3})
    assert not f.exists()
    assert h["client"].get(uri, headers=h["a"]).status_code in (404, 410)
    assert (
        post(
            h, path + "/preview", v | {"expected_sequence": 100, "expected_revision": 3}
        ).status_code
        == 409
    )
    assert not post(h, path + "/search", {}).json()["items"]


@pytest.mark.parametrize("protected", [False, True])
def test_transport_export_is_bound_and_verifiable(harness, tmp_path, monkeypatch, protected):
    h = harness
    path, _ = journal(h, tmp_path, monkeypatch)
    v = change()
    f, _ = save_entry(h, path, v)
    export = change(
        action="export",
        selection=[v["entry_id"]],
        entry_id=None,
        text=None,
        day=None,
        protected=protected,
    )
    b, p = plan(h, path, export)
    assert p["files"] and p["files"][0]["day"] == v["day"]
    if protected:
        assert post(h, path + "/confirm", b).status_code == 422
        b["passphrase"] = str(uuid4())
    assert post(h, path + "/confirm", b).status_code == 200
    data = Path(p["destination"]).read_bytes()
    if protected:
        assert b"Synthetic entry" not in data
        data = unseal(data, b["passphrase"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.read(archive.namelist()[0]) == f.read_bytes()
