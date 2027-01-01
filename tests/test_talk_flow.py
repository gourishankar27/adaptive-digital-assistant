from test_features import change, put, read, setup
from test_retrieval import conversation_scope
from test_streaming import ControlledStream, attach, submit, wait_state

from ada.models import Request
from ada.providers import Completion


def start(h, grant=True):
    setup(h, "mind,said_by,talk_flow")
    c, s = conversation_scope(h)
    for name in ("mind", "said_by"):
        put(h, change(h, s, name))
    if grant:
        put(h, change(h, s, "talk_flow"))
    return c, s


def stop(h, s, r, code, who="a", **kw):
    state = read(h, s)
    b = dict(scope_id=s, epoch=state["epoch"], expected_revision=state["revision"], attempt=1)
    res = h["client"].post(f"/v1/requests/{r}/stop-for-join", headers=h.get(who, {}), json=b | kw)
    assert res.status_code == code, res.text
    return res.json()


class Quiet(ControlledStream):
    def stream(self, messages, cancel):
        self.entered.set()
        while not self.release.wait(0.01):
            if cancel.is_set():
                self.cancel_seen.set()
                return
        yield "First visible word."
        yield Completion("First visible word.", self.model, 4, 5)


def test_join_never_cancels_a_preview_or_disabled_request(harness):
    h = harness
    c, s = start(h, False)
    p = attach(h)
    r, created = submit(h, c)
    try:
        assert created.status_code == 202 and p.entered.wait(5)
        stop(h, s, r, 401, None)
        stop(h, s, r, 404, "b")
        stop(h, s, r, 404)
        put(h, change(h, s, "talk_flow"))
        stop(h, s, r, 409)
        stop(h, s, r, 409, attempt=2)
        assert not p.cancel_seen.is_set()
    finally:
        p.release.set()
    assert wait_state(h, r, "completed")["result"]["response"]
    stop(h, s, r, 409)


def test_join_requires_current_silent_attempt_and_zero_output(harness):
    h = harness
    c, s = start(h)
    h["app"].state.chat.provider = p = Quiet()
    r, created = submit(h, c, content="Explain the difference between")
    try:
        assert created.status_code == 202 and p.entered.wait(5)
        assert stop(h, s, r, 200)["outcome"] == "requested"
        result = wait_state(h, r, "cancelled")
        assert not result["provisional"] and result["result"]["error_code"] == "request_cancelled"
        stop(h, s, r, 409)
        assert p.cancel_seen.is_set()
    finally:
        p.release.set()


def test_stale_or_action_like_turn_uses_existing_stream(harness):
    h = harness
    c, s = start(h)
    for line in ["Send the invoice and", "Tell me about"]:
        h["app"].state.chat.provider = p = Quiet()
        r, res = submit(h, c, content=line)
        try:
            assert res.status_code == 202 and p.entered.wait(5)
            if line.startswith("Tell"):
                with h["sessions"].begin() as db:
                    db.get(Request, (h["a_id"], r)).started_at -= 60000
            stop(h, s, r, 409)
        finally:
            p.release.set()
        assert wait_state(h, r, "completed")["result"]["response"]


def test_trigrams_skip_repeated_instructions_quotations_code_and_explicit_repeats():
    from ada.talk_flow import hint, similarity

    line = "The encoder counts ticks. One complete rotation produces one pulse on each crossing of the reference."
    assert similarity(line, line.swapcase()) == 1

    def dialogue(
        second=line,
        current="Can you explain it another way?",
        prior="Explain the count",
        earlier=line,
    ):
        return [
            {"role": r, "content": v}
            for r, v in [
                ("user", "What is an encoder?"),
                ("assistant", earlier),
                ("user", prior),
                ("assistant", second),
                ("user", current),
            ]
        ]

    assert hint(dialogue(second=line + " Yes."))
    for case in [
        dict(prior="What is an encoder?"),
        dict(current="Please repeat exactly."),
        dict(second="Yes."),
        dict(second="> " + line),
        dict(second="\u201c" + line + "\u201d"),
        dict(second="\x60\x60\x60" + line),
        dict(second=line + " [M1]"),
        dict(second="for (i=0;i<10;i++) { " + line + " }"),
    ]:
        assert not hint(dialogue(**case))


def test_repetition_hint_requires_upgrade_and_only_appears_after_overlapping_responses(harness):
    from uuid import uuid4

    from conftest import send

    h = harness
    c, s = start(h)
    seen = []

    def answer(messages):
        seen.append(messages)
        return Completion(
            "The encoder counts ticks. One complete rotation produces one pulse on each crossing of the reference.",
            "synthetic",
        )

    h["app"].state.chat.provider.complete = answer
    for text in [
        "Explain the wheel position.",
        "How does the encoder count?",
        "What does the reference mean?",
    ]:
        assert send(h, c, text, str(uuid4())).is_success
    assert "flow/v1" not in str(seen)
    path = f"/v1/conversations/{c}/feature-prompt"
    state = h["client"].get(path, headers=h["a"]).json()
    h["client"].put(
        path,
        headers=h["a"],
        json=dict(
            operation_id=str(uuid4()), epoch=state["epoch"], expected_revision=state["revision"]
        ),
    ).raise_for_status()
    token = str(uuid4())
    reply = send(h, c, "Use another perspective.", token)
    assert reply.is_success and "flow/v1" in str(seen[-1])
    assert send(h, c, "Please repeat the answer verbatim.", str(uuid4())).is_success
    assert "flow/v1" not in str(seen[-1])
    put(h, change(h, s, "talk_flow", False))
    assert send(h, c, "Use another perspective.", token).json() == reply.json() and len(seen) == 5


def test_web_review_holds_join_only_until_the_decision(harness):
    from test_web_research import approve, prepare

    h = harness
    c, s = start(h)
    _, broker, _, preview = prepare(h)
    h["app"].state.chat.provider = p = Quiet()
    r, created = submit(h, c, content="Explain the difference between")
    try:
        assert created.status_code == 202 and p.entered.wait(5)
        stop(h, s, r, 409)
        assert not broker.calls and not p.cancel_seen.is_set()
        response, _ = approve(h, preview)
        assert response.status_code == 200 and response.json()["state"] == "ready"
        assert stop(h, s, r, 200)["outcome"] == "requested"
        assert wait_state(h, r, "cancelled")["provisional"] == ""
        assert len(broker.calls) == 1
    finally:
        p.release.set()
