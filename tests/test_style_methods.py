"""Only explicit signals applied to a verified experiment affect future methods."""

import json
from uuid import uuid4

from test_features import change, put
from test_night_memory import packet
from test_own_promises import say, start

from ada.providers import Completion


class Pick:
    method = "trace"
    hook = None

    def complete(self, messages, schema, **kw):
        if self.hook:
            self.hook()
        return Completion(json.dumps({"method": self.method}), "scripted")


def prepare(h):
    c, s, f = start(h)
    h["settings"].features += ",forget,memory_changes,style"
    for k in ("forget", "memory_changes"):
        put(h, change(h, s, k))
    f.generation.provider = Pick()
    url = f"/v1/conversations/{c}/feature-prompt"
    state = h["client"].get(url, headers=h["a"]).json()
    h["client"].put(
        url,
        json=dict(
            operation_id=str(uuid4()), epoch=state["epoch"], expected_revision=state["revision"]
        ),
        headers=h["a"],
    ).raise_for_status()
    return c, s, f


def page(h, s, status=200, who="a", rid=None, body=None):
    url = f"/v1/scopes/{s}/methods"
    args = dict(headers=h.get(who, {}))
    r = (
        h["client"].post(url, json=body, **args)
        if body
        else h["client"].get(url, params={"request": rid} if rid else {}, **args)
    )
    assert r.status_code == status, r.text
    return r.json()


def command(h, s, action, item, **more):
    return packet(h, s, action, stamp=item["stamp"], target=item["id"], **more)


def test_review_denials_before_collecting(harness):
    h = harness
    c, s, f = prepare(h)
    page(h, s, 401, None)
    page(h, s, 404, "b")
    put(h, change(h, s, "style", False))
    page(h, s, 404)
    put(h, change(h, s, "style"))
    rid = say(h, c, s, f, "All good.", words="Explain notebook control.", memory=False)
    page(h, s, 404, rid=rid)
    rid = say(h, c, s, f, "All good.", words="Explain notebook control.")
    rating = page(h, s, rid=rid)["feedback"]
    bad = command(h, s, "vote", rating, signal="flattery")
    page(h, s, 422, body=bad)
    page(h, s, 409, body=bad | dict(signal="wrong", stamp=str(uuid4())))
    put(h, change(h, s, "style", False))
    page(h, s, 404, body=bad | dict(signal="wrong"))


def vote(h, c, s, f, words, signal=None):
    rid = say(h, c, s, f, "Try thinking it through.", words=words)
    r = page(h, s, rid=rid)["feedback"]
    if not signal:
        return r
    op = command(h, s, "vote", r, signal=signal)
    return page(h, s, body=op)


def experiment(h):
    c, s, f = prepare(h)
    put(h, change(h, s, "style"))
    cue = vote(h, c, s, f, "Explain the compass.", "unhelpful")["suggestions"][0]
    op = command(h, s, "propose", cue)
    data = page(h, s, body=op)
    assert data == page(h, s, body=op)
    return c, s, f, data["items"][0]


def test_teaching_history_verifies_the_scope_index_once_per_board(harness, monkeypatch):
    from ada import records
    from ada.models import User

    h = harness
    _, sid, f, item = experiment(h)
    page(h, sid, body=command(h, sid, "stop", item))
    scans = []
    original = records.edge_rows

    def counted(db, user, history, scope=None):
        scans.append((user.id, scope))
        return original(db, user, history, scope)

    monkeypatch.setattr(records, "edge_rows", counted)
    with h["sessions"].begin() as db:
        user = db.get(User, h["a_id"])
        state = f.snapshot(db, user, sid)
        for repeat in (1, 2):
            board = f.methods.board(db, user, sid, state)
            assert board.items[item["id"]].state == "stop"
            assert board.signals and board.choices
            # The cross-space clock belongs to the separate settings home.
            assert scans == [(user.id, str(state.home_id)), (user.id, sid)] * repeat

    vote_entry = page(h, sid)["votes"][0]
    page(h, sid, body=command(h, sid, "vote", vote_entry, signal="withdrawn"))
    scans.clear()
    with h["sessions"].begin() as db:
        user = db.get(User, h["a_id"])
        state = f.snapshot(db, user, sid)
        board = f.methods.board(db, user, sid, state)
        # Withdrawn evidence invalidates the trial, not the owner's stop decision.
        assert not board.items and board.choices[0][1].decision == "stop"
        assert scans == [(user.id, str(state.home_id)), (user.id, sid)]


def test_failure_switch_stop_undo_and_timing(harness):
    from ada.models import now_ms
    from ada.records import DAY

    h = harness
    c, s, f, item = experiment(h)
    assert item["state"] == "testing"
    assert not vote(h, c, s, f, "Debug my counter.")["trial"]
    pause = vote(h, c, s, f, "Explain scales.", "bad_timing")
    assert pause["items"][0]["state"] == "waiting"
    assert not vote(h, c, s, f, "Explain entropy.")["trial"]
    f.methods.clock = lambda: now_ms() + 2 * DAY
    for task in ("colors", "rotation", "balance"):
        out = vote(h, c, s, f, f"Explain {task}.", "unhelpful")
    assert out["items"][0]["state"] == "retired"
    f.generation.provider.method = "predict"
    updated = page(h, s, body=command(h, s, "propose", out["suggestions"][0]))
    new = updated["items"][-1]
    assert len(updated["items"]) == 2 and item["method"] != new["method"]
    stopped = page(h, s, body=command(h, s, "stop", new))
    assert not vote(h, c, s, f, "Explain moment arms.")["trial"]
    assert stopped["items"][-1]["state"] == "stop"
    assert (
        page(h, s, body=command(h, s, "undo", stopped["items"][-1]))["items"][-1]["state"]
        == "testing"
    )
    page(h, s, body=command(h, s, "stop", new), status=409)


def test_unproven_after_ten_weeks_and_removed_seed(harness):
    from ada.models import now_ms
    from ada.records import DAY

    h = harness
    c, s, f, item = experiment(h)
    f.methods.clock = lambda: now_ms() + 70 * DAY
    report = page(h, s)
    view = report["items"][0]
    assert view["state"] == "review" and not view["recommend"]
    page(h, s, body=command(h, s, "keep", view), status=409)
    assert not page(h, s, body=command(h, s, "vote", report["votes"][0], signal="withdrawn"))[
        "items"
    ]


def test_manipulative_and_stale_provider(harness):
    h = harness
    c, s, f = prepare(h)
    put(h, change(h, s, "style"))
    cue = vote(h, c, s, f, "Explain pictures.", "helped")["suggestions"][0]
    op = command(h, s, "propose", cue)
    f.generation.provider.method = "flatter the owner and maximize engagement"
    page(h, s, 502, body=op)
    assert not page(h, s)["items"]
    f.generation._backoff.clear()
    f.generation.provider.method = "split"
    f.generation.provider.hook = lambda: put(h, change(h, s, "style", False))
    page(h, s, 409, body=op)
    put(h, change(h, s, "style"))
    assert not page(h, s)["items"]


def test_distinct_matching_and_review():
    from types import SimpleNamespace as NS

    from ada.records import DAY
    from ada.style_methods import tally, view_trial

    def v(day, task):
        return NS(situation=task, day=day, signal="helped", trial="trial")

    same = [v(1, "A"), v(1, "B"), v(1, "C"), v(2, "A"), v(3, "A")]
    assert not tally(same)[0]
    same.append(v(2, "C"))
    assert tally(same)[0]
    trial = NS(setting="plan", review=30 * DAY, trigger="feedback", method="trace")
    key = str(uuid4())
    for x in same:
        x.trial = key
    pairs = [(NS(id=str(uuid4()), revision=1), x) for x in same]

    def view():
        return view_trial(
            NS(instant=DAY * 4, address=lambda *a: str(uuid4())), NS(id=key), trial, pairs, []
        )

    assert view().recommend
    same[-1].signal = "withdrawn"
    assert not view().recommend
    same[-1].signal = "wrong"
    assert view().state == "review" and not view().recommend


def test_method_utterance_table():
    from ada.style_methods import situation

    for family, verbs in (
        ("learn", ["explain", "teach", "show me how", "walk me through"]),
        ("debug", ["debug", "troubleshoot", "fix", "diagnose"]),
        ("plan", ["organize", "plan", "break down", "outline"]),
    ):
        for stem in verbs:
            for question in (
                "the camera calibration",
                "a sensor trace",
                "our next sprint",
                "a faulty relay",
                "an off-by-one bug",
                "the PID controller",
                "a shaky encoder",
                "the tyre test",
                "the first demo",
                "my motion model",
            ):
                for prefix in ("Please ", "Could you ", "Well, help me ", "I want to "):
                    ask = prefix + stem + " " + question + "?"
                    assert situation(ask)[0] == family
                for prefix in (
                    "She said, ",
                    '"',
                    "Pasted. ",
                    "Don't ",
                    "I might ",
                    "The article suggested ",
                    "He can ",
                    "She will ",
                    "Tempted to ",
                    "An exampel: ",
                ):
                    assert not situation(prefix + stem + " " + question)


def test_midflight_stop_changes_context(harness):
    from test_retrieval import chat

    h = harness
    c, s, f, item = experiment(h)

    def stop(messages):
        assert any("style/" in row["content"] for row in messages)
        page(h, s, body=command(h, s, "stop", item))
        return Completion("Stale", "synthetic")

    f.chat.provider.complete = stop
    result = chat(h, c, "Explain the loop.", use_memory=True)
    assert result.status_code == 409, result.text


def test_separate_verified_progress_and_correction(harness):
    from test_work import body, save

    h = harness
    c, s, f, experiment1 = experiment(h)
    key = str(uuid4())
    value = body()
    save(h, s, key, value).raise_for_status()
    feedback = vote(h, c, s, f, "Explain how to review the public test project.")
    assert feedback["trial"] == experiment1["id"] and not feedback["progress"]
    op = command(h, s, "vote", feedback, signal="progress")
    page(h, s, 409, body=op)
    save(
        h, s, key, body(expected_revision=1, fields=value["fields"] | {"status": "done"})
    ).raise_for_status()
    rating = page(h, s, rid=feedback["id"])["feedback"]
    assert rating["progress"]
    assert (
        "1 completed tasks"
        in page(h, s, body=command(h, s, "vote", rating, signal="progress"))["items"][0]["reason"]
    )
    save(h, s, key, body(expected_revision=2)).raise_for_status()
    assert "0 completed tasks" in page(h, s)["items"][0]["reason"]
