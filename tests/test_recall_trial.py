"""Disposable review never creates a conversation, feedback or a retrieval event."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_features import change, put, read, setup, space
from test_forget import act
from test_memory import add, correct, note
from test_retrieval import chat, conversation_scope

from ada.models import Event, Request, RetrievalTrace
from ada.providers import Completion, ProviderError
from ada.records import DAY


class Answer:
    id = model = "scripted"
    text = "Python [M1]"
    count = 0
    hook = None

    def stream(self, messages, cancel):
        self.count += 1
        self.last = messages
        if self.hook:
            self.hook()
        if self.text is None:
            raise ProviderError("provider_timeout")
        yield Completion(self.text, self.model)


def prepare(h):
    setup(h, "mind,forget,sureness,memory_test,status,moves")
    h["settings"].conversation_deletion_enabled = True
    cid, sid = conversation_scope(h)
    k = add(h, sid, note(h, sid)).json()["id"]
    f = h["app"].state.features
    f.chat.provider = Answer()
    for name in ("mind", "forget", "sureness", "status", "moves"):
        put(h, change(h, sid, name))
    return cid, sid, k, f


def get(h, s, claim=None, status=200, who="a"):
    r = h["client"].get(
        f"/v1/scopes/{s}/memory/tests",
        params={"claim": claim} if claim else {},
        headers=h.get(who, {}),
    )
    assert r.status_code == status, r.text
    return r.json()


def cmd(h, s, action, k, **values):
    state = read(h, s)
    return dict(
        action=action,
        target=k,
        expected_revision=state["revision"],
        epoch=state["epoch"],
        operation_id=str(uuid4()),
        **values,
    )


def post(h, s, body, status=200):
    r = h["client"].post(f"/v1/scopes/{s}/memory/tests", json=body, headers=h["a"])
    assert r.status_code == status, r.text
    return r.json()


def approve(h, s, k):
    put(h, change(h, s, "memory_test"))
    d = get(h, s, k)["draft"]
    op = cmd(h, s, "approve", k, stamp=d["stamp"], question=d["question"], expected=d["expected"])
    post(h, s, op)
    return post(h, s, op)["items"][0]["id"]


def test_scope_and_change_retirement(harness):
    h = harness
    cid, sid, k, f = prepare(h)
    get(h, sid, k, 401, None)
    get(h, sid, k, 404, "b")
    put(h, change(h, sid, "memory_test", False))
    get(h, sid, k, 404)
    put(h, change(h, sid, "memory_test"))
    get(h, space(h), k, 404)
    draft = get(h, sid, k)["draft"]
    assert draft["expected"] == "Python" and draft["quote"] == "I prefer Python."
    op = cmd(
        h,
        sid,
        "approve",
        k,
        stamp=draft["stamp"],
        question="Which language do I prefer?",
        expected="Python",
    )
    post(h, sid, op | dict(expected="invented"), 409)
    post(h, sid, op | dict(question=" "), 422)
    q = post(h, sid, op)["items"][0]
    assert q["question"] == op["question"]
    assert correct(h, {"id": k}, note(h, sid, "I prefer Java.")).is_success
    assert not get(h, sid)["items"]
    post(h, sid, cmd(h, sid, "run", q["id"]), 404)
    assert f.chat.provider.count == 0


def test_forget_during_lease_and_deliberate_retirement(harness):
    h = harness
    cid, sid, k, f = prepare(h)
    q = approve(h, sid, k)

    def revoke():
        act(h, sid, k)

    f.chat.provider.hook = revoke
    from ada.errors import ServiceError

    with pytest.raises(ServiceError):
        f.trials.run(None, sid, q, owner=h["a_id"])
    assert not get(h, sid)["items"]
    k2 = add(h, sid, note(h, sid, "I prefer Ruby."), value="Ruby").json()["id"]
    d = get(h, sid, k2)["draft"]
    question = post(
        h,
        sid,
        cmd(h, sid, "approve", k2, stamp=d["stamp"], question=d["question"], expected="Ruby"),
    )["items"][0]
    op = cmd(h, sid, "retire", question["id"], stamp=question["stamp"])
    assert not post(h, sid, op)["items"]
    assert not post(h, sid, op)["items"]
    post(h, sid, cmd(h, sid, "run", question["id"]), 404)


def test_stages_and_contradictions():
    from ada.recall_trial import grade

    trace = {"candidates": [], "selected": []}
    assert grade(trace, "k", "Python", "Python [M1]") == "retrieval"
    trace["candidates"] = [dict(claim_id="k")]
    assert grade(trace, "k", "Python", "Python [M1]") == "selection"
    trace["selected"] = [dict(claim_id="k", label="M1"), dict(claim_id="j", label="M2")]
    for text in ["Python", "Python [M1][M2]", "Python [M2]", "Python [M9]"]:
        assert grade(trace, "k", "Python", text) == "citation"
    for text in [
        "not Python [M1]",
        "Python is wrong [M1]",
        "Python 2 [M1]",
        "Python but actually C [M1]",
    ]:
        assert grade(trace, "k", "Python", text) == "answer"
    assert grade(trace, "k", "Python", "Python [M1].") == "pass"


def test_fortnight_quiet_gaps_and_no_reinforcement(harness):
    h = harness
    cid, s, k, f = prepare(h)
    q = approve(h, s, k)
    t = f.trials.clock()
    model = f.chat.provider

    def run(n):
        f.trials.clock = lambda: t + n * DAY
        f.time.now = f.trials.clock
        return post(h, s, cmd(h, s, "run", q))["items"][0]

    def counts():
        with h["sessions"]() as db:
            return [
                db.scalar(select(func.count()).select_from(table))
                for table in (Request, Event, RetrievalTrace)
            ]

    def moves():
        r = h["client"].get(
            "/v1/me/moves", params={"scope_id": s, "source": "memory_test"}, headers=h["a"]
        )
        assert r.status_code == 200, r.text
        return r.json()["items"]

    start = counts()
    assert run(0)["nights"][0] == "pass"
    assert run(0)["attempts"] == ["pass"]
    assert model.count == 1
    model.text = "not Python [M1]"
    assert not run(2)["regression"]
    assert model.count == 3
    assert not moves()
    model.text = "Python [M1]"
    run(4)
    run(7)
    model.text = "not Python [M1]"
    lost = run(12)
    assert lost["attempts"] == ["answer", "answer"] and lost["regression"]
    assert len(moves()) == len(moves()) == 1
    assert run(12) == lost and model.count == 7
    model.text = "Python [M1]"
    results = run(13)
    assert not results["regression"] and not moves()
    assert results["nights"] == [
        "pass",
        "answer",
        "gap",
        "gap",
        "gap",
        "gap",
        "pass",
        "gap",
        "gap",
        "pass",
        "gap",
        "answer",
        "gap",
        "pass",
    ]
    assert counts() == start
    from conftest import RecordingProvider

    f.chat.provider = RecordingProvider()
    assert chat(h, cid, "Please say hi.").is_success
    assert "exact stored value" not in str(f.chat.provider.calls[-1])
    assert "not Python" not in str(f.chat.provider.calls[-1])


def test_interruption_busy_and_outage_are_gaps(harness):
    h = harness
    cid, s, k, f = prepare(h)
    q = approve(h, s, k)
    model = f.chat.provider
    model.hook = lambda: f.idle.activity(h["a_id"])
    post(h, s, cmd(h, s, "run", q), 409)
    model.hook = None
    model.text = None
    post(h, s, cmd(h, s, "run", q), 503)
    assert get(h, s)["items"][0]["nights"] == ["gap"] * 14
    put(h, change(h, None, "pause_background"))
    post(h, s, cmd(h, s, "run", q), 409)
    assert model.count == 2


def test_cannot_restore_retired_check(harness):
    from ada.history_models import HistoryRecord as Row
    from ada.models import User
    from ada.operations import deletion_ledger
    from ada.recall_trial import TrialAction, edit

    h = harness
    _, sid, k, f = prepare(h)
    q = approve(h, sid, k)
    line = post(h, sid, cmd(h, sid, "run", q))["items"][0]
    op = TrialAction(**cmd(h, sid, "retire", q, stamp=line["stamp"]))
    secret = "disposable-trial"
    with h["sessions"].begin() as db:
        conn = db.connection()
        keys = f.history.export_keys(conn, secret)
        save = db.begin_nested()
        edit(f.trials.store(db, db.get(User, h["a_id"]), sid), op, lambda: None)
        floor = deletion_ledger(conn)
        save.rollback()
        check = select(Row.id).where(Row.kind.in_(("memory_question", "memory_result")))
        assert len(conn.execute(check).all()) == 2
        f.history.recover(conn, keys, secret, floor)
        assert not conn.execute(check).first()
