from uuid import uuid4

from sqlalchemy import select
from test_history import TestVault
from test_journal import change, grant, journal, post, save_entry
from test_work import setup

from ada.history import History
from ada.history_models import HistoryRecord
from ada.models import now_ms


def enable(h, path, source, **kw):
    result = h["client"].put(path + "/sources/" + source, headers=h["a"], json=grant(**kw))
    assert result.status_code == 200
    return result.json()


def private(h, journal_path=None):
    if not journal_path:
        _, area = setup(h)
        path = f"/v1/scopes/{area}/history"
        store = History(TestVault())
    else:
        path = journal_path.removesuffix("journal") + "history"
        store = h["app"].state.journal.history
    h["settings"].private_history_enabled = True
    h["app"].state.private_history.history = store
    return path


def note(source="objects", **changes):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_sequence=0,
            expected_revision=1,
            source=source,
            record_id=str(uuid4()),
            title="Synthetic brass compass",
            text="Second drawer",
            observed_at=now_ms(),
            review="confirm",
        )
        | changes
    )


def search(h, path, source="objects", **changes):
    result = post(h, path + "/search", dict(source=source, **changes))
    assert result.status_code == 200
    return result.json()["items"]


def test_history_explicit_owner_only_typed_records_and_expiry(harness):
    h = harness
    path = private(h)
    v = note()
    assert post(h, path + "/notes", v).status_code == 409
    access = enable(h, path, "objects", retention_days=2)
    assert access["retention_days"] == 2
    assert post(h, path + "/notes", v, "b").status_code == 404
    for extra, status in [
        ({"review": "inferred"}, 422),
        ({"source": "gmail"}, 422),
        ({"observed_at": now_ms() + 100000}, 422),
        ({"expected_epoch": 4}, 410),
        ({"expected_sequence": 2}, 409),
        ({"expected_revision": 7}, 409),
        ({"subject_ids": [str(uuid4())]}, 404),
        ({"authority": "owner"}, 422),
    ]:
        assert post(h, path + "/notes", v | extra).status_code == status
    url = path + "/notes"
    result = post(h, url, v)
    assert result.status_code == 200
    assert post(h, url, v).json() == result.json()
    assert post(h, url, v | {"text": "other"}).status_code == 409
    assert post(h, url, note(record_id=v["record_id"])).status_code == 409
    found = search(h, path, query="brass")[0]
    assert found["text"] == v["text"] and found["uncertainty"] and found["reviewed"]
    assert not search(h, path, start=v["observed_at"] + 1)
    with h["sessions"]() as db:
        assert all(b"Second drawer" not in r.sealed for r in db.scalars(select(HistoryRecord)))
    h["app"].state.private_history.clock = lambda: found["expires_at"]
    assert not search(h, path)


def test_scoped_parent_links_and_grant_withdrawal(harness):
    h = harness
    path = private(h)
    people = enable(h, path, "people")
    enable(h, path, "notes")
    person = note("people", aliases=["Example"])
    assert post(h, path + "/notes", person).status_code == 200
    child = note("notes", subject_ids=[person["record_id"]])
    assert post(h, path + "/notes", child).status_code == 200
    assert len(search(h, path, "notes")) == 1
    from test_memory import scope

    other = f"/v1/scopes/{scope(h)}/history"
    enable(h, other, "notes")
    assert (
        post(h, other + "/notes", note("notes", subject_ids=[person["record_id"]])).status_code
        == 404
    )
    enable(h, path, "people", revision=people["revision"], enabled=False)
    assert not search(h, path, "notes")
    assert post(h, path + "/search", {"source": "people"}).status_code == 409
    assert post(h, path + "/notes", child).status_code in (404, 409)


def test_index_never_revives_missing_or_unreviewed_files(harness, tmp_path, monkeypatch):
    h = harness
    j, _ = journal(h, tmp_path, monkeypatch)
    path = private(h, j)
    entry = change()
    f, r = save_entry(h, j, entry)
    enable(h, path, "journal_index")
    data = note("journal_index", parent_ids=[entry["entry_id"]], file_revision=r["revision"])
    assert post(h, path + "/notes", data | {"file_revision": "0" * 64}).status_code == 409
    assert post(h, path + "/notes", data).status_code == 200
    assert len(search(h, path, "journal_index")) == 1
    with f.open("ab") as out:
        out.write(b"unreviewed")
    assert not search(h, path, "journal_index")
    f.unlink()
    assert not search(h, path, "journal_index")
    assert not h["provider"].calls


def test_real_http_review_and_withdraw_on_second_client(harness):
    import httpx
    from test_coach_http import loopback
    from test_password_sessions import login
    from test_password_sessions import setup as password_setup

    h = harness
    password_setup(h)
    path = private(h)
    with loopback(h["app"]) as url, httpx.Client(base_url=url, trust_env=False) as client:
        first = h | {"client": client}
        second = first | {"a": {"Authorization": "Bearer " + login(h).json()["access_token"]}}
        enable(first, path, "objects")
        record = note()
        assert post(first, path + "/notes", record).status_code == 200
        assert search(second, path)[0]["record_id"] == record["record_id"]
        enable(second, path, "objects", enabled=False, revision=1)
        assert post(first, path + "/search", {"source": "objects"}).status_code == 409
        assert post(first, path + "/notes", record).status_code == 409
        h["settings"].private_history_enabled = False
        assert client.get(path + "/sources/objects", headers=h["a"]).status_code == 409
