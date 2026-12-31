"""A reminder asked for in Chat is only suggested. The owner still confirms it."""

from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_calendar_ask import Picker

from ada.models import Event, Request
from ada.reminder_ask import SUGGEST, suggest
from ada.schedule_models import Schedule, ScheduleReceipt

NOW = datetime(2026, 12, 31, 16, 20, 30)
MESSAGE = "Remind me to call Mom tomorrow at 5"


def pick(message=MESSAGE, now=NOW, **arguments):
    provider = Picker({"text": "call Mom"} | arguments, name=SUGGEST.name)
    return suggest(provider, message, now), provider


def test_message_becomes_exact_local_time():
    result, provider = pick(day="2027-01-01", time="17:00")
    assert result == dict(
        text="Call Mom",
        day="2027-01-01",
        start_local="2027-01-01T17:00",
        needs=None,
        frequency="once",
        count=1,
    )
    messages, tools = provider.seen[0]
    assert "Fri 2027-01-01" in messages[0]["content"] and messages[1]["content"] == MESSAGE
    assert len(provider.seen) == len(tools) == 1


@pytest.mark.parametrize(
    "arguments,start,needs",
    [
        ({"in_minutes": 20}, "2026-12-31T16:41", None),
        ({"time": "18:00"}, "2026-12-31T18:00", None),
        # A clock time that has passed today means the next one.
        ({"time": "09:00"}, "2027-01-01T09:00", None),
        ({"day": "2026-12-31", "time": "09:00"}, None, "past"),
        ({"day": "2026-12-30"}, None, "past"),
        ({"day": "2027-01-04"}, None, "time"),
        ({}, None, "time"),
        # A repeat moves on to its next day, and a weekly one never guesses its weekday.
        (
            {"day": "2026-12-31", "time": "09:00", "frequency": "weekly"},
            "2027-01-07T09:00",
            None,
        ),
        ({"day": "2026-12-31", "time": "09:00", "frequency": "daily"}, "2027-01-01T09:00", None),
        ({"time": "18:00", "frequency": "weekly"}, None, "time"),
    ],
)
def test_time_is_worked_out_or_asked_for(arguments, start, needs):
    result, _ = pick(**arguments)
    assert (result["start_local"], result["needs"]) == (start, needs)


def test_only_the_owners_words_are_used():
    for text in ("Call Mom and wish her a happy birthday", "Buy a present"):
        assert pick(text=text, time="17:00")[0]["text"] == "Call Mom tomorrow at 5"
    polite = "Hey Ada, can you please remind me about the dentist"
    assert pick(polite, text="Visit Dr Rao")[0]["text"] == "The dentist"
    assert pick("Remind me", text="Something")[0]["text"] == "Remind me"


def test_repeats_always_end():
    assert pick(time="08:00", frequency="daily")[0]["count"] == 30
    assert pick(day="2027-01-04", time="08:00", frequency="weekly")[0]["count"] == 12
    assert pick(time="08:00", frequency="daily", count=5)[0]["count"] == 5
    assert pick(time="08:00", count=5)[0]["count"] == 1


def path_for(h):
    created = h["client"].post(
        "/v1/scopes", headers=h["a"], json={"name": "Reminders", "kind": "personal"}
    )
    return f"/v1/scopes/{created.json()['id']}/schedules"


def test_suggestion_saves_nothing_and_fits_the_reviewed_preview(harness):
    h = harness
    path = path_for(h)
    asks = h["app"].state.reminder_ask
    asks.scheduling.clock = lambda: 1798734030000  # 2026-12-31 16:20:30 UTC
    asks.provider = Picker(
        {"text": "call Mom", "day": "2027-01-01", "time": "17:00"}, name=SUGGEST.name
    )
    body = {"timezone": "UTC", "message": MESSAGE}
    reply = h["client"].post(path + "/suggest", headers=h["a"], json=body)
    assert reply.status_code == 200, reply.text
    card = reply.json()
    with h["sessions"]() as db:
        for table in (Schedule, ScheduleReceipt, Event, Request):
            assert db.scalar(select(func.count()).select_from(table)) == 0
    keep = ("text", "timezone", "start_local", "frequency", "count")
    definition = {k: card[k] for k in keep} | {"expires_at": "2027-01-02T17:00:00Z"}
    preview = {"operation_id": str(uuid4()), "definition": definition}
    done = h["client"].post(path + "/preview", headers=h["a"], json=preview)
    assert done.status_code == 200 and done.json()["definition"]["text"] == "Call Mom"


def test_no_model_call_without_access_or_capacity(harness):
    h = harness
    path = path_for(h) + "/suggest"
    asks = h["app"].state.reminder_ask
    provider = asks.provider = Picker(error="provider_timeout")
    body = {"timezone": "UTC", "message": MESSAGE}

    def ask(headers=h["a"], **change):
        return h["client"].post(path, headers=headers, json=body | change)

    assert ask(headers={}).status_code == 401
    assert ask(headers=h["b"]).status_code == 404
    assert ask(timezone="bad/zone").status_code == 422
    assert ask(message=" ").status_code == 422
    assert ask(message="x" * 1001).status_code == 422
    assert ask(day="2027-01-01").status_code == 422
    assert asks.capacity.acquire(blocking=False) and asks.capacity.acquire(blocking=False)
    try:
        assert ask().json()["detail"] == "generation_capacity_busy"
    finally:
        asks.capacity.release()
        asks.capacity.release()
    assert not provider.seen
    assert ask().json()["detail"] == "reminder_question_unavailable"
    asks.provider = Picker(text="unavailable")
    assert ask().json()["detail"] == "reminder_unclear"
    # Every failure gives its place back.
    assert asks.capacity.acquire(blocking=False) and asks.capacity.acquire(blocking=False)
    asks.capacity.release()
    asks.capacity.release()
