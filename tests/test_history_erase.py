from uuid import uuid4

from test_journal import change, journal, post, save_entry
from test_private_history import enable, note, private, search

from ada.history_models import HistoryErasure, HistoryRecord
from ada.models import User, now_ms


def erase_request(target_id=None, **kw):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_sequence=0,
            source="people",
            target="person",
            target_id=target_id,
            include=[],
        )
        | kw
    )


def preview(h, path, action):
    result = post(h, path + "/erase-preview", action)
    assert result.status_code == 200
    data = result.json()
    return dict(
        change=action,
        review="confirm",
        issued_at=data["issued_at"],
        preview_hash=data["preview_hash"],
    ), data


def erase(h, path, req):
    return post(h, path + "/erase", req)


def test_person_dependencies_alias_is_ambiguous_and_old_receipts_cannot_replay(harness):
    h = harness
    path = private(h)
    for source in ["people", "notes", "objects"]:
        enable(h, path, source)
    p = note("people", aliases=["Synthetic visitor"])
    child = note("notes", subject_ids=[p["record_id"]])
    derived = note("notes", parent_ids=[child["record_id"]])
    extra = note("objects", title="A synthetic visitor book")
    for rec in [p, child, derived, extra]:
        assert post(h, path + "/notes", rec).status_code == 200
    req = erase_request(p["record_id"])
    assert post(h, path + "/erase-preview", req, "b").status_code == 404
    assert post(h, path + "/erase-preview", req | {"expected_epoch": 1}).status_code == 410
    body, plan = preview(h, path, req)
    assert plan["affected"] == 6 and extra["record_id"] in [r["id"] for r in plan["ambiguous"]]
    assert erase(h, path, body | {"review": "voice"}).status_code == 422
    assert erase(h, path, body | {"preview_hash": "0" * 64}).status_code == 409
    new = note("notes", subject_ids=[p["record_id"]])
    assert post(h, path + "/notes", new).status_code == 200
    assert erase(h, path, body).status_code == 409
    body, plan = preview(h, path, req)
    assert plan["affected"] == 8
    result = erase(h, path, body)
    assert result.status_code == 200 and result.json()["state"] == "completed"
    assert not search(h, path, "notes") and not search(h, path, "people")
    assert search(h, path)[0]["record_id"] == extra["record_id"]
    assert erase(h, path, body).status_code in (409, 410)
    assert post(h, path + "/notes", child).status_code == 409
    assert (
        post(h, path + "/notes", p | {"expected_sequence": result.json()["sequence"]}).status_code
        == 410
    )
    with h["sessions"]() as db:
        assert db.get(User, h["a_id"]).data_epoch == 0
        assert db.get(HistoryErasure, (h["a_id"], p["record_id"]))
        assert not db.get(HistoryRecord, (h["a_id"], p["operation_id"]))


def test_expiry_and_mixed_people_require_deliberate_selection(harness):
    h = harness
    path = private(h)
    enable(h, path, "people")
    enable(h, path, "notes", retention_days=2)
    people = [note("people", title=t) for t in ["Aster", "Aspen"]]
    mixed = note("notes", subject_ids=[r["record_id"] for r in people])
    for rec in [*people, mixed]:
        assert post(h, path + "/notes", rec).status_code == 200
    cmd = erase_request(people[0]["record_id"])
    body, p = preview(h, path, cmd)
    assert mixed["record_id"] in p["review_required"]
    assert erase(h, path, body).status_code == 409
    assert (
        post(h, path + "/erase-preview", cmd | {"include": [people[1]["record_id"]]}).status_code
        == 409
    )
    srv = h["app"].state.private_history
    instant = now_ms() + 3 * 86400000
    srv.clock = lambda: instant
    action = erase_request(source="notes", target="expired")
    body, p = preview(h, path, action)
    assert p["affected"] == 2
    assert erase(h, path, body).json()["state"] == "completed"
    assert len(search(h, path, "people")) == 2


def linked(h, tmp_path, monkeypatch):
    j, root = journal(h, tmp_path, monkeypatch)
    path = private(h, j)
    first, second = change(), change()
    f, result = save_entry(h, j, first)
    keep, _ = save_entry(h, j, second)
    for source in ["people", "journal_index", "notes"]:
        enable(h, path, source)
    person = note("people", title="Example owner contact")
    index = note(
        "journal_index",
        subject_ids=[person["record_id"]],
        parent_ids=[first["entry_id"]],
        file_revision=result["revision"],
    )
    summary = note("notes", parent_ids=[index["record_id"]])
    for r in [person, index, summary]:
        assert post(h, path + "/notes", r).status_code == 200
    delete = change(
        action="delete",
        entry_id=first["entry_id"],
        text=None,
        day=None,
        expected_hash=result["revision"],
    )
    assert post(h, j + "/preview", delete).status_code == 409
    return j, path, f, keep, first, person


def test_file_cleanup_crash_and_retry_only_same_bytes(harness, tmp_path, monkeypatch):
    from ada import history_erase

    h = harness
    j, path, f, keep, first, person = linked(h, tmp_path, monkeypatch)
    req = erase_request(person["record_id"])
    body, plan = preview(h, path, req)
    assert f.name in plan["files"] and keep.name not in plan["files"]

    def interrupted(*args):
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(history_erase, "remove_file", interrupted)
        result = erase(h, path, body)
    assert result.status_code == 200 and result.json()["pending_files"] == 1
    assert not search(h, path, "notes") and not search(h, path, "journal_index")
    assert f.exists() and keep.exists()
    assert h["client"].get(j + "/entries/" + first["entry_id"], headers=h["a"]).status_code in (
        404,
        410,
    )
    check = path + "/cleanup"
    assert len(h["client"].get(check, headers=h["a"]).json()) == 1
    retry = check + "/" + req["operation_id"]
    original = f.read_bytes()
    f.write_bytes(original + b"another change")
    assert post(h, retry, {}).json()["state"] == "pending"
    assert f.exists()
    f.write_bytes(original)
    assert post(h, retry, {}, "b").status_code == 404
    assert post(h, retry, {}).json()["state"] == "completed"
    assert keep.exists() and not f.exists()
    assert not h["client"].get(check, headers=h["a"]).json()


def test_second_person_on_same_journal_file_needs_explicit_review(harness, tmp_path, monkeypatch):
    h = harness
    j, path, f, keep, first, person = linked(h, tmp_path, monkeypatch)
    second = note("people", title="Separate contact")
    assert post(h, path + "/notes", second).status_code == 200
    rev = h["client"].get(j + "/entries/" + first["entry_id"], headers=h["a"]).json()["revision"]
    other = note(
        "journal_index",
        subject_ids=[second["record_id"]],
        parent_ids=[first["entry_id"]],
        file_revision=rev,
    )
    assert post(h, path + "/notes", other).status_code == 200
    req = erase_request(person["record_id"])
    body, plan = preview(h, path, req)
    assert other["record_id"] in plan["review_required"]
    assert erase(h, path, body).status_code == 409 and f.exists()
    revised, explicit = preview(h, path, req | {"include": plan["review_required"]})
    assert not explicit["review_required"]
    assert erase(h, path, revised).json()["state"] == "completed"
    assert not f.exists() and keep.exists()
    assert search(h, path, "people")[0]["record_id"] == second["record_id"]
