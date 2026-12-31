"""Ephemeral, attributed extracts from a fixed sender, subject and inbox window."""

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from ada.calendar_tools import clean
from ada.connected import Direct, Enroll, Grant, invalid
from ada.errors import ServiceError
from ada.schedule_time import zone
from ada.temporary import Card, Turn


class MailQuery(Direct):
    query: str = Field(min_length=1, max_length=96, repr=False)


def timestamp(message):
    raw = message["date"]
    if not isinstance(raw, str) or len(raw) > 128:
        raise ValueError
    try:
        value = datetime.fromisoformat(raw)
    except ValueError:
        value = parsedate_to_datetime(raw)
    if value.tzinfo is None:
        raise ValueError
    return value.astimezone(timezone.utc)


def eligible(m, b, at, sender=None):
    labels = m["labelIds"]
    if (
        not isinstance(labels, list)
        or not isinstance(m["subject"], str)
        or not isinstance(m["sender"], str)
    ):
        raise ValueError
    if (
        "internalDate" in m
        and not b.start.timestamp() * 1000 <= int(m["internalDate"]) < b.end.timestamp() * 1000
    ):
        return False
    return (
        "INBOX" in labels
        and not {"SPAM", "TRASH", "DRAFT"}.intersection(labels)
        and b.start <= at < b.end
        and (not b.query or b.query.casefold() in m["subject"].casefold())
        and (not sender or sender.casefold() in m["sender"].casefold())
    )


def extract(body):
    """Local sentence ranking. Keep original order and omit reply chains and URLs."""
    if not isinstance(body, str) or len(body) > 32768:
        raise ValueError
    lines = []
    for line in body.splitlines():
        if re.match(r"(?i)^\s*(?:>|on .+ wrote:|-----original message|from:|--\s*$)", line):
            break
        if line.strip():
            lines.append(re.sub(r"(?i)\b(?:https?://|mailto:|www\.)\S+", "[link omitted]", line))
    text = clean(" ".join(lines), 4096)
    if not text:
        return "No eligible plain text.", True
    sentences = re.split(r"(?<=[.!?])\s+", text)[:50]
    tokens = [set(re.findall(r"\w{4,}", s.casefold())) for s in sentences]
    frequency = Counter(w for words in tokens for w in words)
    keep = sorted(
        range(len(sentences)),
        key=lambda i: -sum(frequency[w] for w in tokens[i]) / max(1, len(tokens[i])),
    )[:2]
    picked = " ".join(sentences[i] for i in sorted(keep))
    return clean(picked, 420), len(body) > 420 or len(sentences) > 2 or len(lines) != len(
        body.splitlines()
    )


@dataclass(repr=False)
class Inbox:
    sender: str | None = None
    searched: bool = False
    pending: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    partial: bool = False


class MailTurn(Turn):
    def arguments(self):
        b = self.bound
        if not self.job.searched:
            q = f"in:inbox after:{int(b.start.timestamp())} before:{int(b.end.timestamp())}"
            q += f' from:"{self.job.sender}"' if self.job.sender else ""
            q += f' subject:"{b.query}"' if b.query else ""
            return "search_threads", dict(
                query=q, pageSize=5, view="THREAD_VIEW_SUMMARY", includeTrash=False
            )
        return "get_message", dict(messageId=self.job.pending[0][1], messageFormat="PLAIN_TEXT")

    def search(self, data):
        j = self.job
        threads = data.get("threads", [])
        if (
            not isinstance(threads, list)
            or len(threads) > 5
            or (not threads and set(data) - {"threads", "nextPageToken"})
        ):
            raise ValueError
        j.partial = bool(data.get("nextPageToken"))
        seen = set()
        for thread in threads:
            messages = thread["messages"]
            if not isinstance(messages, list) or len(messages) > 1:
                raise ValueError
            if not messages:
                j.partial = True
                continue
            m = messages[0]
            tid, mid = thread["id"], m["id"]
            if (
                not all(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", key) for key in [tid, mid])
                or mid in seen
            ):
                raise ValueError
            seen.add(mid)
            at = timestamp(m)
            j.partial |= int(thread.get("messageCount", 1)) > 1
            if eligible(m, self.bound, at, j.sender):
                j.pending.append((at, mid, tid, m["subject"], m["sender"]))
            else:
                j.partial = True
        j.pending.sort(reverse=True)
        j.partial |= len(j.pending) > 3
        del j.pending[3:]
        j.searched = True

    def message(self, m):
        j = self.job
        at, mid, tid, subject, sender = j.pending.pop(0)
        if (
            m.get("htmlBody")
            or m["id"] != mid
            or m["threadId"] != tid
            or m["sender"] != sender
            or not isinstance(sender, str)
            or m["subject"] != subject
            or timestamp(m) != at
            or not eligible(m, self.bound, at, j.sender)
        ):
            raise ValueError
        body, partial = extract(m["plaintextBody"])
        j.partial |= partial or bool(m.get("attachments") or m.get("attachmentIds"))
        when = at.astimezone(zone(self.bound.zone_name)).isoformat(timespec="minutes")
        j.lines.append(
            f"Message {len(j.lines) + 1} · {when} · {clean(sender, 96)} · {clean(subject, 120)}\nExtract · {body}"
        )

    def accept(self, data):
        try:
            if self.job.searched:
                self.message(data)
            else:
                self.search(data)
            return bool(self.job.pending)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, IndexError):
            raise ServiceError(503, "connected_result_invalid") from None

    def finish(self, manager, p):
        j = self.job
        state = "partial" if j.partial else "read"
        manager.service.guard(self.bound, p, state)
        if len(j.lines) > 1:
            j.lines.append("Separate sources may disagree. Check the original messages.")
        return manager.card(
            self,
            state,
            lines=j.lines or ["No matching messages in this sample."],
            partial=j.partial,
        )


def literal(words, pattern=r"[\w .'-]{1,96}"):
    """Words that cannot add a Gmail search operator."""
    return bool(re.fullmatch(pattern, words)) and any(x.isalnum() for x in words)


def read_mail(manager, owner, scope, p, body, sender=None):
    if (
        body.query is not None
        and not literal(body.query)
        or sender is not None
        and not literal(sender, r"[\w .'@+-]{1,96}")
    ):
        invalid()
    turn = MailTurn(manager.service.issue(owner, scope, p, body, "gmail"), Inbox(sender), "inline")
    manager.remember(turn)
    return manager.run(turn, p)


def mail_router(manager, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected/gmail",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 422, 429, 503),
    )

    @r.get("/access", response_model=Grant)
    def mail_access(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return manager.service.access(owner, str(scope_id), request.scope["ada.principal"], "gmail")

    @r.put("/access", response_model=Grant)
    def set_mail_access(
        scope_id: UUID, request: Request, body: Enroll, owner: str = Depends(current_user)
    ):
        updated = manager.service.access(
            owner, str(scope_id), request.scope["ada.principal"], "gmail", body
        )
        with manager.lock:
            for turn in manager.turns.values():
                b = turn.bound
                if (
                    b.owner == owner
                    and b.scope == str(scope_id)
                    and b.source == "gmail"
                    and b.revision < updated.revision
                ):
                    # Keep only a receipt until expiry so an outstanding challenge
                    # reports revoked access, even across immediate re-enrollment.
                    turn.state = "revoked"
                    turn.job = turn.session = turn.card = turn.challenge = None
                    turn.bound = replace(b, query=None, label="")
        return updated

    @r.post("/read", response_model=Card)
    def temporary_mail(
        scope_id: UUID, request: Request, body: MailQuery, owner: str = Depends(current_user)
    ):
        return read_mail(manager, owner, str(scope_id), request.scope["ada.principal"], body)

    return r
