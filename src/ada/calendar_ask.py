"""Answer a calendar question typed in Chat, without saving it.

The model sees the owner's question and today's date, and only picks which days to
read. It never sees calendar content, so event text cannot instruct it. The frozen
choice then goes through the same checked, temporary read as the Calendar page.
"""

import re
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictInt, StrictStr, ValidationError, field_validator

from ada.agent_provider import validate_message
from ada.connected import Operation, denied, invalid
from ada.errors import ServiceError
from ada.providers import ProviderError
from ada.schedule_time import zone
from ada.temporary import Card, ReadRequest
from ada.tools import Arguments, ToolSpec

PLAN_SECONDS = 30
MOST_DAYS = 31
# The commonest questions need no model, so they also work when it is slow or away.
SIMPLE = re.compile(
    r"(?:what do i have|what(?:'s| is) (?:on|in) my (?:calendar|schedule)|show (?:me )?my calendar)"
    r"(?: for| on)? (today|tomorrow)[ ?.!]*",
    re.I,
)

POLICY = """You choose which days of the owner's calendar ADA should read for one question.
You never see the calendar and never answer the question. Call read_days exactly once.
The owner's local time now is {now} ({weekday}).
Use these exact ranges for these words:
{ranges}
The next days are: {ahead}.
Set day to the first day to read and days to how many days the question covers.
A date without a year means the next one to come, unless the question is about the past.
If no day is named, such as "when is my next meeting", start today and use {limit} days.
Set words only when the question names a particular person, topic or place, using that
name alone. General words such as meeting, event, busy, free or plans are not words.
If the question covers more than {most} days, or asks to add, change or delete something,
do not call the tool. Reply only with: unavailable
"""


class Days(Arguments):
    day: StrictStr = Field(pattern=r"^\d{4}-\d\d-\d\d$", description="First local day, YYYY-MM-DD.")
    days: StrictInt = Field(ge=1, le=31, description="Number of days to read.")
    words: StrictStr | None = Field(
        default=None, max_length=96, description="A named person, topic or place. Usually omitted."
    )

    @field_validator("day")
    @classmethod
    def real(cls, value):
        return date.fromisoformat(value).isoformat()

    @field_validator("words")
    @classmethod
    def literal(cls, value):
        value = " ".join((value or "").split())
        if not value.isprintable():
            raise ValueError("printable words required")
        return value or None


class Nothing(Arguments):
    pass


READ_DAYS = ToolSpec(
    "read_days", "read-days-v1", "Choose the calendar days to read.", Days, Nothing, 64, 1, 30
)


class CalendarQuestion(Operation):
    timezone: str = Field(min_length=1, max_length=80)
    question: str = Field(min_length=1, max_length=500, repr=False)
    # A spoken question needs the separate voice choice of the same permission.
    origin: Literal["typed", "voice"] = "typed"


class CalendarAnswer(Card):
    day: str
    days: int
    asked_days: int
    words: str | None = Field(default=None, repr=False)


def ranges(today):
    """Common phrases as exact days, so the model does no calendar arithmetic."""
    monday = today + timedelta(days=7 - today.weekday())
    saturday = max(today, monday - timedelta(days=2))
    month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    after = (month + timedelta(days=32)).replace(day=1)
    spans = {
        "yesterday": (today - timedelta(days=1), today),
        "today": (today, today + timedelta(days=1)),
        "tomorrow": (today + timedelta(days=1), today + timedelta(days=2)),
        "this week": (today, monday),
        "this weekend": (saturday, monday),
        "next week": (monday, monday + timedelta(days=7)),
        "this month": (today, month),
        "next month": (month, after),
    }
    return "\n".join(
        f"- {name}: day {first.isoformat()}, days {(last - first).days}"
        for name, (first, last) in spans.items()
    )


def coming(today):
    return ", ".join((today + timedelta(days=i)).strftime("%a %Y-%m-%d") for i in range(14))


def one_call(provider, policy, content, spec, unclear):
    """One closed tool choice for one owner message. Anything else is unclear, never a guess."""
    messages = [{"role": "system", "content": policy}, {"role": "user", "content": content}]
    message = validate_message(provider.complete(messages, [spec.native()]))
    calls = message.get("tool_calls")
    if not calls or calls[0]["function"]["name"] != spec.name:
        unclear()
    try:
        return spec.arguments.model_validate(calls[0]["function"]["arguments"])
    except ValidationError:
        unclear()


def policy_for(now, limit):
    return POLICY.format(
        now=now.strftime("%Y-%m-%d %H:%M"),
        weekday=now.strftime("%A"),
        ahead=coming(now.date()),
        ranges=ranges(now.date()),
        limit=limit,
        most=MOST_DAYS,
    )


def choose(provider, question, now, limit):
    if simple := SIMPLE.fullmatch(question.strip().replace("\u2019", "'")):
        later = simple[1].casefold() == "tomorrow"
        return Days(day=(now.date() + timedelta(days=later)).isoformat(), days=1)
    return one_call(provider, policy_for(now, limit), question, READ_DAYS, invalid)


def allowed(service, owner, scope, p, b, source="calendar"):
    """The current grant and the owner's local time. The read checks the same facts again."""
    grant = service.access(owner, scope, p, source)
    if b.expected_epoch != grant.epoch:
        raise ServiceError(410, "connected_erased")
    if (
        not grant.enabled
        or b.account_id != grant.account_id
        or b.expected_revision != grant.revision
        or b.origin == "voice"
        and not grant.voice
    ):
        denied()
    try:
        return grant, datetime.fromtimestamp(service.clock() / 1000, zone(b.timezone))
    except (ValueError, OverflowError, OSError):
        invalid()


class CalendarAsk:
    def __init__(self, manager, provider, capacity):
        self.manager, self.provider, self.capacity = manager, provider, capacity

    def ask(self, owner, scope, p, b):
        grant, now = allowed(self.manager.service, owner, scope, p, b)
        if not self.capacity.acquire(blocking=False):
            raise ServiceError(503, "generation_capacity_busy")
        try:
            picked = choose(self.provider, b.question, now, grant.days)
        except (ProviderError, ValueError, KeyError, TypeError):
            raise ServiceError(503, "calendar_question_unavailable") from None
        finally:
            self.capacity.release()
        # The grant sets how much one read may cover. Say so instead of hiding the rest.
        days = min(picked.days, grant.days)
        card = self.manager.start(
            owner,
            scope,
            p,
            ReadRequest(
                operation_id=b.operation_id,
                expected_epoch=b.expected_epoch,
                expected_revision=b.expected_revision,
                account_id=b.account_id,
                origin=b.origin,
                timezone=b.timezone,
                day=picked.day,
                days=days,
                query=picked.words,
            ),
        )
        return CalendarAnswer(
            **card.model_dump(),
            day=picked.day,
            days=days,
            asked_days=picked.days,
            words=picked.words,
        )


def ask_router(service, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected/calendar",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 413, 422, 429, 503),
    )

    @r.post("/ask", response_model=CalendarAnswer)
    def ask_calendar(
        scope_id: UUID, request: Request, body: CalendarQuestion, owner: str = Depends(current_user)
    ):
        return service.ask(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
