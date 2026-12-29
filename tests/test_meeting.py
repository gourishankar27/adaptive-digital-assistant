from test_history import TestVault
from test_history_erase import erase, erase_request, preview
from test_journal import grant, post
from test_private_history import enable, note, private
from test_work import setup

from ada.history import History


def prepare(h):
    c, area = setup(h)
    p = private(h, f"/v1/scopes/{area}/journal")
    h["app"].state.private_history.history = History(TestVault())
    h["settings"].life_enabled = True
    h["app"].state.life.history = h["app"].state.private_history.history
    path = p.removesuffix("history") + "life/"
    return p, path, c


def opt(h, url):
    assert h["client"].put(url + "access", headers=h["a"], json=grant()).status_code == 200


def test_separate_people_and_owner_selection(harness):
    h = harness
    p, url, _ = prepare(h)
    q = {"query": "Lee"}
    route = url + "meeting"
    assert post(h, route, q).status_code == 409
    opt(h, url)
    assert post(h, route, q).status_code == 409
    enable(h, p, "people")
    for sub in ["team one", "team two"]:
        r = note("people", title="Lee", text=sub, aliases=["Guest"])
        assert post(h, p + "/notes", r).status_code == 200
    choices = post(h, route, q)
    assert len(choices.json()["choices"]) == 2 and "team" not in choices.text
    assert post(h, route, q, "b").status_code == 404
    selected = q | {"person_id": r["record_id"]}
    assert post(h, route, selected | {"query": "Other"}).status_code == 404
    assert not post(h, route, selected).json()["notes_enabled"]
    enable(h, p, "notes")

    def record(event, person=r["record_id"], parents=None):
        return note("notes", subject_ids=[person], meeting_event=event, parent_ids=parents or [])

    newer = record("conversation")
    prior = record("conversation") | {"observed_at": newer["observed_at"] - 5000}
    action = record("open")
    other = choices.json()["choices"]
    oid = next(x["record_id"] for x in other if x["record_id"] != r["record_id"])
    for entry in (newer, prior, action, record("open", oid)):
        assert post(h, p + "/notes", entry).status_code == 200
    assert post(h, p + "/notes", record("resolved", oid, [action["record_id"]])).status_code == 409
    assert (
        post(
            h, p + "/notes", record("conversation") | {"subject_ids": [oid, r["record_id"]]}
        ).status_code
        == 422
    )
    card = post(h, route, selected).json()
    assert card["profile"]["text"] == "team two"
    assert card["conversation"]["record_id"] == newer["record_id"]
    assert [x["record_id"] for x in card["commitments"]] == [action["record_id"]]
    assert (
        post(h, p + "/notes", record("resolved", parents=[action["record_id"]])).status_code == 200
    )
    assert not post(h, route, selected).json()["commitments"]
    enable(h, p, "notes", enabled=False, revision=1)
    assert not post(h, route, selected).json()["conversation"]
    body, plan = preview(h, p, erase_request(r["record_id"]))
    assert len(plan["matches"]) == 5
    assert erase(h, p, body).status_code == 200
    assert post(h, route, selected).status_code == 404
    assert len(post(h, route, q).json()["choices"]) == 1
    assert not h["provider"].calls


def test_desktop_profile_requires_explicit_foreground_selection(harness):
    from test_desktop_voice import create

    h = harness
    p, url, c = prepare(h)
    opt(h, url)
    enable(h, p, "people")
    person = note("people", title="Guest")
    assert post(h, p + "/notes", person).status_code == 200
    _, pc, _, calls = create(h)
    pc.select(c)
    assert pc.meeting("Guest")["profile"] is None
    assert pc.meeting("Guest", person["record_id"])["profile"]["reviewed"]
    assert not any("calendar" in p or "clips" in p for p in calls)
