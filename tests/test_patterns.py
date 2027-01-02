"""A repeated statement can support one suggestion, never a goal write."""

from uuid import uuid4

from sqlalchemy import select
from test_features import change, put, read
from test_night_memory import action, begin, enroll, packet, quiet, sentence
from test_work import body, save

from ada.models import now_ms
from ada.records import DAY
from ada.work_models import WorkItem


def setup(h):
    cid, sid, f = begin(h, False)
    h["settings"].features += ",time_sense,patterns,routine_activity"
    put(h, change(h, sid, "time_sense"))
    state = read(h, sid)
    r = h["client"].put(
        "/v1/me/clock",
        headers=h["a"],
        json=dict(
            operation_id=str(uuid4()),
            scope_id=sid,
            epoch=state["epoch"],
            expected_revision=state["revision"],
            clock_revision=0,
            zone="UTC",
            observed_at=now_ms(),
        ),
    )
    assert r.status_code == 200
    return cid, sid, f


def decide(h, sid, op="present", status=200, who="a", request=None, **more):
    r = h["client"].post(
        f"/v1/scopes/{sid}/patterns",
        headers=h.get(who, {}),
        json=request or packet(h, sid, op, **more),
    )
    assert r.status_code == status, r.text
    return r.json()


def start(h):
    cid, sid, f = setup(h)
    decide(h, sid, status=401, who=None)
    decide(h, sid, status=404, who="b")
    put(h, change(h, sid, "patterns", False))
    decide(h, sid, status=404)
    put(h, change(h, sid, "patterns"))
    from ada.patterns import parse

    f.generation.provider.match = parse
    from ada.providers import Completion

    f.chat.provider.complete = lambda messages: Completion("Understood.", "scripted")
    enroll(h, cid, sid)
    return cid, sid, f


def collect(h, f, cid, sid, text, ago):
    sentence(h, cid, sid, text)
    quiet(f)
    f.patterns.event_time = lambda v: v.created_at - ago * DAY
    out = action(h, sid, "run")
    assert out["result"] == "reviewed"
    assert not out["ideas"] and not out["saved"]


def test_owner_authority_and_recalculation(harness):
    h = harness
    cid, sid, f = start(h)
    collect(h, f, cid, sid, " ".join(["I want to learn geometry."] * 10), 2)
    assert not decide(h, sid)["item"]
    collect(h, f, cid, sid, "I would like to study geometry.", 1)
    card = decide(h, sid)["item"]
    assert card["kind"] == "goal" and card["days"] == 2
    assert decide(h, sid)["item"] == card
    decide(h, sid, "yes", target=card["id"], stamp=str(uuid4()), status=409)
    proposal = decide(h, sid, "yes", target=card["id"], stamp=card["stamp"])
    assert proposal["preview"] and "geometry" in proposal["item"]["text"]
    with h["sessions"]() as db:
        assert db.scalar(select(WorkItem)) is None
    enroll(h, cid, sid, False)
    assert not decide(h, sid)["item"]
    decide(h, sid, "yes", target=card["id"], stamp=card["stamp"], status=409)


def test_decline_equivalent_and_shelve(harness):
    h = harness
    cid, sid, f = start(h)
    for days in (4, 3):
        collect(h, f, cid, sid, "I want to learn Spanish.", days)
    card = decide(h, sid)["item"]
    deny = packet(h, sid, "no", target=card["id"], stamp=card["stamp"])
    assert not decide(h, sid, request=deny)["item"]
    assert not decide(h, sid, request=deny)["item"]
    for days in (2, 1):
        collect(h, f, cid, sid, "I want to study Spanish. I want to learn Italian.", days)
    assert not decide(h, sid)["item"]
    f.patterns.clock = lambda: now_ms() + DAY
    other = decide(h, sid)["item"]
    assert "Italian" in other["text"]
    assert not decide(h, sid, "later", target=other["id"], stamp=other["stamp"])["item"]
    f.patterns.clock = lambda: now_ms() + 31 * DAY
    assert decide(h, sid)["item"]["shelve"]
    f.patterns.clock = lambda: now_ms() + 32 * DAY
    assert not decide(h, sid)["item"]
    done = body(fields=dict(kind="goal", description="learn Italian", status="planned"))
    assert save(h, sid, str(uuid4()), done).is_success
    f.patterns.clock = lambda: now_ms() + 95 * DAY
    assert not decide(h, sid)["item"]
    with h["sessions"]() as db:
        assert db.scalar(select(WorkItem)).status == "planned"


def test_language_table():
    from ada.patterns import parse

    for i in range(10):
        topic = f"instrument {i}"
        for phrase in (
            "I want to learn ",
            "I would like to practice ",
            "My goal is to study ",
            "I'd like to master ",
        ):
            assert parse(phrase + topic + ".").predicate == "aim"
        for phrase in (
            "I just practiced ",
            "I just studied ",
            "I have just reviewed ",
            "I just played ",
        ):
            assert parse(phrase + topic + ".").predicate == "routine"
        for phrase in (
            "My friend wants to learn ",
            "I might learn ",
            "I want to learn his ",
            "I want to learn the medical ",
            "I almost practiced ",
            "Did I just practice ",
            "I just studied her ",
            "I just practiced for my friend ",
        ):
            assert not parse(phrase + topic + ".")
        for prefix in ("I want to learn ", "I just practiced "):
            for ending in ("?", " if I could.", " as a joke.", " or art."):
                assert not parse(prefix + topic + ending)


def test_observed_days_windows_and_travel():
    from ada.patterns import Point, matches

    def event(day, m=550, t="routine/study", wk=False, z="UTC"):
        return Point(str(day), t, "studied", day, m, wk, z)

    def find(days):
        return list(matches(days, 100, "UTC"))

    days = [event(98), event(95, 568), event(82, 660)]
    assert not find([days[0]] * 10)
    assert not find([*days[:2], event(94, 670)])
    assert not find([*days[:2], event(91, z="America/Denver"), event(93, wk=True), event(72)])
    assert find(days)[0].observed == 3
    days.extend([event(99, t=""), event(96, t="")])
    assert find(days)[0].days == 3
    assert not find(days + [event(80, t="")])
    assert find([event(99, 1420), event(94, 20), event(91, 13)])
    assert not find([event(5, t="aim/learn"), event(99, t="aim/learn")])


def test_second_source_deleted(harness):
    from test_chat_library import call

    h = harness
    first, sid, f = start(h)
    h["settings"].conversation_controls_enabled = True
    from ada.models import Conversation

    with h["sessions"]() as db:
        pid = db.get(Conversation, first).personality_id
    second = (
        h["client"]
        .post(
            "/v1/conversations",
            headers=h["a"],
            json=dict(scope_id=sid, title="Second source", personality_id=pid),
        )
        .json()["id"]
    )
    enroll(h, second, sid)
    for i, c in enumerate((first, second)):
        collect(h, f, c, sid, "I want to learn navigation.", 2 - i)
    d = decide(h, sid)["item"]
    assert d
    op = str(uuid4())
    impact = call(h, "/preview", dict(operation_id=op, ids=[second]))
    call(h, "/confirm", dict(operation_id=op, token=impact["token"]))
    assert not decide(h, sid)["item"]


def test_work_routine_needs_permission(harness):
    h = harness
    _, sid, f = start(h)
    put(h, change(h, sid, "routine_activity", False))
    from datetime import datetime, timezone

    tick = int(datetime(2026, 12, 17, tzinfo=timezone.utc).timestamp() * 1000)
    f.patterns.clock = lambda: tick
    for i in (1, 2, 3):
        k = str(uuid4())
        assert save(
            h, sid, k, body(fields=dict(kind="task", description="Practice violin", status="done"))
        ).is_success
        with h["sessions"].begin() as db:
            db.get(WorkItem, (h["a_id"], k)).updated_at = tick - i * DAY
    assert not decide(h, sid)["item"]
    put(h, change(h, sid, "routine_activity"))
    idea = decide(h, sid)["item"]
    assert idea["kind"] == "routine" and idea["observed"] == 3
    put(h, change(h, sid, "routine_activity", False))
    assert not decide(h, sid)["item"]


def test_focus_and_reviewed_practice_require_live_sources(harness):
    from test_modes import choose
    from test_study import act, create, grant, post

    from ada.models import User
    from ada.records import Records

    h = harness
    _, sid, f = start(h)
    put(h, change(h, sid, "routine_activity"))
    h["settings"].study_enabled = h["settings"].outreach_enabled = h["settings"].outreach_focus = (
        True
    )
    study = h["app"].state.study
    outreach = h["app"].state.outreach
    study.history = outreach.history = f.history
    space = f"/v1/scopes/{sid}"
    reminder = space + "/outreach"
    h["client"].put(reminder + "/mode", headers=h["a"], json=choose()).raise_for_status()
    post(
        h,
        reminder + "/focus",
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_revision=1,
            minutes=25,
            allow_due=False,
        ),
    ).raise_for_status()
    path = space + "/study"
    h["client"].put(path + "/access", headers=h["a"], json=grant()).raise_for_status()
    data, _ = create(h, sid)
    card = post(h, path + "/cards", data).json()
    change_result = post(h, path + "/practice", act(card, "correct"))
    assert change_result.is_success, change_result.text
    current = change_result.json()["card"]

    def labels():
        with h["sessions"]() as db:
            s = Records(f.history, db, db.get(User, h["a_id"]), sid)
            return {e.label for e in f.patterns.other(s, "UTC")}

    assert labels() == {"practice study cards", "start a focus session"}
    post(h, path + "/practice", act(current, "erase")).raise_for_status()
    assert labels() == {"start a focus session"}
    h["settings"].outreach_focus = False
    assert labels() == set()
