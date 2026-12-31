"""Turn "remind me to ..." typed in Chat into a reminder the owner can review.

This only suggests. It writes nothing, and the ordinary schedule preview and
confirmation still decide what is saved. The model sees one message and the date.
"""

import re
from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StrictInt, StrictStr, field_validator

from ada.calendar_ask import coming, one_call, ranges
from ada.errors import ServiceError
from ada.evidence import validate_text
from ada.memory import owned_scope
from ada.providers import ProviderError
from ada.schedule_contracts import ScheduleInput
from ada.schedule_time import zone
from ada.tools import Arguments, ToolSpec

PROTOCOL = "ada-reminder-ask-v1"
YEAR_MINUTES = 365 * 24 * 60
# A repeating reminder is always finite. These apply when the owner names no end.
REPEATS = {"once": 1, "daily": 30, "weekly": 12}
OPENING = re.compile(
    r"^\W*(?:(?:hey|hi|ok|okay)\s+)?(?:ada\W+)?(?:(?:please|can you|could you|will you)\s+)*"
    r"(?:remind me|set (?:me )?a reminder|don['\u2019]t let me forget)(?:\s+(?:to|that|about|for))?\s*",
    re.I,
)

POLICY = """You prepare one reminder from the owner's message. The owner reviews it before anything
is saved. Call suggest_reminder exactly once, or reply only with: unavailable
The owner's local time now is {now} ({weekday}).
Use these exact dates for these words:
{ranges}
The next days are: {ahead}.
Set text to what to be reminded of, using only words from the message, without the time.
Set day only when the message names a day. Set time only when it names a clock time, as
24-hour HH:MM. Without am, pm, morning or evening, hours 1 to 7 mean the afternoon or
evening and 8 to 11 mean the morning. "Noon" is 12:00 and "midnight" is 00:00. For
"morning", "afternoon", "evening" or "later" without a clock time, leave time out.
For "in 20 minutes" or "in 2 hours" set only in_minutes.
Set frequency to daily or weekly only when the message asks to repeat, and count only
when it says how many times. For "every Monday" set day to the first coming Monday.
Reply unavailable when the message asks for several different reminders, for a repeat that
is not daily or weekly, or to change or delete a reminder.
"""


class Suggest(Arguments):
    text: StrictStr = Field(min_length=1, max_length=300, description="What to be reminded of.")
    day: StrictStr | None = Field(default=None, description="Local day, YYYY-MM-DD.")
    time: StrictStr | None = Field(default=None, description="Local time, HH:MM, 24-hour.")
    in_minutes: StrictInt | None = Field(default=None, ge=1, le=YEAR_MINUTES)
    frequency: Literal["once", "daily", "weekly"] = "once"
    count: StrictInt | None = Field(default=None, ge=1, le=100)

    @field_validator("day")
    @classmethod
    def real_day(cls, value):
        return date.fromisoformat(value).isoformat() if value else None

    @field_validator("time")
    @classmethod
    def real_time(cls, value):
        if value and not re.fullmatch(r"\d\d:\d\d", value):
            raise ValueError("HH:MM required")
        return time.fromisoformat(value).strftime("%H:%M") if value else None


class Nothing(Arguments):
    pass


SUGGEST = ToolSpec(
    "suggest_reminder",
    "suggest-reminder-v1",
    "Prepare one reminder for review.",
    Suggest,
    Nothing,
    64,
    1,
    30,
)


class ReminderAsk(ScheduleInput):
    timezone: str = Field(min_length=1, max_length=80, strict=True)
    message: str = Field(min_length=1, max_length=1000, strict=True, repr=False)

    @field_validator("message")
    @classmethod
    def valid_message(cls, value):
        validate_text(value)
        if not value.strip():
            raise ValueError("message required")
        return value


class ReminderSuggestion(BaseModel):
    version: Literal["ada-reminder-ask-v1"] = PROTOCOL
    scope_id: UUID
    text: str = Field(repr=False)
    timezone: str
    day: str | None
    # Without a time the owner has to choose one. ADA does not guess it.
    start_local: str | None
    # "past": the message named a moment that is already over.
    needs: Literal["time", "past"] | None
    frequency: Literal["once", "daily", "weekly"]
    count: int


def unclear():
    raise ServiceError(422, "reminder_unclear")


def words(text):
    return set(re.findall(r"\w+", text.casefold()))


def owner_text(message, suggested):
    """Keep the model's shorter wording only when every word is the owner's own."""
    suggested = " ".join(suggested.split())
    if suggested and words(suggested) <= words(message):
        return suggested[0].upper() + suggested[1:]
    rest = " ".join(OPENING.sub("", message, count=1).split()) or " ".join(message.split())
    return rest[0].upper() + rest[1:]


def place(picked, now):
    """The chosen moment in local time, worked out here and not by the model."""
    now = now.replace(tzinfo=None)
    if picked.in_minutes:
        moment = now + timedelta(minutes=picked.in_minutes)
        if moment.second or moment.microsecond:
            moment = moment.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return moment.date(), moment, None
    day = date.fromisoformat(picked.day) if picked.day else None
    if day and day < now.date():
        return None, None, "past"
    # A weekly reminder without a day would silently start on today's weekday.
    if not picked.time or (picked.frequency == "weekly" and not day):
        return day, None, "time"
    clock = time.fromisoformat(picked.time)
    moment = datetime.combine(day or now.date(), clock)
    if moment <= now:
        if day and picked.frequency == "once":
            return day, None, "past"
        # The next one of a repeat, or the next time that clock time comes round.
        moment += timedelta(days=7 if picked.frequency == "weekly" else 1)
    return moment.date(), moment, None


def suggest(provider, message, now):
    policy = POLICY.format(
        now=now.strftime("%Y-%m-%d %H:%M"),
        weekday=now.strftime("%A"),
        ranges=ranges(now.date()),
        ahead=coming(now.date()),
    )
    picked = one_call(provider, policy, message, SUGGEST, unclear)
    day, moment, needs = place(picked, now)
    count = 1 if picked.frequency == "once" else picked.count or REPEATS[picked.frequency]
    return dict(
        text=owner_text(message, picked.text),
        day=day.isoformat() if day else None,
        start_local=moment.strftime("%Y-%m-%dT%H:%M") if moment else None,
        needs=needs,
        frequency=picked.frequency,
        count=count,
    )


class ReminderAsks:
    def __init__(self, scheduling, provider, capacity):
        self.scheduling, self.provider, self.capacity = scheduling, provider, capacity

    def ask(self, owner, scope, principal, body):
        with self.scheduling.sessions.begin() as db:
            self.scheduling._owner(db, owner, principal)
            owned_scope(db, owner, scope)
        try:
            now = datetime.fromtimestamp(self.scheduling.clock() / 1000, zone(body.timezone))
        except (ValueError, OverflowError, OSError):
            raise ServiceError(422, "schedule_calendar_invalid") from None
        if not self.capacity.acquire(blocking=False):
            raise ServiceError(503, "generation_capacity_busy")
        try:
            result = suggest(self.provider, body.message, now)
        except (ProviderError, ValueError, KeyError, TypeError, OverflowError):
            raise ServiceError(503, "reminder_question_unavailable") from None
        finally:
            self.capacity.release()
        return ReminderSuggestion(scope_id=scope, timezone=body.timezone, **result)


def reminder_router(service, current_user, errors):
    r = APIRouter(tags=["durable-scheduling"])

    @r.post(
        "/v1/scopes/{scope_id}/schedules/suggest",
        response_model=ReminderSuggestion,
        responses=errors(401, 404, 409, 410, 413, 422, 503),
    )
    def suggest_reminder(
        scope_id: UUID, request: Request, body: ReminderAsk, owner: str = Depends(current_user)
    ):
        return service.ask(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
