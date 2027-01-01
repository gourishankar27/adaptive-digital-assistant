"""An owner-wide, durable quiet inbox with at-most-once delivery."""

from typing import Literal, get_args
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from ada.coaching import tomorrow
from ada.connected import actor
from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.modes import Expected, Modes, Panel, compare, conflict, quiet
from ada.proposals import fingerprint
from ada.schedule_contracts import ScheduleDefinition
from ada.schedule_models import Schedule, ScheduleInboxItem, ScheduleOccurrence
from ada.schedule_time import allowed
from ada.work_contracts import WorkInput
from ada.work_models import WorkItem

Topic = Literal[
    "reminder",
    "work",
    "goal",
    "promise",
    "bedtime",
    "people",
    "quiz",
    "music",
    "place",
    "recap",
    "future",
]
Channel = Literal["notice", "speech"]
DAY = 86400000


class TopicAction(Expected):
    operation_id: UUID
    topic: Topic
    action: Literal["stop", "today", "resume"]


class Claim(Expected):
    operation_id: UUID
    channel: Channel


class Delivery(Claim):
    item_id: UUID
    lease_id: UUID


class Result(WorkInput):
    state: Literal["claimed", "held", "authorized"]
    lease_id: UUID | None = None
    item_id: UUID | None = None
    expires_at: int = 0


class Entry(WorkInput):
    id: UUID
    topic: Topic
    priority: int
    reason: Literal["requested_time", "changed"]
    state: Literal["waiting", "delivered"]
    expires_at: int


class Inbox(WorkInput):
    items: list[Entry]
    holds: dict[str, int]
    revision: int
    epoch: int
    scope_id: UUID


def holds(cfg, now):
    return {k: v for k, v in cfg.get("holds", {}).items() if v == -1 or v > now}


def expired():
    raise ServiceError(410, "outreach_expired")


class Outreach(Modes):
    def __init__(self, scheduler, settings):
        super().__init__(scheduler, settings)
        self.sources = {}
        self.initiative = None
        self.reader = self.capacity = None  # Set where a model may look for a promise.
        self.future = lambda db, user, scope, now: {}

    def pause(self, db, u, row, cfg, cause):
        if not cfg["paused"]:
            cfg.update(paused=True, cause=cause, since=self.clock(), op=None)
            fault_id = str(uuid5(UUID(row.id), "diagnostic"))
            old = db.get(HistoryRecord, (u.id, fault_id))
            event = {"reason": cause, "time": self.clock()}
            if old:
                if old.kind != "outreach_fault":
                    conflict()
                self.history.replace(db, u, row.scope_id, old, event, reconfirm=True)
            else:
                self.history.add(
                    db, u, row.scope_id, fault_id, "outreach_fault", event, group=row.id
                )
            self.history.replace(db, u, row.scope_id, row, cfg)
            self.live = {k: v for k, v in self.live.items() if k[0] != u.id}

    def topic(self, owner, scope, p, body):
        with self.authority(owner, scope, p) as (db, u, key, row, cfg):
            if not row or row.quarantined:
                conflict()
            op = str(body.operation_id)
            prior = db.get(HistoryRecord, (owner, op))
            binding = fingerprint([owner, scope, actor(p), body.model_dump(mode="json")])
            if prior:
                if (
                    prior.kind != "topic_receipt"
                    or prior.scope_id != scope
                    or prior.quarantined
                    or cfg.get("op") != op
                    or self.history.read(db, u, scope, prior)["binding"] != binding
                ):
                    conflict()
            else:
                compare(u, row.revision, body)
                now = self.clock()
                h = holds(cfg, now)
                if body.action == "stop":
                    h[body.topic] = -1
                elif body.action == "today":
                    if h.get(body.topic) != -1:
                        h[body.topic] = max(h.get(body.topic, 0), tomorrow(now, cfg["zone"]))
                else:
                    h.pop(body.topic, None)
                    cfg.setdefault("resumed", {})[body.topic] = now
                cfg.update(holds=h, op=op)
                self.history.replace(db, u, row.scope_id, row, cfg)
                self.history.add(db, u, scope, op, "topic_receipt", {"binding": binding}, group=key)
            return self.panel(u, scope, p, row.revision, cfg)

    def offer(self, owner, scope, p, topic, reference, start, expiry, *, priority=1):
        """Only trusted adapters call this after an observed change, never model output."""
        with self.authority(owner, scope, p) as (db, u, key, m, cfg):
            if not cfg["enabled"] or cfg["paused"]:
                return
            now = self.clock()
            if not (
                topic in get_args(Topic)
                and isinstance(reference, UUID)
                and now - DAY < start <= now < expiry <= start + DAY
                and 1 <= priority <= 3
            ):
                raise ServiceError(422, "outreach_invalid")
            self._add(db, u, scope, m, cfg, topic, str(reference), start, expiry, priority, False)

    def _add(self, db, u, scope, m, cfg, topic, ref, start, end, priority, schedule):
        identifier = str(uuid5(UUID(scope), f"outreach:{u.data_epoch}:{topic}:{ref}"))
        previous = db.get(HistoryRecord, (u.id, identifier))
        if previous:
            if previous.kind != "outreach_item" or previous.scope_id != scope:
                conflict()
            if (
                not schedule
                and not previous.quarantined
                and 0 <= self.clock() - previous.created_at < 10000
            ):
                data = self.history.read(db, u, scope, previous)
                data["duplicates"] = data.get("duplicates", 0) + 1
                self.history.replace(db, u, scope, previous, data)
                if data["duplicates"] >= 2:
                    self.pause(db, u, m, cfg, "duplicate")
            return
        self.history.add(
            db,
            u,
            scope,
            identifier,
            "outreach_item",
            dict(
                topic=topic,
                ref=ref,
                at=start,
                expiry=end,
                priority=priority,
                sensitive=True,
                reason="requested_time" if schedule else "changed",
                state="waiting",
            ),
            at=self.clock(),
        )

    def scheduled(self, db, u, scope, now):
        if not self.settings.scheduler_enabled:
            return {}
        S = ScheduleInboxItem
        rows = db.scalars(
            select(S)
            .where(
                S.owner_id == u.id,
                S.scope_id == scope,
                S.epoch == u.data_epoch,
                S.kind == "reminder",
                S.status == "unread",
                S.available_at <= now,
                S.available_at > now - DAY,
                S.expires_at > now,
            )
            .order_by(S.available_at.desc(), S.id)
            .limit(32)
        )
        active = {}
        for item in rows:
            parent = db.get(Schedule, (u.id, item.schedule_id))
            occurrence = db.get(ScheduleOccurrence, (u.id, item.occurrence_id))
            if (
                not parent
                or parent.scope_id != scope
                or parent.status not in ("completed", "active")
                or not occurrence
                or occurrence.generation != parent.generation
                or self.scheduler._authority(db, u, parent)
                or not allowed(ScheduleDefinition(**parent.definition), now)
            ):
                continue
            work = db.scalar(
                select(WorkItem).where(
                    WorkItem.owner_id == u.id,
                    WorkItem.scope_id == scope,
                    WorkItem.epoch == u.data_epoch,
                    WorkItem.schedule_id == parent.id,
                )
            )
            topic = "reminder"
            if work:
                if work.status != "planned":
                    continue
                topic = "goal" if work.kind == "goal" else "promise"
            active[item.id] = (item, topic)
        return active

    def records(self, db, u, scope, m, cfg, now):
        if not cfg["enabled"]:
            return []
        active = self.scheduled(db, u, scope, now)
        for ref, (item, topic) in active.items():
            if item.available_at >= cfg["since"]:
                self._add(
                    db,
                    u,
                    scope,
                    m,
                    cfg,
                    topic,
                    ref,
                    item.available_at,
                    min(item.expires_at, item.available_at + DAY),
                    2,
                    True,
                )
        future = self.future(db, u, scope, now)
        for ref, due in future.items():
            if due >= cfg["since"]:
                self._add(db, u, scope, m, cfg, "future", ref, due, due + DAY, 1, True)
        H = HistoryRecord
        rows = db.scalars(
            select(H)
            .where(
                H.owner_id == u.id,
                H.scope_id == scope,
                H.epoch == u.data_epoch,
                H.kind == "outreach_item",
                H.quarantined.is_(False),
                H.created_at > now - DAY,
                H.created_at <= now,
            )
            .order_by(H.created_at.desc(), H.id)
        )
        result = []
        for row, v in self.history.read_many(db, u, scope, rows):
            if not v["at"] <= now < v["expiry"]:
                continue
            if v["topic"] == "future":
                if v["ref"] not in future:
                    continue
            elif v["reason"] == "requested_time" and (
                v["ref"] not in active or active[v["ref"]][1] != v["topic"]
            ):
                continue
            if v["topic"] in self.sources and not self.sources[v["topic"]](db, u, scope, v, now):
                continue
            result.append((row, v))
        return result

    def inbox(self, owner, scope, p):
        with self.authority(owner, scope, p) as (db, u, key, m, cfg):
            now = self.clock()
            items = [
                Entry(
                    id=row.id,
                    topic=v["topic"],
                    reason=v["reason"],
                    priority=v["priority"],
                    state=v["state"],
                    expires_at=v["expiry"],
                )
                for row, v in self.records(db, u, scope, m, cfg, now)[:100]
            ]
            return Inbox(
                items=items,
                scope_id=scope,
                epoch=u.data_epoch,
                revision=m.revision if m else 0,
                holds=holds(cfg, now),
            )

    def eligible(self, u, scope, p, m, cfg, channel, v, now):
        if (
            not cfg["enabled"]
            or cfg["paused"]
            or quiet(cfg, now)
            or v["state"] != "waiting"
            or v["at"] < max(cfg["since"], cfg.get("resumed", {}).get(v["topic"], 0))
            or v["topic"] in holds(cfg, now)
        ):
            return False
        panel = self.panel(u, scope, p, m.revision, cfg)
        if panel.focus_until and not (
            self.settings.outreach_focus
            and panel.focus_due
            and channel == "notice"
            and v["topic"] == "reminder"
            and v["reason"] == "requested_time"
        ):
            return False
        if channel == "speech":
            return v["topic"] != "future" and panel.speech_allowed
        if (
            not self.settings.outreach_notifications
            or not cfg["notices"]
            or any(
                k[0] == u.id and (a.focus or a.call or a.guests) for k, (_, a) in self.live.items()
            )
        ):
            return False
        if panel.effective == "work":
            return v["topic"] == "work"
        if panel.effective == "public":
            return v["reason"] == "requested_time" or (
                panel.selected == "public" and v["topic"] == "place" and v["priority"] >= 2
            )
        return panel.effective == "home"

    def dispatch(self, owner, scope, p, body, *, extra=None):
        final = isinstance(body, Delivery)
        held = Result(state="held")
        with self.authority(owner, scope, p) as (db, u, key, m, cfg):
            compare(u, m.revision if m else 0, body)
            if not m or not cfg["enabled"] or cfg["paused"]:
                return held
            now = self.clock()
            op = str(body.operation_id)
            binding = fingerprint(
                [
                    owner,
                    scope,
                    actor(p),
                    {
                        k: getattr(body, k)
                        for k in ("channel", "expected_epoch", "expected_revision")
                    },
                    *([extra.binding] if extra else []),
                ]
            )
            receipt = db.get(HistoryRecord, (owner, op))
            if receipt:
                if (
                    receipt.kind != "outreach_claim"
                    or receipt.scope_id != scope
                    or receipt.quarantined
                ):
                    conflict()
                old = self.history.read(db, u, scope, receipt)
                if old["binding"] != binding:
                    conflict()
                if old["used"] or not receipt.created_at <= now < old["until"]:
                    expired()
            elif final:
                conflict()
            guard_id = str(uuid5(UUID(key), "delivery"))
            guard = db.get(HistoryRecord, (owner, guard_id))
            if guard and guard.kind != "outreach_guard":
                conflict()
            g = (
                self.history.read(db, u, guard.scope_id, guard)
                if guard and not guard.quarantined
                else {}
            )
            if guard and guard.quarantined:
                g = {}
            lease = g.get("lease", {})
            recent = [at for at in g.get("recent", []) if at > now - 600000]
            if receipt:
                if lease.get("op") != op:
                    expired()
                if final and (
                    lease["id"] != str(body.item_id) or lease["lease"] != str(body.lease_id)
                ):
                    conflict()
            elif now < lease.get("until", 0):
                return held
            available = self.records(db, u, scope, m, cfg, now)
            paused = self.initiative and self.initiative.paused(db, u, scope)
            eligible = [
                (r, v)
                for r, v in available
                if (not receipt or r.id == lease["id"])
                and (not paused or (v["topic"] == "reminder" and v["reason"] == "requested_time"))
                and self.eligible(u, scope, p, m, cfg, body.channel, v, now)
            ]
            if extra:
                if not eligible and not paused:
                    eligible = extra.candidates(db, u, m, cfg, now, lease if receipt else None)
                else:
                    eligible = []
            if not eligible:
                if final:
                    self.history.replace(db, u, scope, receipt, old | {"used": True})
                return held
            if len(recent) >= 4 or any(at > now for at in recent):
                self.pause(db, u, m, cfg, "burst")
                return held
            row, v = max(eligible, key=lambda pair: (pair[1]["priority"], pair[1]["at"]))
            if not receipt:
                lease = dict(
                    op=op, id=row.id, lease=str(uuid4()), until=min(v["expiry"], now + 5000)
                )
                if extra:
                    lease["ticket"] = v["stamp"]
                self.history.add(
                    db,
                    u,
                    scope,
                    op,
                    "outreach_claim",
                    dict(binding=binding, until=lease["until"], used=False),
                    group=key,
                    at=now,
                )
            if final:
                self.history.replace(db, u, scope, receipt, old | {"used": True})
                if extra:
                    extra.delivered(db, u, row, v, now)
                else:
                    self.history.replace(db, u, scope, row, v | {"state": "delivered"})
                recent.append(now)
            if not receipt or final:
                update = dict(lease={} if final else lease, recent=recent)
                if guard:
                    self.history.replace(db, u, guard.scope_id, guard, update, reconfirm=True)
                else:
                    self.history.add(db, u, scope, guard_id, "outreach_guard", update, group=key)
            return Result(
                state="authorized" if final else "claimed",
                lease_id=lease["lease"],
                item_id=row.id,
                expires_at=v["expiry"] if final else lease["until"],
            )


def outreach_router(service, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/outreach",
        tags=["outreach"],
        responses=errors(401, 404, 409, 410, 422, 429, 503),
    )

    @r.get("/inbox", response_model=Inbox)
    def outreach_inbox(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return service.inbox(owner, str(scope_id), request.scope["ada.principal"])

    @r.post("/topic", response_model=Panel)
    def topic_control(
        scope_id: UUID, request: Request, body: TopicAction, owner: str = Depends(current_user)
    ):
        return service.topic(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/claim", response_model=Result)
    def claim_outreach(
        scope_id: UUID, request: Request, body: Claim, owner: str = Depends(current_user)
    ):
        return service.dispatch(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/deliver", response_model=Result)
    def deliver_outreach(
        scope_id: UUID, request: Request, body: Delivery, owner: str = Depends(current_user)
    ):
        return service.dispatch(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
