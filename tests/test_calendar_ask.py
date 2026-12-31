"""A calendar question in Chat picks days, reads once and is never saved."""

from copy import deepcopy
from datetime import date, datetime
from uuid import uuid4

import pytest
from test_connected import CLOCK
from test_temporary import CANARY, check_dump, connect

from ada.calendar_ask import choose, ranges
from ada.errors import ServiceError
from ada.providers import ProviderError

QUESTION = "PRIVATE-QUESTION-402A what do I have on Sunday the 8th?"


class Picker:
    def __init__(self, *arguments, name="read_days", text=None, error=None):
        self.arguments, self.name, self.text, self.error = list(arguments), name, text, error
        self.seen = []

    def complete(self, messages, tools):
        self.seen.append((messages, tools))
        if self.error:
            raise ProviderError(self.error)
        if self.text:
            return {"role": "assistant", "content": self.text}
        call = {"function": {"name": self.name, "arguments": self.arguments.pop(0)}}
        return {"role": "assistant", "content": "", "tool_calls": [call]}


def prepare(h, tmp_path, provider):
    path, s, f, _, b = connect(h, tmp_path)
    app = h["app"]
    app.state.calendar_ask.provider = provider
    body = {k: b[k] for k in ("expected_epoch", "expected_revision", "account_id", "timezone")}

    def ask(question=QUESTION, headers=h["a"], **kw):
        body["operation_id"] = str(uuid4())
        return h["client"].post(
            path + "/calendar/ask", headers=headers, json=body | dict(question=question) | kw
        )

    return ask, f, s


def test_question_becomes_one_bounded_read_and_leaves_no_trace(harness, tmp_path):
    h = harness
    provider = Picker({"day": "2026-03-08", "days": 1})
    ask, f, _ = prepare(h, tmp_path, provider)
    reply = ask()
    assert reply.status_code == 200 and reply.headers["cache-control"] == "no-store"
    card = reply.json()
    assert (card["state"], card["day"], card["days"], card["words"]) == (
        "read",
        "2026-03-08",
        1,
        None,
    )
    assert CANARY in card["lines"][0] and "QUESTION" not in reply.text
    assert [c["name"] for c in f.calls] == ["list_events"]
    assert f.calls[0]["arguments"]["startTime"] == "2026-03-08T00:00:00"
    # One call, made before the calendar was read, with the question and no event text.
    assert len(provider.seen) == 1 and CANARY not in str(provider.seen)
    if h["backend"] == "sqlite":
        check_dump(h)
        with h["sessions"]() as db:
            dump = "\n".join(db.connection().connection.driver_connection.iterdump())
        assert "PRIVATE-QUESTION" not in dump


@pytest.mark.parametrize(
    "provider",
    [
        Picker(text="unavailable"),
        Picker({"day": "2026-03-08", "days": 1}, name="create_event"),
        Picker({"day": "2026-03-08", "days": 32}),
        Picker({"day": "2026-02-30", "days": 1}),
        Picker({"day": "2026-03-08"}),
        Picker({"day": "2026-03-08", "days": 1, "calendar_id": "someone else"}),
    ],
)
def test_unclear_choice_reads_nothing(harness, tmp_path, provider):
    ask, f, _ = prepare(harness, tmp_path, deepcopy(provider))
    reply = ask()
    assert reply.status_code == 422 and not f.calls
    assert "PRIVATE-QUESTION" not in reply.text


def test_no_model_call_without_permission_or_capacity(harness, tmp_path):
    h = harness
    provider = Picker(error="provider_timeout")
    ask, f, s = prepare(h, tmp_path, provider)
    assert ask(headers={}).status_code == 401
    assert ask(headers=h["b"]).status_code == 404
    assert ask(expected_revision=2).status_code == 409
    assert ask(expected_epoch=1).status_code == 410
    assert ask(account_id=str(uuid4())).status_code == 409
    assert ask(question="").status_code == 422
    assert ask(timezone="bad/zone").status_code == 422
    assert ask(origin="background").status_code == 422
    s.clock = lambda: CLOCK + 2 * 86400000
    assert ask().status_code == 409
    s.clock = lambda: CLOCK
    capacity = h["app"].state.calendar_ask.capacity
    assert not provider.seen
    assert capacity.acquire(blocking=False) and capacity.acquire(blocking=False)
    try:
        assert ask().json()["detail"] == "generation_capacity_busy" and not provider.seen
    finally:
        capacity.release()
        capacity.release()
    reply = ask()
    assert reply.json()["detail"] == "calendar_question_unavailable"
    assert reply.status_code == 503 and len(provider.seen) == 1 and not f.calls
    # A failed answer gives its place back.
    assert capacity.acquire(blocking=False) and capacity.acquire(blocking=False)
    capacity.release()
    capacity.release()


def test_spoken_question_needs_the_voice_choice(harness, tmp_path):
    h = harness
    path, _, f, a, _ = connect(h, tmp_path)
    provider = h["app"].state.calendar_ask.provider = Picker(
        *[{"day": "2026-03-08", "days": 1}] * 2
    )

    def ask(revision, origin):
        body = dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_revision=revision,
            account_id=a["account_id"],
            timezone="America/New_York",
            question=QUESTION,
            origin=origin,
        )
        return h["client"].post(path + "/calendar/ask", headers=h["a"], json=body)

    assert ask(1, "voice").status_code == 200
    url = path + "/calendar/access"
    now = h["client"].get(url, headers=h["a"]).json()
    quiet = a | dict(
        operation_id=str(uuid4()),
        expected_sequence=now["sequence"],
        expected_revision=now["revision"],
        voice=False,
    )
    assert h["client"].put(url, headers=h["a"], json=quiet).status_code == 200
    assert ask(2, "voice").status_code == 409 and len(provider.seen) == len(f.calls) == 1
    assert ask(2, "typed").status_code == 200


def test_words_and_length_are_kept_within_the_grant():
    now = datetime(2026, 12, 31, 9, 0)
    provider = Picker({"day": "2026-12-31", "days": 7, "words": "  Dr   Rao "}, {"day": "x"})
    assert choose(provider, "when do I see Dr Rao?", now, 7).words == "Dr Rao"
    assert "Fri 2027-01-01" in provider.seen[0][0][0]["content"]
    with pytest.raises(ServiceError):
        choose(provider, "?", now, 7)


def test_plain_today_and_tomorrow_need_no_model():
    now = datetime(2026, 12, 31, 23, 50)
    for text, day in [
        ("What do I have tomorrow?", "2027-01-01"),
        ("what\u2019s on my calendar today", "2026-12-31"),
        ("Show me my calendar for tomorrow.", "2027-01-01"),
    ]:
        assert choose(None, text, now, 7).model_dump() == dict(day=day, days=1, words=None)
    with pytest.raises(AttributeError):  # Anything longer goes to the model.
        choose(None, "What do I have tomorrow with Priya?", now, 7)


def test_phrases_have_exact_days():
    assert ranges(date(2026, 12, 31)).splitlines()[3:] == [
        "- this week: day 2026-12-31, days 4",
        "- this weekend: day 2027-01-02, days 2",
        "- next week: day 2027-01-04, days 7",
        "- this month: day 2026-12-31, days 1",
        "- next month: day 2027-01-01, days 31",
    ]
    assert "- this weekend: day 2027-01-03, days 1" in ranges(date(2027, 1, 3))


def test_a_longer_question_is_shortened_visibly(harness, tmp_path):
    ask, f, _ = prepare(harness, tmp_path, Picker({"day": "2026-03-02", "days": 30}))
    card = ask().json()
    assert (card["days"], card["asked_days"]) == (7, 30)
    assert f.calls[0]["arguments"]["endTime"] == "2026-03-09T00:00:00"
