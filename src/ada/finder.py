"""One authorized projection at a time. Search is never a conversation or model input."""

import unicodedata as unicode
from collections import defaultdict
from datetime import UTC, datetime, time
from time import perf_counter
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import LargeBinary, and_, cast, func, literal_column, or_, select

from ada.chat_models import ChatEntry
from ada.errors import ServiceError
from ada.models import Claim, Conversation, Event, Request, Scope, now_ms
from ada.retrieval import _base_query
from ada.schedule_models import Schedule
from ada.work_models import WorkItem

Kind = Literal["chat", "memory", "task", "goal", "journal", "diary", "reminder", "routine"]
LIMIT = 50000
MAX_BYTES = 32 * 1024 * 1024


class Find(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    scope_id: UUID
    query: str = Field(max_length=100, repr=False)
    kinds: list[Kind] = Field(default_factory=list, max_length=8)
    size: int = Field(default=48, ge=1, le=64, strict=True)
    cursor: int = Field(default=0, ge=0, le=10000, strict=True)
    recent: bool = Field(default=False, strict=True)
    target: UUID | None = None

    @model_validator(mode="after")
    def validate_request(self):
        if self.recent:
            if self.query or self.cursor or self.kinds not in ([], ["chat"]):
                raise ValueError("recent_only")
        elif len(self.query.strip()) < 2 or "\x00" in self.query or not folded(self.query.strip()):
            raise ValueError("query_length")
        if self.target and (self.cursor or len(self.kinds) != 1):
            raise ValueError("target_kind")
        return self


class Hit(BaseModel):
    id: UUID
    parent: UUID | None
    scope_id: UUID
    space: str
    kind: Kind
    snippet: str = Field(repr=False)
    start: int
    end: int
    at: int


class Found(BaseModel):
    items: list[Hit]
    partial: bool
    cursor: int | None
    event_offset: int | None = None


def folded(value):
    if value.isascii():
        return value.lower()
    return "".join(
        c for c in unicode.normalize("NFD", value.casefold()) if not unicode.combining(c)
    )


def excerpt(value, pos, length):
    if not length:
        return value[:190], 0, 0
    # Convert matches on folded text back into Unicode scalar offsets.
    if value.isascii():
        start, end = pos, pos + length
    else:
        n = 0
        start = end = None
        for i, c in enumerate(value):
            normalized = folded(c)
            if not normalized:
                continue
            if n >= pos + length:
                end = i
                break
            n += len(normalized)
            if start is None and n > pos:
                start = i
        start = start or 0
        end = end or len(value)
    left = max(0, start - 55)
    right = min(len(value), end + 85)
    prefix = "…" if left else ""
    return (
        prefix + value[left:right] + ("…" if right < len(value) else ""),
        start - left + len(prefix),
        end - left + len(prefix),
    )


class Scan:
    def __init__(self, f, db, u, b):
        self.f, self.db, self.user, self.b = f, db, u, b
        self.scope = str(b.scope_id)
        self.state = f.require(db, u, self.scope, "search")
        self.space = db.scalar(select(Scope.name).filter_by(owner_id=u.id, id=self.scope))
        self.now = now_ms()
        self.q = folded(b.query.strip())
        self.key = str(b.target) if b.target else None
        self.partial = False
        self.remaining = MAX_BYTES
        self.deadline = perf_counter() + 1.25
        self.matches = defaultdict(list)

    def add(self, kind, key, content, at, parent=None):
        if self.key and key != self.key:
            return
        # Literal substring matching has no SQL wildcard or full-text syntax.
        normalized = folded(content)
        pos = normalized.find(self.q)
        if pos < 0:
            return
        rank = 2
        if normalized == self.q:
            rank = 0
        elif not self.q or not pos or not normalized[pos - 1].isalnum():
            rank = 1
        else:
            another = normalized.find(self.q, pos + 1)
            while another > 0:
                if not normalized[another - 1].isalnum():
                    rank, pos = 1, another
                    break
                another = normalized.find(self.q, another + 1)
        self.matches[kind].append((rank, -at, key, parent, content, pos))

    def restricted(self, q, column):
        return q.where(column == self.key) if self.key else q

    def chat(self):
        from ada.memory_visibility import visible

        allowed = select(Conversation.id).where(
            Conversation.scope_id == self.scope,
            Conversation.owner_id == self.user.id,
            Conversation.created_at <= self.now,
            ~select(ChatEntry.id)
            .filter_by(owner_id=self.user.id, mode="private")
            .where(ChatEntry.id == Conversation.id)
            .exists(),
        )
        chats = select(Conversation.id, Conversation.title, Conversation.created_at).where(
            Conversation.id.in_(allowed)
        )
        chats = self.restricted(chats, Conversation.id)
        if self.b.recent:
            latest = (
                select(Event.conversation_id, func.max(Event.created_at).label("at"))
                .where(
                    Event.owner_id == self.user.id,
                    Event.created_at <= self.now,
                    Event.conversation_id.in_(allowed),
                )
                .group_by(Event.conversation_id)
                .subquery()
            )
            q = (
                chats.add_columns(latest.c.at)
                .outerjoin(latest, latest.c.conversation_id == Conversation.id)
                .order_by(
                    func.coalesce(latest.c.at, Conversation.created_at).desc(), Conversation.id
                )
                .limit(5)
            )
            for cid, title, created, last in self.db.execute(q):
                self.add("chat", cid, title, last or created)
            return
        for cid, title, at in self.bounded(chats):
            self.add("chat", cid, title, at)
        events = select(Event.id, Event.conversation_id, Event.content, Event.created_at).where(
            visible(Event.owner_id, Event.request_id, "memory_turn"),
            Event.owner_id == self.user.id,
            Event.conversation_id.in_(allowed),
            Event.created_at <= self.now,
        )
        events = self.restricted(events, Event.id)
        if self.db.bind.dialect.name == "sqlite" and not self.key:
            # Scan in physical order instead of hopping between random UUIDs.
            events = events.order_by(literal_column("events.rowid"))
        # Avoid loading the ORM identity map or creating a second copy of private messages.
        if not self.key and self.q.isascii():
            # Short-circuit definite ASCII misses. Pass every non-ASCII row
            # through the exact same Python matcher on both database engines.
            if self.db.scalar(events.with_only_columns(Event.id).offset(LIMIT).limit(1)):
                self.partial = True
            candidates = events.limit(LIMIT).subquery()
            content = candidates.c.content
            if self.db.bind.dialect.name == "sqlite":
                multibyte = func.length(cast(content, LargeBinary)) != func.length(content)
                matches = func.instr(func.lower(content), self.q) > 0
            else:
                multibyte = func.octet_length(content) != func.char_length(content)
                matches = func.strpos(func.lower(content.collate("C")), self.q) > 0
            events = select(candidates).where(or_(multibyte, matches))
        result = self.db.connection().execute(
            events.limit(LIMIT + 1).execution_options(stream_results=True)
        )
        try:
            for n, (eid, cid, content, at) in enumerate(result):
                self.remaining -= (
                    len(content) if content.isascii() else len(content.encode("utf-8"))
                )
                if (
                    self.remaining < 0
                    or n >= LIMIT
                    or n % 256 == 0
                    and perf_counter() > self.deadline
                ):
                    self.partial = True
                    break
                self.add("chat", eid, content, at, cid)
        finally:
            result.close()

    def memory(self):
        q = _base_query(self.user.id, self.scope, self.now).where(Claim.status == "active")
        for claim, _, _ in self.bounded(self.restricted(q, Claim.id)):
            self.add(
                "memory",
                claim.id,
                " ".join((claim.subject, claim.predicate, claim.value)),
                claim.created_at,
            )

    def work(self):
        q = (
            select(WorkItem)
            .filter_by(owner_id=self.user.id, scope_id=self.scope, epoch=self.user.data_epoch)
            .where(WorkItem.status != "dismissed", WorkItem.updated_at <= self.now)
        )
        for row in self.bounded(self.restricted(q, WorkItem.id), scalar=True):
            if self.b.kinds and row.kind not in self.b.kinds:
                continue
            if row.fields.get("pins") and self.f.work._output(self.db, row)["source_unavailable"]:
                continue
            self.add(row.kind, row.id, row.fields["description"], row.updated_at)

    def reminder(self):
        q = (
            select(Schedule)
            .filter_by(
                owner_id=self.user.id,
                scope_id=self.scope,
                epoch=self.user.data_epoch,
                status="active",
            )
            .where(Schedule.expires_at > self.now, Schedule.updated_at <= self.now)
        )
        scheduler = self.f.private.scheduler
        for row in self.bounded(self.restricted(q, Schedule.id), scalar=True):
            if row.definition and row.definition.get("kind") == "reminder":
                current = scheduler._schedule(self.db, self.user.id, row.id, lock=False)
                if current.definition and current.definition.get("text"):
                    self.add("reminder", row.id, current.definition["text"], row.updated_at)

    def bounded(self, q, scalar=False):
        result = self.db.scalars(q.limit(5001)) if scalar else self.db.execute(q.limit(5001))
        for n, r in enumerate(result):
            if n == 5000 or perf_counter() > self.deadline:
                self.partial = True
                break
            yield r

    def journal(self):
        service = self.f.private.journal
        if (
            not service.available("journal")
            or not service.grant(self.db, self.user, self.scope, "journal")[2].enabled
        ):
            return
        folder = service.folder(self.user, self.scope)
        steps = 0

        def within_budget():
            nonlocal steps
            steps += 1
            return steps <= 2048 and perf_counter() <= self.deadline

        items, dups, invalid = service.catalog(
            self.db, self.user, self.scope, folder, within_budget=within_budget
        )
        if invalid or dups:
            self.partial = True
        for k, row in items.items():
            if not row.reviewed or k in dups:
                continue
            if perf_counter() > self.deadline:
                self.partial = True
                break
            at = int(datetime.combine(row.day, time.min, UTC).timestamp() * 1000)
            if at <= self.now:
                self.add("journal", k, f"{row.day} {row.label} {row.text}", at)

    def position(self, hit):
        # Same total order as the authoritative conversation events endpoint.
        q = (
            select(Event.role, Request.created_at, Request.id)
            .join(Request, (Request.id == Event.request_id) & (Request.owner_id == Event.owner_id))
            .where(Event.conversation_id == str(hit.parent), Event.owner_id == self.user.id)
        )
        role, at, rid = self.db.execute(q.where(Event.id == str(hit.id))).one()
        count = q.with_only_columns(func.count()).where(
            or_(
                Request.created_at < at,
                and_(Request.created_at == at, Request.id < rid),
                and_(Request.id == rid, Event.role == "user", role == "assistant"),
            )
        )
        return self.db.scalar(count)

    def run(self):
        adapters = {
            "chat": self.chat,
            "memory": self.memory,
            "task": self.work,
            "goal": self.work,
            "reminder": self.reminder,
            "journal": self.journal,
        }
        adapters.update({k: lambda fn=v: fn(self) for k, v in self.f.search_sources.items()})
        selected = ["chat"] if self.b.recent else self.b.kinds or adapters
        for source in dict.fromkeys(adapters[k] for k in selected if k in adapters):
            if perf_counter() > self.deadline:
                self.partial = True
                break
            try:
                source()
            except (ServiceError, ValueError, OSError):
                self.partial = True
        # Rank within each kind first. The cursor addresses eight-row groups,
        # including sparse kinds so overflow from different kinds never drops a hit.
        lines = sorted(
            (i // 8, *row, kind)
            for kind, rows in self.matches.items()
            for i, row in enumerate(sorted(rows))
        )
        offset = self.b.cursor
        items = []
        limit = 5 if self.b.recent else self.b.size
        for group, _, rev, key, parent, content, pos, kind in lines[offset:]:
            if items and (group != lines[offset][0] or len(items) >= limit):
                break
            snippet, a, z = excerpt(content, pos, len(self.q))
            items.append(
                Hit(
                    scope_id=self.scope,
                    space=self.space,
                    id=key,
                    parent=parent,
                    kind=kind,
                    snippet=snippet,
                    start=a,
                    end=z,
                    at=-rev,
                )
            )
        cursor = offset + len(items)
        position = (
            self.position(items[0])
            if self.key and items and items[0].kind == "chat" and items[0].parent
            else None
        )
        return Found(
            items=items,
            partial=self.partial or cursor >= 10000 and cursor < len(lines),
            cursor=cursor if cursor < len(lines) and cursor < 10000 else None,
            event_offset=position,
        )


def finder_routes(api, f, auth):
    @api.post("/v1/me/search", response_model=Found)
    def search(body: Find, principal=auth):
        with f.locked(principal, str(body.scope_id)) as (db, u):
            return Scan(f, db, u, body).run()
