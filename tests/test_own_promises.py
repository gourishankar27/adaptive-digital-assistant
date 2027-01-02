from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy import select
from test_features import change, put, read, setup
from test_night_memory import packet
from test_retrieval import chat, conversation_scope
from test_windows_coaching import annotate

from ada.models import now_ms
from ada.providers import Completion
from ada.schedule_models import Schedule


def start(h):
    setup(h, "mind,time_sense,own_promises,said_by,scheduling")
    c, s = conversation_scope(h)
    f = h["app"].state.features
    for feature in ["time_sense", "said_by", "mind", "scheduling"]:
        put(h, change(h, s, feature))
    state = read(h, s)
    h["client"].put(
        "/v1/me/clock",
        headers=h["a"],
        json=dict(
            scope_id=s,
            operation_id=str(uuid4()),
            expected_revision=state["revision"],
            epoch=state["epoch"],
            clock_revision=0,
            zone="UTC",
            observed_at=now_ms(),
        ),
    ).raise_for_status()
    return c, s, f


def say(h, c, s, f, response, *, words="There is a moment to plan.", memory=True):
    f.chat.provider.complete = lambda _: Completion(response, "scripted")
    rid = str(uuid4())
    r = chat(h, c, words, request_id=rid, use_memory=memory)
    assert r.is_success, r.text
    if memory:
        annotate(h, c, s, rid, words, "typed", revision=read(h, s)["revision"])
    return rid


def fetch(h, s, status=200, who="a"):
    r = h["client"].get("/v1/me/commitments", headers=h.get(who, {}), params=dict(scope_id=s))
    assert r.status_code == status, r.text
    return r.json()


def act(h, s, entry, verb, status=200, **more):
    data = packet(h, s, verb, stamp=entry["stamp"], scope_id=s, **more)
    r = h["client"].post(
        "/v1/me/commitments/" + entry["id"] + "/actions", json=data, headers=h["a"]
    )
    if status is not None:
        assert r.status_code == status, r.text
    return r


def test_denied_capture_impossible_and_withdraw(harness):
    h = harness
    c, s, f = start(h)
    fetch(h, s, 401, None)
    fetch(h, s, 404, "b")
    put(h, change(h, s, "own_promises", False))
    fetch(h, s, 404)
    say(h, c, s, f, "I will call the team tomorrow.")
    put(h, change(h, s, "own_promises"))
    say(h, c, s, f, "I will send the report tomorrow.", memory=False)
    assert not fetch(h, s)["items"]
    say(h, c, s, f, "I'll call the studio tomorrow.")
    (item,) = fetch(h, s)["items"]
    assert item["state"] == "unsupported" and not item["proof"]
    act(h, s, item, "accept", 409)
    act(h, s, item, "complete", 422)
    act(h, s, item, "withdraw")
    assert not fetch(h, s)["items"]


def test_no_schedule_on_accept_and_concurrent_devices(harness):
    h = harness
    c, s, f = start(h)
    put(h, change(h, s, "own_promises"))
    say(h, c, s, f, "I'll remind you about the rehearsal in 10 minutes.")
    (item,) = fetch(h, s)["items"]
    assert item["state"] == "said" and item["deadline"]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: act(h, s, item, "accept", None).status_code, range(2)))
    assert sorted(results) == [200, 409]
    (planned,) = fetch(h, s)["items"]
    assert planned["state"] == "accepted" and not planned["proof"]
    with h["sessions"]() as db:
        assert not db.scalar(select(Schedule))
    f.commitments.clock = lambda: planned["deadline"] + 100
    assert fetch(h, s)["items"][0]["state"] == "missed"


def test_explicit_commitment_and_lookalike_corpus():
    from ada.own_promises import detect

    for phrase, kind in (
        ("remind you about", "reminder"),
        ("follow up on", "followup"),
        ("study", "study"),
        ("check my memory about", "memory_test"),
        ("call", "unsupported"),
    ):
        for prefix in (
            "I'll ",
            "I’ll ",
            "I will ",
            "I promise to ",
            "I am going to ",
            "I'll also ",
            "I will also ",
            "I’ll also ",
        ):
            line = prefix + phrase + " the rehearsal tomorrow."
            start, end, matched = list(detect(line))[0]
            assert matched == kind and line[start:end] == line
        for prefix in (
            "He will ",
            "If I can, I will ",
            "I could ",
            "She said I'll ",
            "I won't ",
            "Example. I'll ",
            '"I will ',
            "I might ",
        ):
            assert not list(detect(prefix + phrase + " the rehearsal tomorrow."))
    assert not list(detect("I'll call the team if you ask."))
    assert not list(detect("I'll ask you tomorrow?"))


def test_correction_once_and_removed_chat(harness):
    from test_chat_library import call

    h = harness
    c, s, f = start(h)
    h["settings"].conversation_controls_enabled = h["settings"].conversation_deletion_enabled = True
    put(h, change(h, s, "own_promises"))
    rid = say(h, c, s, f, "I will send the file.")

    def correct(rid):
        state = read(h, s)
        op = dict(
            scope_id=s,
            operation_id=str(uuid4()),
            epoch=state["epoch"],
            expected_revision=state["revision"],
        )
        r = h["client"].post(
            "/v1/requests/" + rid + "/commitment-correction", headers=h["a"], json=op
        )
        assert r.status_code == 200, r.text
        return r.json()["notice"]

    assert correct(rid)
    assert not correct(rid)
    assert not correct(say(h, c, s, f, "Understood."))
    op = str(uuid4())
    impact = call(h, "/preview", dict(operation_id=op, ids=[c]))
    call(h, "/confirm", dict(operation_id=op, token=impact["token"]))
    assert not fetch(h, s)["items"]


def schedule(h, s, accepted):
    from datetime import datetime, timedelta, timezone

    from test_schedule_time import definition

    service = h["app"].state.scheduling
    service.settings.scheduler_enabled = True
    now = now_ms()
    service.clock = lambda: now
    t = datetime.fromtimestamp(now / 1000, tz=timezone.utc)
    policy = h["client"].post(
        "/v1/scheduling/policy",
        headers=h["a"],
        json=dict(operation_id=str(uuid4()), expected_revision=0, enabled=True),
    )
    policy.raise_for_status()
    st = read(h, s)
    d = definition(
        start_local=(t + timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M"),
        timezone="UTC",
        expires_at=(t + timedelta(days=1)).isoformat(),
        frequency="once",
        count=1,
    )
    key = accepted["schedule"]
    b = dict(
        operation_id=str(uuid4()),
        definition=d,
        desktop=dict(
            commitment=accepted["id"],
            schedule_id=key,
            expected_generation=0,
            revision=st["revision"],
            epoch=st["epoch"],
            clock_revision=1,
        ),
    )
    preview = h["client"].post(f"/v1/scopes/{s}/schedules/preview", json=b, headers=h["a"])
    assert preview.is_success, preview.text
    op = dict(
        operation_id=str(uuid4()),
        preview_id=b["operation_id"],
        expected_generation=0,
        consent_revision=h["client"]
        .get("/v1/scheduling/policy", headers=h["a"])
        .json()["revision"],
    )
    return (
        service,
        now,
        lambda: h["client"].post(f"/v1/schedules/{key}/confirm", headers=h["a"], json=op),
    )


def test_receipt_replay_and_inbox_proof(harness):
    h = harness
    c, s, f = start(h)
    put(h, change(h, s, "own_promises"))
    say(h, c, s, f, "I'll remind you about the notebook.")
    accepted = act(h, s, fetch(h, s)["items"][0], "accept").json()["items"][0]
    service, now, confirm = schedule(h, s, accepted)
    response = confirm()
    assert response.is_success, response.text
    assert response.json() == confirm().json()
    planned = fetch(h, s)["items"][0]
    assert planned["state"] == "planned" and not planned["proof"]
    act(h, s, planned, "withdraw", 409)
    service.clock = f.commitments.clock = lambda: now + 190000
    assert service.run_once() and not service.run_once()
    delivered = fetch(h, s)["items"][0]
    assert delivered["state"] == "completed" and delivered["proof"]
    with h["sessions"].begin() as db:
        db.get(Schedule, (h["a_id"], accepted["schedule"])).generation += 1
    stale = fetch(h, s)["items"][0]
    assert stale["state"] == "changed" and not stale["proof"]


def test_withdraw_or_revoke_before_schedule_confirmation(harness):
    h = harness
    c, s, f = start(h)
    put(h, change(h, s, "own_promises"))
    say(h, c, s, f, "I'll remind you about the notebook.")
    accepted = act(h, s, fetch(h, s)["items"][0], "accept").json()["items"][0]
    _, _, confirm = schedule(h, s, accepted)
    act(h, s, accepted, "withdraw")
    assert confirm().status_code in (404, 409)
    put(h, change(h, s, "own_promises", False))
    assert confirm().status_code in (404, 409)
    with h["sessions"]() as db:
        assert not db.scalar(select(Schedule))


def test_unfinished_reply_does_not_enter_list(harness):
    from ada.providers import ProviderError

    h = harness
    c, s, f = start(h)
    put(h, change(h, s, "own_promises"))

    def broken(messages):
        raise ProviderError("provider_timeout")

    f.chat.provider.complete = broken
    assert chat(h, c, "I have a question.", use_memory=True).status_code == 502
    assert not fetch(h, s)["items"]


def test_retire_when_reminder_expires_without_delivery(harness):
    h = harness
    c, s, f = start(h)
    put(h, change(h, s, "own_promises"))
    say(h, c, s, f, "I'll remind you about the notebook.")
    accepted = act(h, s, fetch(h, s)["items"][0], "accept").json()["items"][0]
    service, now, confirm = schedule(h, s, accepted)
    confirm().raise_for_status()
    service.clock = f.commitments.clock = lambda: now + 2 * 86400000
    service.run_once()
    missed = fetch(h, s)["items"][0]
    assert missed["state"] == "missed" and not missed["proof"]
    assert not act(h, s, missed, "withdraw").json()["items"]


def test_independently_approved_recall_and_result(harness):
    from test_memory import add, note
    from test_recall_trial import Answer, approve, cmd, post

    h = harness
    c, s, f = start(h)
    h["settings"].features += ",forget,sureness,memory_test"
    put(h, change(h, s, "memory_test", False))
    for k in ("own_promises", "forget", "sureness"):
        put(h, change(h, s, k))
    say(h, c, s, f, "I will check my recall about that.")
    item = fetch(h, s)["items"][0]
    assert not item["can_accept"]
    k = add(h, s, note(h, s)).json()["id"]
    q = approve(h, s, k)
    item = fetch(h, s)["items"][0]
    act(h, s, item, "accept", 404, target=k)
    entry = act(h, s, item, "accept", target=q).json()["items"][0]
    assert entry["state"] == "accepted" and not entry["proof"]
    f.chat.provider = Answer()
    post(h, s, cmd(h, s, "run", q))
    result = fetch(h, s)["items"][0]
    assert result["state"] == "completed" and result["proof"]
    put(h, change(h, s, "memory_test", False))
    assert not fetch(h, s)["items"][0]["proof"]
