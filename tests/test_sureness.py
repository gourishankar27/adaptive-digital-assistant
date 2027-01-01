from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from test_features import change, put, read, setup, space
from test_forget import act
from test_memory import add, note
from test_retrieval import chat, conversation_scope

from ada.providers import Completion
from ada.records import DAY
from ada.sureness import age_label, lifetime


@pytest.mark.parametrize(
    "predicate,days",
    [
        ("weekend_plan", 14),
        ("mood", 14),
        ("workplace", 90),
        ("home_city", 90),
        ("project", 90),
        ("preferred_language", 365),
        ("other", 180),
        ("birth_date", None),
        ("name", None),
    ],
)
def test_boundaries(predicate, days):
    assert lifetime(predicate, "fact") == days
    assert age_label(predicate, "fact", (days or 999) * DAY - 1) == "said"
    if days:
        assert age_label(predicate, "fact", days * DAY) == "may be outdated"


def start(h):
    setup(h, "forget,sureness,memory_changes")
    cid, sid = conversation_scope(h)
    h["settings"].conversation_deletion_enabled = True
    for grant in ("forget", "sureness", "memory_changes"):
        put(h, change(h, sid, grant))
    return cid, sid


def check(h, sid, k, who="a", status=200):
    r = h["client"].get(f"/v1/scopes/{sid}/memory/{k}/sureness", headers=h.get(who, {}))
    assert r.status_code == status, r.text
    return r.json()


def test_scoped_confirmation(harness):
    h = harness
    cid, sid = start(h)
    old = (datetime.now(UTC) - timedelta(days=370)).replace(microsecond=0).isoformat()
    k = add(h, sid, note(h, sid), valid_from=old).json()["id"]
    check(h, sid, k, None, 401)
    check(h, sid, k, "b", 404)
    check(h, space(h), k, status=404)
    data = check(h, sid, k)
    assert data["label"] == "may be outdated"
    assert data["quote"] == "I prefer Python."
    st = read(h, sid)
    command = dict(
        expected_revision=st["revision"],
        epoch=st["epoch"],
        stamp=data["stamp"],
        operation_id=str(uuid4()),
    )

    def confirm(**extra):
        return h["client"].post(
            f"/v1/scopes/{sid}/memory/{k}/confirm-current", headers=h["a"], json=command | extra
        )

    assert confirm(stamp=str(uuid4())).status_code == 409
    saved = confirm()
    assert saved.status_code == 200, saved.text
    assert saved.json() == confirm().json()
    assert saved.json()["label"] == "confirmed"
    assert saved.json()["effective"] == data["effective"]
    assert confirm(operation_id=str(uuid4())).status_code == 409
    add(h, sid, note(h, sid, "I prefer Go."), value="Go")
    assert check(h, sid, k)["label"] == "disputed"
    act(h, sid, k)
    check(h, sid, k, status=404)
    assert confirm().status_code == 404


def test_exact_answer_and_evidence(harness):
    h = harness
    cid, sid = start(h)
    key = add(h, sid, note(h, sid)).json()["id"]

    def why(r, conversation=cid, status=200):
        response = h["client"].get(
            f"/v1/requests/{r}/sureness",
            headers=h["a"],
            params=dict(scope_id=sid, conversation_id=conversation),
        )
        assert response.status_code == status, response.text
        return response.json()["items"] if status == 200 else None

    h["provider"].complete = lambda m: Completion("Python [M1] and [M5].", "test", 10, 5)
    r = chat(h, cid, "What programming language do I prefer?").json()["request_id"]
    h["provider"].complete = lambda m: Completion("No reference.", "test", 10, 5)
    r2 = chat(h, cid, "What programming language do I prefer?").json()["request_id"]
    assert not why(r2)
    why(r, uuid4(), 404)
    (evidence,) = why(r)
    assert evidence["quote"] == "I prefer Python." and evidence["citation"] == "M1"
    act(h, sid, key)
    assert not why(r)
    put(h, change(h, sid, "sureness", False))
    why(r, status=404)


def test_caution_requires_upgrade_and_survives_replay(harness):
    from ada.retrieval import message_cost

    h = harness
    cid, sid = start(h)
    old = (datetime.now(UTC) - timedelta(days=400)).replace(microsecond=0).isoformat()
    k = add(h, sid, note(h, sid), valid_from=old).json()["id"]
    text = "What programming language do I prefer?"
    assert chat(h, cid, text).status_code == 200
    assert "may be outdated" not in str(h["provider"].calls[-1])
    path = f"/v1/conversations/{cid}/feature-prompt"
    client = h["client"]
    state = client.get(path, headers=h["a"]).json()
    body = dict(
        operation_id=str(uuid4()), epoch=state["epoch"], expected_revision=state["revision"]
    )
    assert client.put(path, json=body, headers=h["a"]).status_code == 200
    rid = str(uuid4())
    first = chat(h, cid, text, rid)
    assert first.status_code == 200, first.text
    assert "M1 may be outdated" in str(h["provider"].calls[-1])
    assert sum(map(message_cost, h["provider"].calls[-1])) <= h["settings"].prompt_bytes
    info = check(h, sid, k)
    state = read(h, sid)
    body = dict(
        operation_id=str(uuid4()),
        epoch=state["epoch"],
        expected_revision=state["revision"],
        stamp=info["stamp"],
    )
    assert (
        client.post(
            f"/v1/scopes/{sid}/memory/{k}/confirm-current", headers=h["a"], json=body
        ).status_code
        == 200
    )
    assert first.json() == chat(h, cid, text, rid).json()
    assert chat(h, cid, text).status_code == 200
    assert "M1 may be outdated" not in str(h["provider"].calls[-1])
