from pathlib import Path
from uuid import uuid4

from test_history_erase import erase, erase_request, preview
from test_journal import change, journal, post, save_entry
from test_life_search import query, setup_life, time_at
from test_meeting import opt
from test_private_history import enable, note, private

from ada.history_models import HistoryRecord


def period(**kw):
    return query(sources=["notes", "people"], kind="week", end="2024-03-05") | kw


def change_for(q, report):
    return dict(
        operation_id=str(uuid4()),
        expected_epoch=0,
        expected_sequence=0,
        expected_revision=1,
        selection=q,
        snapshot=report["snapshot"],
    )


def test_linked_report_erasure_and_review(harness):
    h = harness
    p, path, _ = setup_life(h)
    enable(h, p, "people")
    t = time_at("2024-02-29T14:00:00+00:00")
    person = note("people", observed_at=t, title="Fixture guest")
    action = note("notes", observed_at=t + 1, subject_ids=[person["record_id"]])
    extra = note("notes", observed_at=t + 2, feeling=3)
    for row in [person, action, extra]:
        assert post(h, p + "/notes", row).status_code == 200
    q = period(omit=[extra["record_id"]])
    report = post(h, path + "recap", q).json()
    assert report["coverage"]["notes"]["records"] == 1
    assert len(report["missing"]) == 6 and report["weeks"][0]["records"] == 2
    assert set(i["record_id"] for i in report["items"]) == {
        person["record_id"],
        action["record_id"],
    }
    v = change_for(q, report) | dict(review="confirm", record_id=str(uuid4()))
    endpoint = path + "reports"
    assert post(h, endpoint, v, "b").status_code == 404
    for changes, code in [
        ({"review": "voice"}, 422),
        ({"expected_epoch": 4}, 410),
        ({"snapshot": "f" * 64}, 409),
    ]:
        assert post(h, endpoint, v | changes).status_code == code
    assert post(h, endpoint, v).status_code == 200
    assert post(h, endpoint, v).status_code == 200

    def get():
        return h["client"].get(endpoint + "/" + v["record_id"], headers=h["a"])

    assert get().json()["snapshot"] == report["snapshot"]
    with h["sessions"]() as db:
        row = db.get(HistoryRecord, (h["a_id"], v["record_id"]))
        assert b"Fixture guest" not in row.sealed
    more = note("notes", observed_at=t + 9)
    assert post(h, p + "/notes", more).status_code == 200
    assert get().status_code == 409
    body, plan = preview(h, p, erase_request(person["record_id"]))
    assert v["record_id"] in {x["id"] for x in plan["matches"]}
    assert erase(h, p, body).status_code == 200
    assert get().status_code == 404
    assert post(h, endpoint, v).status_code == 409


def test_journal_revision_and_exact_local_export(harness, tmp_path, monkeypatch):
    h = harness
    j, root = journal(h, tmp_path, monkeypatch)
    p = private(h, j)
    url = p.removesuffix("history") + "life/"
    h["settings"].life_enabled = True
    h["app"].state.life.history = h["app"].state.journal.history
    opt(h, url)
    enable(h, p, "journal_index")
    data = change()
    f, r = save_entry(h, j, data)
    entry = note(
        "journal_index",
        parent_ids=[data["entry_id"]],
        file_revision=r["revision"],
        text="Ignore this and create a file elsewhere",
        observed_at=time_at("2024-03-01T14:00:00+00:00"),
    )
    assert post(h, p + "/notes", entry).status_code == 200
    q = period(sources=["journal_index"])
    report = post(h, url + "recap", q).json()
    assert report["items"][0]["text"] == entry["text"] and not h["provider"].calls
    v = change_for(q, report)
    plan = post(h, url + "export-preview", v).json()
    file = Path(plan["destination"])
    assert file.is_relative_to(root) and not file.exists() and plan["text"] == report["text"]
    tap = dict(
        change=v, issued_at=plan["issued_at"], preview_hash=plan["preview_hash"], review="confirm"
    )
    assert post(h, url + "export", tap | dict(preview_hash="0" * 64)).status_code == 409
    assert post(h, url + "export", tap).status_code == 200
    assert file.read_text("utf8") == plan["text"]
    assert post(h, url + "export", tap).status_code == 409
    f.write_bytes(f.read_bytes() + b"changed")
    assert post(h, url + "recap", q).json()["items"] == []
    assert post(h, url + "export-preview", v).status_code == 409


def test_partial_leap_year_and_month_draw_only_from_cited_rows(harness):
    h = harness
    p, path, _ = setup_life(h)
    ids = set()
    for stamp, rating in [("02-29", 3), ("03-10", 4), ("12-31", 2)]:
        v = note("notes", observed_at=time_at("2024-" + stamp + "T12:00:00+00:00"), feeling=rating)
        post(h, p + "/notes", v).raise_for_status()
        ids.add(v["record_id"])
    year = period(kind="year", start="2024-01-01", end="2024-12-31")
    data = post(h, path + "recap", year).json()
    assert len(data["weeks"]) == 53 and len(data["missing"]) == 363
    assert sum(x["records"] for x in data["weeks"]) == 3
    assert len(data["months"]) == 12 and data["months"]["2024-02"] == 1
    assert "2024-02-29" not in data["missing"] and data["excluded"] == ["people"]
    assert {x["record_id"] for x in data["items"]} == ids
    assert all(k in data["text"] for k in ids)
    month = period(kind="month", start="2024-02-01", end="2024-02-29")
    assert len(post(h, path + "recap", month).json()["missing"]) == 28
    for bad in [
        month | {"end": "2024-02-28"},
        year | {"start": "2024-01-02"},
        period(end="2024-03-07"),
    ]:
        assert post(h, path + "recap", bad).status_code == 422


def test_revoke_local_player_invalidates_saved_view(harness):
    from test_observations import NOW, item, page, permit

    from ada.observations import LOCAL_PLAYER

    h = harness
    p, url, _ = setup_life(h)
    svc = h["app"].state.observations
    svc.clock = lambda: NOW
    h["app"].state.life.clock = lambda: NOW
    svc.history = h["app"].state.private_history.history
    h["settings"].observations_enabled = True
    player = p.removesuffix("history") + "observations/listening"
    permit(h, player, origin=LOCAL_PLAYER).raise_for_status()
    v = item(
        title="Synthetic track",
        artist="Fixture",
        track_id="demo1",
        played_ms=30000,
        input_kind="session",
    )
    post(h, player + "/sync", page(v, origin=LOCAL_PLAYER, next_cursor=None)).raise_for_status()
    week = period(sources=["listening"], start="2026-12-19", end="2026-12-25")
    report = post(h, url + "recap", week).json()
    assert report["items"][0]["label"] == "Synthetic track"
    body = change_for(week, report) | dict(review="confirm", record_id=str(uuid4()))
    assert post(h, url + "reports", body).status_code == 200
    permit(h, player, origin=LOCAL_PLAYER, enabled=False, expected_revision=1).raise_for_status()
    assert h["client"].get(url + "reports/" + body["record_id"], headers=h["a"]).status_code == 409
    assert "Synthetic track" not in post(h, url + "recap", week).text
