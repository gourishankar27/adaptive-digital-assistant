"""Answer a question about recent mail typed in Chat, without saving it.

The model sees the owner's question and today's date. It picks days, a sender and subject words,
and never sees mail, so a message cannot instruct it. The frozen choice then goes through the same
checked, temporary read as the Gmail page.
"""

from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictInt, StrictStr, field_validator

from ada.calendar_ask import CalendarAnswer, CalendarQuestion, Nothing, allowed, one_call
from ada.connected import Direct, invalid
from ada.errors import ServiceError
from ada.mail import read_mail
from ada.providers import ProviderError
from ada.tools import Arguments, ToolSpec

POLICY = """You choose which of the owner's inbox messages ADA should look up for one question.
You never see any mail and never answer the question. Call read_mail exactly once and write no
other text.
The owner's local time now is {now} ({weekday}).
Use these exact ranges for these words:
{ranges}
The last days were: {before}.
Set day to the first day to read and days to how many days the question covers, never later
than today. If no time is named, use the range for "recently".
Set sender only to a person, company or address the mail should come from, using that name alone.
Set words only to a named subject of the mail, using one to three words from the question.
General words such as mail, message, inbox, new, latest or important are never words.
If the question asks to write, send, answer, delete or change mail, or asks about sent, unread,
spam or attached items, do not call the tool. Reply only with: unavailable
"""


class Messages(Arguments):
    day: StrictStr = Field(pattern=r"^\d{4}-\d\d-\d\d$", description="First local day, YYYY-MM-DD.")
    days: StrictInt = Field(ge=1, le=366, description="Number of days to read.")
    sender: StrictStr | None = Field(
        default=None, max_length=96, description="Who the mail is from. Usually omitted."
    )
    words: StrictStr | None = Field(
        default=None, max_length=96, description="Words in the subject. Usually omitted."
    )

    @field_validator("day")
    @classmethod
    def real(cls, value):
        return date.fromisoformat(value).isoformat()

    @field_validator("sender", "words")
    @classmethod
    def plain(cls, value):
        return " ".join((value or "").split()) or None


READ_MAIL = ToolSpec(
    "read_mail", "read-mail-v1", "Choose the messages to look up.", Messages, Nothing, 64, 1, 30
)


class MailAnswer(CalendarAnswer):
    sender: str | None = Field(default=None, repr=False)


def ranges(today, limit):
    """Common phrases as exact days, so the model does no calendar arithmetic."""
    monday = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    before = (month - timedelta(days=1)).replace(day=1)
    tomorrow = today + timedelta(days=1)
    spans = {
        "today": (today, tomorrow),
        "yesterday": (today - timedelta(days=1), today),
        "this week": (monday, tomorrow),
        "last week": (monday - timedelta(days=7), monday),
        "this month": (month, tomorrow),
        "last month": (before, month),
        "recently": (tomorrow - timedelta(days=limit), tomorrow),
    }
    return "\n".join(
        f"- {name}: day {first.isoformat()}, days {(last - first).days}"
        for name, (first, last) in spans.items()
    )


def policy_for(now, limit):
    today = now.date()
    return POLICY.format(
        now=now.strftime("%Y-%m-%d %H:%M"),
        weekday=now.strftime("%A"),
        before=", ".join((today - timedelta(days=i)).strftime("%a %Y-%m-%d") for i in range(14)),
        ranges=ranges(today, limit),
    )


class MailAsk:
    def __init__(self, manager, provider, capacity):
        self.manager, self.provider, self.capacity = manager, provider, capacity

    def ask(self, owner, scope, p, b):
        grant, now = allowed(self.manager.service, owner, scope, p, b, "gmail")
        if not self.capacity.acquire(blocking=False):
            raise ServiceError(503, "generation_capacity_busy")
        try:
            picked = one_call(
                self.provider, policy_for(now, grant.days), b.question, READ_MAIL, invalid
            )
        except (ProviderError, ValueError, KeyError, TypeError):
            raise ServiceError(503, "mail_question_unavailable") from None
        finally:
            self.capacity.release()
        first = date.fromisoformat(picked.day)
        end = min(first + timedelta(days=picked.days), now.date() + timedelta(days=1))
        asked = (end - first).days
        if asked < 1:
            invalid()
        # The grant sets how much one read may cover. Keep the newest days and say so.
        days = min(asked, grant.days)
        day = (end - timedelta(days=days)).isoformat()
        read = Direct(
            operation_id=b.operation_id,
            expected_epoch=b.expected_epoch,
            expected_revision=b.expected_revision,
            account_id=b.account_id,
            origin=b.origin,
            timezone=b.timezone,
            day=day,
            days=days,
            query=picked.words,
        )
        card = read_mail(self.manager, owner, scope, p, read, picked.sender)
        return MailAnswer(
            **card.model_dump(),
            day=day,
            days=days,
            asked_days=asked,
            words=picked.words,
            sender=picked.sender,
        )


def mail_ask_router(service, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected/gmail",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 413, 422, 429, 503),
    )

    @r.post("/ask", response_model=MailAnswer)
    def ask_mail(
        scope_id: UUID, request: Request, body: CalendarQuestion, owner: str = Depends(current_user)
    ):
        return service.ask(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
