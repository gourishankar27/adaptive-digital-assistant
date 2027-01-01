from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_features import change, put, space
from test_said_by import plan

SENT = "I met Catherine today."


def ready(h, origin="reviewed_voice"):
    data, annotate, detail = plan(h, SENT)
    sid = data["scope_id"]
    data["spans"][0]["origin"] = origin
    assert h["client"].put(annotate, json=data, headers=h["a"]).status_code == 200
    h["settings"].features = "said_by,word_fixes"
    put(h, change(h, sid, "word_fixes"))
    c = h["client"]
    path = f"/v1/scopes/{sid}/words"
    first = c.get(path, headers=h["a"]).json()
    body = dict(
        operation_id=str(uuid4()),
        epoch=0,
        expected_revision=2,
        collection=first["collection"],
        source_id=detail.split("/")[3],
        start=6,
        heard="Katherine",
        intended="Catherine",
        context="met",
        action="accept",
    )
    return sid, path, body


@pytest.mark.parametrize("origin", ["pasted", "typed", "dictated", "unknown", "suggested"])
def test_only_explicitly_reviewed_dictation(harness, origin):
    h = harness
    _, path, body = ready(h, origin)
    assert h["client"].put(path, headers=h["a"], json=body).status_code == 409


def test_one_winner_with_valid_spelling_only_and_undo(harness):
    h = harness
    _, path, body = ready(h)
    c = h["client"]

    def write(data, who="a"):
        return c.put(path, json=data, headers=h[who] if who else {})

    for who, status in ((None, 401), ("b", 404)):
        assert write(body, who).status_code == status
    for bad in (
        dict(expected_revision=1),
        dict(start=5),
        dict(context="missing"),
        dict(intended="Kathryn"),
        dict(heard="not Catherine"),
        dict(heard="blue truck"),
        dict(heard="Katherine\n"),
        dict(source_id=str(uuid4())),
    ):
        assert write(body | bad).status_code in (404, 409, 422)
    assert c.get(path, headers=h["a"]).json()["items"] == []
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(write, (body, body | dict(operation_id=str(uuid4()), action="reject")))
        )
    assert sorted(x.status_code for x in results) == [200, 409]
    value = c.get(path, headers=h["a"]).json()
    (row,) = value["items"]
    if results[0].status_code == 200:
        assert write(body).json() == results[0].json()
        assert row["active"]
    else:
        assert not row["active"]
    undo = {k: body[k] for k in ("epoch", "expected_revision")} | dict(
        operation_id=str(uuid4()), action="remove", collection=value["collection"], id=row["id"]
    )
    assert write(undo).status_code == 200
    assert write(undo).status_code == 200
    assert c.get(path, headers=h["a"]).json()["items"] == []
    assert write(undo | dict(operation_id=str(uuid4()))).status_code == 409


def test_space_revocation_and_cascading_erasure(harness):
    from ada.models import User
    from ada.records import dependent_rows

    h = harness
    sid, path, body = ready(h)
    c = h["client"]
    result = c.put(path, json=body, headers=h["a"])
    assert result.status_code == 200, result.text
    other = space(h)
    for name in ("said_by", "word_fixes"):
        put(h, change(h, other, name))
    assert c.get(f"/v1/scopes/{other}/words", headers=h["a"]).json()["items"] == []
    with h["sessions"].begin() as db:
        user = db.get(User, h["a_id"])
        history = h["app"].state.features.history
        rows = dependent_rows(db, user, history, {("version", body["source_id"])})
        assert any(r.kind == "word_fix" for r in rows)
        history.erase(db, user, rows)
    assert c.get(path, headers=h["a"]).json()["items"] == []
    put(h, change(h, sid, "word_fixes", False))
    assert c.get(path, headers=h["a"]).status_code == 404


def test_rejected_match_cannot_return_automatically(harness):
    h = harness
    _, path, body = ready(h)
    c = h["client"]
    body["action"] = "reject"
    r = c.put(path, json=body, headers=h["a"])
    assert r.status_code == 200
    assert c.put(path, json=body, headers=h["a"]).json() == r.json()
    book = c.get(path, headers=h["a"]).json()
    assert not book["items"][0]["active"]
    for action in ("accept", "reject"):
        data = body | dict(operation_id=str(uuid4()), collection=book["collection"], action=action)
        assert c.put(path, json=data, headers=h["a"]).status_code == 409


def test_no_automatic_chains():
    from ada.errors import ServiceError
    from ada.word_fixes import close, validate_phrases

    assert close("lora", "Laura") and close("robo ticks", "robotics")
    assert not close("can't", "can") and not close("meeting", "not meeting")
    with pytest.raises(ServiceError):
        validate_phrases([("Mia", "Mira", ""), ("Mira", "Mia", "")])
    with pytest.raises(ServiceError):
        validate_phrases([("Mia", "Mira", ""), ("MIA", "Myra", "")])
