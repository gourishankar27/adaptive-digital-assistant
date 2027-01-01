"""Owner-scoped projections. Presentation choices never resolve a source."""

import time as monotonic_time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid5

from fastapi import Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from ada.curiosity_models import CuriosityQuestion
from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.history import canonical
from ada.models import Conversation, Request, User
from ada.proposal_models import MemoryProposal
from ada.records import DAY, DecisionReceipt, MoveState, Records, Ref, policy
from ada.schedule_contracts import ScheduleInboxAction, ScheduleReceiptOutput
from ada.schedule_models import Schedule, ScheduleInboxItem, ScheduleOccurrence
from ada.schedule_time import zone
from ada.study import card, passage, rows
from ada.time_sense import local
from ada.work_models import WorkItem


class MoveRow(BaseModel):
    id: UUID
    source: str
    target: UUID
    stamp: str
    text: str
    bucket: str
    due: int | None
    suggestion: bool
    deferrals: int


class Moves(BaseModel):
    scope_id: UUID
    epoch: int
    revision: int
    timezone: str
    items: list[MoveRow]
    counts: dict[str, int]
    total: int
    cursor: int | None
    partial: list[str]
    disabled: list[str]


class MoveChoice(FeatureWrite):
    scope_id: UUID
    stamp: str = Field(pattern=r"^[0-9a-f]{32}$")
    action: Literal["tomorrow", "week", "dismiss"]


class ReviewedReminder(FeatureWrite):
    scope_id: UUID
    stamp: str = Field(pattern=r"^[0-9a-f]{32}$")
    confirm: Literal[True]


class MoveResult(BaseModel):
    revision: int


@dataclass(slots=True)
class Target:
    source: str
    target: str
    revision: object
    text: str
    due: int | None = None
    suggestion: bool = False
    parent: Ref | None = None
    priority: int = 1
    # A linked item, e.g. a reminder for a goal, represents the same decision.
    linked: str | None = None
    group: str | None = None


def digest(*values):
    return sha256(canonical(values)).hexdigest()[:32]


def current_inbox(scheduler, db, user, scope, now):
    items = (
        select(ScheduleInboxItem, Schedule, ScheduleOccurrence)
        .join(
            Schedule,
            (Schedule.id == ScheduleInboxItem.schedule_id) & (Schedule.owner_id == user.id),
        )
        .join(
            ScheduleOccurrence,
            (ScheduleOccurrence.id == ScheduleInboxItem.occurrence_id)
            & (ScheduleOccurrence.owner_id == user.id)
            & (ScheduleOccurrence.schedule_id == Schedule.id),
        )
        .where(
            ScheduleInboxItem.owner_id == user.id,
            ScheduleInboxItem.scope_id == scope,
            ScheduleInboxItem.epoch == user.data_epoch,
            ScheduleInboxItem.status == "unread",
            ScheduleInboxItem.expires_at > now,
            ScheduleInboxItem.available_at <= now,
            Schedule.scope_id == scope,
            Schedule.epoch == user.data_epoch,
            Schedule.generation == ScheduleOccurrence.generation,
            ScheduleOccurrence.status == "delivered",
        )
    )
    for item, schedule, occ in db.execute(items):
        info = scheduler._inbox_output(db, item)
        if info["state"] == "unread" and info["text"]:
            rev = (
                schedule.generation,
                schedule.updated_at,
                occ.id,
                item.available_at,
                item.expires_at,
            )
            yield Target(
                "reminder",
                item.id,
                rev,
                info["text"],
                item.available_at,
                priority=0,
                linked=schedule.id,
            )


class Board:
    def __init__(self, f, db, user, scope, expected=None):
        self.f, self.db, self.user, self.scope = f, db, user, scope
        self.state = f.require(db, user, scope, "moves", revision=expected)
        self.enabled = {r.feature for r in self.state.features if r.effective}
        self.now = f.time.now()
        self.store = Records(f.history, db, user, scope, instant=self.now)
        clock = (
            f.time.get(db, user, self.state.home_id)[2] if "time_sense" in self.enabled else None
        )
        self.name = clock.zone if clock and clock.zone else "UTC"
        self.tz = zone(self.name)
        self.day = local(self.now, self.tz).date()
        self.partial = []
        self.disabled = []
        self.linked = set()
        self.questions = set()

    def reminder(self):
        yield from current_inbox(self.f.private.scheduler, self.db, self.user, self.scope, self.now)

    def work(self):
        q = (
            # These are read-only projections. Avoid constructing and tracking an
            # ORM entity per task while retaining the full pinned-source guard.
            select(WorkItem.__table__)
            .filter_by(owner_id=self.user.id, scope_id=self.scope, epoch=self.user.data_epoch)
            .where(
                WorkItem.status.in_(("planned", "deferred", "unknown")),
                WorkItem.updated_at <= self.now,
            )
        )
        for w in self.db.execute(q):
            goal = w.kind == "goal"
            if w.question_id:
                self.questions.add(w.question_id)
            if (
                goal and w.due_at is None and w.updated_at > self.now - 14 * DAY
            ) or w.schedule_id in self.linked:
                continue
            if w.fields.get("pins") and self.f.work._output(self.db, w)["source_unavailable"]:
                continue
            yield Target(
                "goals" if goal else "work",
                w.id,
                w.revision,
                w.fields["description"],
                w.due_at,
                goal,
                Ref(kind="work", id=w.id, revision=w.revision),
                linked=w.schedule_id,
            )

    def reviews(self):
        q = (
            select(MemoryProposal)
            .filter_by(owner_id=self.user.id, scope_id=self.scope, status="pending")
            .where(MemoryProposal.created_at <= self.now)
        )
        for p in self.db.scalars(q):
            try:
                r = self.f.work.proposals._preview(self.db, p)
            except ServiceError as exc:
                if exc.status in (404, 409, 410):
                    continue
                raise
            conflict = bool(r["conflicts"])
            yield Target(
                "conflict" if conflict else "review",
                p.id,
                r["review_hash"],
                "Check conflicting memories" if conflict else "Review a proposed memory",
                priority=0 if conflict else 1,
            )

    def question(self):
        q = (
            select(CuriosityQuestion)
            .filter_by(owner_id=self.user.id, scope_id=self.scope, epoch=self.user.data_epoch)
            .where(
                CuriosityQuestion.status.in_(("pending", "offered", "deferred", "opened")),
                CuriosityQuestion.available_at <= self.now,
                CuriosityQuestion.expires_at > self.now,
                CuriosityQuestion.id.not_in(
                    select(ScheduleInboxItem.question_id)
                    .filter_by(owner_id=self.user.id, scope_id=self.scope)
                    .where(ScheduleInboxItem.question_id.is_not(None))
                ),
            )
        )
        for question in self.db.scalars(q):
            if question.id in self.questions:
                continue
            label, data = self.f.chat.curiosity._visible(self.db, question)
            if data:
                yield Target(
                    "question",
                    question.id,
                    (label, question.available_at, question.policy_revision),
                    data["text"],
                    None,
                    True,
                    group="possibilities",
                )

    def practice(self):
        s = self.f.study
        if (
            not s.available("study")
            or not s.grant(self.db, self.user, self.scope, "study")[2].enabled
        ):
            self.disabled.append("practice")
            return
        for r, d in rows(s, self.db, self.user, self.scope):
            if not r.quarantined and d["due"] <= self.now:
                p = passage(self.db, self.user, self.scope, r, d, self.now)
                if p:
                    yield Target(
                        "practice", r.id, r.revision, card(r, d, p).question, d["due"], True
                    )

    def failed(self):
        q = (
            select(Request.id, Request.attempt, Conversation.id, Conversation.revision)
            .join(Conversation, Conversation.id == Request.conversation_id)
            .where(
                Request.owner_id == self.user.id,
                Conversation.scope_id == self.scope,
                Conversation.owner_id == self.user.id,
                Request.status == "failed",
                Request.created_at.between(self.now - 14 * DAY, self.now),
                Request.base_revision == Conversation.revision,
            )
            .order_by(Request.created_at.desc(), Request.id)
        )
        for rid, attempt, cid, revision in self.db.execute(q):
            yield Target(
                "failed",
                cid,
                (rid, attempt, revision),
                "Return to an interrupted chat",
                None,
                True,
                Ref(kind="conversation", id=cid, revision=revision),
            )

    def connection(self):
        s = self.f.connected
        # Read local grant expirations only. Never enumerate accounts or check remote tokens.
        if not self.f.settings.connected_enabled:
            self.disabled.append("connection")
            return
        for source in (
            "calendar",
            "calendar_create",
            "calendar_change",
            "calendar_delete",
            "gmail",
        ):
            if not s.available(source):
                continue
            key, r, grant = s.grant(self.db, self.user, self.scope, source)
            if grant.enabled and r:
                expires = s.history.read(self.db, self.user, self.scope, r).get("expires_at")
                if expires and expires <= self.now:
                    yield Target(
                        "connection",
                        key,
                        r.revision,
                        source.replace("_", " ").title() + " access has expired",
                        expires,
                        True,
                    )

    def health(self):
        if "trace" not in self.enabled:
            self.disabled.append("health")
            return
        health = self.f.health
        if monotonic_time.monotonic() >= health._expires:
            return
        for field, minimum, name in (
            ("disk_free_bytes", 2**30, "disk space"),
            ("memory_available_percent", 10, "memory"),
        ):
            value = health._readings.get(field)
            if value is not None and value < minimum:
                yield Target(
                    "health",
                    str(uuid5(UUID(self.scope), field)),
                    health._observed,
                    "Check low " + name,
                    None,
                    True,
                    priority=0,
                )

    def collect(self):
        result = {}
        namespace = UUID(self.scope)
        adapters = {
            "reminder": self.reminder,
            "work": self.work,
            "review": self.reviews,
            "question": self.question,
            "practice": self.practice,
            "failed": self.failed,
            "connection": self.connection,
            "health": self.health,
        }
        adapters.update({k: lambda fn=v: fn(self) for k, v in self.f.move_sources.items()})
        for name, fn in adapters.items():
            try:
                entries = list(fn())
            except (ServiceError, ValueError, KeyError, TypeError, AttributeError):
                self.partial.append(name)
                continue
            for entry in entries:
                if entry.linked:
                    self.linked.add(entry.linked)
                result.setdefault(str(uuid5(namespace, entry.source + "/" + entry.target)), entry)
        return result

    def visible(self):
        targets = self.collect()
        older = {}
        for row, raw in self.f.history.read_many(
            self.db, self.user, self.scope, self.db.scalars(self.store._rows("move_state"))
        ):
            if row.anchor in targets:
                if row.quarantined:
                    self.partial.append(targets.pop(row.anchor).source)
                    continue
                older[row.anchor] = (row.revision, policy("move_state").parse(raw))
        for key, t in targets.items():
            revision, prior = older.get(key, (0, None))
            # Only earlier decisions need a revision comparison before paging.
            stamp = digest(key, t.revision) if prior else None
            if prior and prior.target_stamp != stamp:
                prior = None
            if prior and (prior.dismissed or prior.until > self.now):
                continue
            yield key, t, stamp, revision, prior.count if prior else 0

    @staticmethod
    def stamped(entry):
        key, t, stamp, revision, count = entry
        return key, t, stamp or digest(key, t.revision), revision, count

    def show(self, key, t, stamp, revision, count):
        due = t.due
        bucket = "later"
        if due is not None:
            day = local(due, self.tz).date()
            if due <= self.now:
                bucket = "now"
            elif day == self.day:
                bucket = "today"
            elif day <= self.day + timedelta(days=6 - self.day.weekday()):
                bucket = "week"
        elif t.priority == 0:
            bucket = "now"
        elif not t.suggestion:
            bucket = "today"
        return MoveRow(
            id=key,
            source=t.source,
            target=t.target,
            stamp=digest(stamp, revision, self.name, self.day.isoformat()),
            text=t.text[:1000],
            bucket=t.group or bucket,
            due=due,
            suggestion=t.suggestion,
            deferrals=count,
        )

    def page(self, source, cursor):
        ordered = sorted(
            self.visible(),
            key=lambda e: (
                0 if e[1].due is not None and e[1].due <= self.now else 1,
                e[1].priority,
                e[1].due if e[1].due is not None else 2**63,
                e[0],
            ),
        )
        counts = Counter(e[1].source for e in ordered)
        page = []
        limit = Counter()
        for e in ordered:
            kind = e[1].source
            if source and source != kind:
                continue
            if cursor:
                cursor -= 1
                continue
            if limit[kind] < 3:
                page.append(self.show(*self.stamped(e)))
                limit[kind] += 1
                if len(page) == 12:
                    break
        return Moves(
            scope_id=self.scope,
            revision=self.state.revision,
            epoch=self.state.epoch,
            timezone=self.name,
            counts=counts,
            total=len(ordered),
            partial=sorted(set(self.partial)),
            disabled=self.disabled,
            items=page,
            cursor=None,
        )

    def checked(self, key, stamp):
        for e in self.visible():
            if e[0] == key:
                current = self.stamped(e)
                row = self.show(*current)
                require(stamp == row.stamp)
                return row, current
        raise ServiceError(409, "move_changed")

    def act(self, key, b):
        require(b.epoch == self.user.data_epoch)
        token = fingerprint(self.user, "moves/" + key, b)
        op = str(b.operation_id)
        done = self.store.find("move_receipt", op)
        if done:
            receipt = self.store.open(done)
            require(receipt.binding == token)
            return MoveResult(revision=receipt.revision)
        item, (_, target, stamp, revision, count) = self.checked(key, b.stamp)
        dismiss = b.action == "dismiss"
        require(not dismiss or item.suggestion)
        next_day = self.day + timedelta(days=1 if b.action == "tomorrow" else 7)
        until = int(datetime.combine(next_day, time.min, self.tz).timestamp() * 1000)
        refs = [target.parent] if target.parent else []
        row = self.store.save(
            "move_state",
            MoveState(
                target_stamp=stamp,
                until=0 if dismiss else until,
                count=count if dismiss else count + 1,
                dismissed=dismiss,
                event_at=self.now,
                sources=refs,
            ),
            anchor=key,
            expected=revision,
        )
        self.store.save(
            "move_receipt",
            DecisionReceipt(binding=token, revision=row.revision, sources=refs),
            anchor=op,
        )
        return MoveResult(revision=row.revision)


def move_routes(api, f, auth):
    @api.get("/v1/me/moves", response_model=Moves)
    def moves(
        scope_id: UUID,
        source: str | None = Query(None, pattern="^[a-z_]{1,32}$"),
        cursor: int = Query(0, ge=0, le=100000),
        principal=auth,
    ):
        require(source or cursor == 0, 422, "source_required")
        with f.locked(principal, str(scope_id)) as (db, user):
            board = Board(f, db, user, str(scope_id))
            page = board.page(source, cursor)
            if source and cursor + len(page.items) < page.counts.get(source, 0):
                page.cursor = cursor + len(page.items)
            return page

    @api.get("/v1/me/moves/{move_id}", response_model=MoveRow)
    def open_move(
        move_id: UUID, scope_id: UUID, stamp: str = Query(pattern="^[0-9a-f]{32}$"), principal=auth
    ):
        with f.locked(principal, str(scope_id)) as (db, user):
            return Board(f, db, user, str(scope_id)).checked(str(move_id), stamp)[0]

    @api.post("/v1/me/moves/{move_id}/actions", response_model=MoveResult)
    def act(move_id: UUID, body: MoveChoice, principal=auth):
        with f.locked(principal, str(body.scope_id)) as (db, user):
            return Board(f, db, user, str(body.scope_id), body.expected_revision).act(
                str(move_id), body
            )

    @api.post("/v1/scheduling/inbox/{item_id}/reviewed", response_model=ScheduleReceiptOutput)
    def reviewed(item_id: UUID, body: ReviewedReminder, principal=auth):
        def guard(db, row):
            user = db.get(User, principal.owner)
            require(user.data_epoch == body.epoch and row.scope_id == str(body.scope_id))
            board = Board(f, db, user, row.scope_id, body.expected_revision)
            board.checked(str(uuid5(body.scope_id, "reminder/" + row.id)), body.stamp)

        return f.private.scheduler.inbox_action(
            principal.owner,
            str(item_id),
            ScheduleInboxAction(operation_id=body.operation_id, action="acknowledge"),
            principal,
            guard=guard,
        )
