"""A promise refers back to an answer. Its fulfillment needs independent evidence."""

import re
from datetime import datetime, time, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryRecord as Row
from ada.models import Request, RetrievalTrace, User, now_ms
from ada.records import OwnPromise, Records, Ref, Reversal
from ada.said_by import typed_turn
from ada.schedule_models import (
    Schedule,
    ScheduleConsent,
    ScheduleInboxItem,
    ScheduleOccurrence,
    ScheduleReceipt,
)
from ada.schedule_time import zone
from ada.time_sense import local

FEATURE = "own_promises"
KIND = "own_promise"
PROMISE = re.compile(
    r"^I(?:['’]ll| will| promise to| am going to) (?:also )?(?P<what>(?:remind|notify|alert|ping|follow up|circle back|check in|ask|revisit|review|test|check|study|research|read|look into|call|send|email|text|buy|book|delete|schedule|upload|set|start|return to|prepare|write|bring up|track|finish|update|share|cancel|play|order|pay|post|deliver|find)\b[^.!?;\n]{0,230})[.!]?$",
    re.I,
)
EXCLUDE = re.compile(
    r'[\x60"“”‘<>?]|\b(?:unless|if|maybe|perhaps|hypothetical|example|might|could|would|quote|pretend|fiction|joke|suppose|instead|never|not|but|said|says|imagine|can.t|won.t|according to|provided|assuming|once you|when you)\b',
    re.I,
)


def detect(text):
    if not text or len(text) > 16000 or "~~~" in text:
        return
    if re.search(
        r'["“”‘\x60<>]|^\s*(?:for example|example|quote|suppose|imagine|draft|hypothetical|write this|say)\b',
        text,
        re.I | re.M,
    ):
        return
    for match in re.finditer(r"[^.!?\n]+[.!?\n]?", text):
        span = match[0].strip()
        hit = PROMISE.fullmatch(span)
        if not hit or EXCLUDE.search(span):
            continue
        raw = hit["what"].lower()
        if re.match(r"(remind you|set (?:a |the )?reminder|schedule a reminder)\b", raw):
            kind = "reminder"
        elif re.match(r"(?:test|check|review) (?:my |the |your )?(?:memory|recall)\b", raw):
            kind = "memory_test"
        elif re.match(r"(?:study|research|read|look into)\b", raw):
            kind = "study"
        elif re.match(
            r"(?:follow up|check in|circle back|ask you|revisit|return to|bring up)\b", raw
        ):
            kind = "followup"
        else:
            kind = "unsupported"
        start = match.start() + match[0].index(span)
        yield start, start + len(span), kind


def due(text, stamp, name):
    match = re.search(r"\bin (\d{1,3}) (minute|hour|day)s?\b", text, re.I)
    if match:
        return (
            stamp + int(match[1]) * dict(minute=60000, hour=3600000, day=86400000)[match[2].lower()]
        )
    if not name:
        return
    day = local(stamp, zone(name))
    match = re.search(r"\b(today|tomorrow|tonight)\b", text, re.I)
    if match:
        offset = 2 if match[1].lower() == "tomorrow" else 1
        return (
            int(
                datetime.combine(
                    day.date() + timedelta(days=offset), time(), day.tzinfo
                ).timestamp()
                * 1000
            )
            - 1
        )


class Action(FeatureWrite):
    scope_id: UUID
    stamp: UUID
    action: Literal["accept", "withdraw"]
    target: UUID | None = None


class Opening(FeatureWrite):
    scope_id: UUID


class View(BaseModel):
    id: UUID
    stamp: UUID
    request: UUID
    quote: str
    capability: str
    state: str
    created: int
    deadline: int | None
    schedule: UUID | None
    proof: UUID | None
    reason: str
    can_accept: bool
    can_withdraw: bool


class ListResult(BaseModel):
    scope_id: UUID
    items: list[View]


class Correction(BaseModel):
    notice: str = ""


def has(state, key):
    return any(x.feature == key and x.effective for x in state.features)


def scheduled(s, row, p):
    db = s.db
    schedule = db.get(Schedule, (s.user.id, row.anchor))
    confirmation = db.get(ScheduleReceipt, (s.user.id, p.receipt))
    if not (
        schedule
        and confirmation
        and schedule.scope_id == s.scope
        and schedule.epoch == s.user.data_epoch
        and schedule.status not in ("quarantined", "deleted")
        and confirmation.result.get("schedule_id") == schedule.id
        and confirmation.result["action"] == "confirm"
    ):
        return "changed", None
    issued = confirmation.result.get("generation")
    # The scheduler fences writers by incrementing the generation on expiry, too.
    if (
        schedule.status == "completed"
        and schedule.reason == "expired"
        and issued == schedule.generation - 1
    ):
        return "missed", None
    if issued != schedule.generation:
        return "changed", None
    delivered = db.scalar(
        select(ScheduleInboxItem)
        .join(
            ScheduleOccurrence,
            (ScheduleOccurrence.id == ScheduleInboxItem.occurrence_id)
            & (ScheduleOccurrence.owner_id == s.user.id),
        )
        .filter(
            ScheduleOccurrence.schedule_id == schedule.id,
            ScheduleOccurrence.generation == schedule.generation,
            ScheduleOccurrence.status == "delivered",
            ScheduleOccurrence.item_id == ScheduleInboxItem.id,
            ScheduleInboxItem.owner_id == s.user.id,
            ScheduleInboxItem.epoch == s.user.data_epoch,
            ScheduleInboxItem.scope_id == s.scope,
            ScheduleInboxItem.kind == "reminder",
            ScheduleInboxItem.schedule_id == schedule.id,
            ScheduleInboxItem.created_at <= s.instant,
        )
    )
    if delivered:
        return "completed", delivered.id
    consent = db.get(ScheduleConsent, s.user.id)
    if (
        not consent
        or not consent.enabled
        or consent.revision != schedule.consent_revision
        or schedule.status == "paused"
    ):
        return "changed", None
    return ("missed" if schedule.missed or schedule.status == "completed" else "planned"), None


def test_result(s, p):
    from ada.recall_trial import resolve

    try:
        resolve(s, p.target)
    except ServiceError:
        return "changed", None
    for result in s.db.scalars(
        s._rows("memory_result").where(
            Row.group_id == p.target,
            Row.created_at >= p.event_at,
            Row.created_at <= s.instant,
            Row.quarantined.is_(False),
        )
    ):
        try:
            s.open(result)
        except ServiceError:
            continue
        return "completed", result.id
    return "accepted", None


class Commitments:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms
        self.links = {"memory_test": test_result}

    def enroll(self, db, conversation, plan):
        if not plan["enabled"] or plan.get("time_mode") != "current":
            return
        try:
            state = self.f.require(
                db,
                db.get(User, conversation.owner_id),
                conversation.scope_id,
                FEATURE,
                background=True,
            )
            plan["commitment_revision"] = state.revision
        except ServiceError:
            return

    def capture(self, db, request):
        if self.f.readings.enabled:
            return
        try:
            with db.begin_nested():
                trace = db.get(RetrievalTrace, (request.owner_id, request.id))
                if (
                    not trace
                    or "commitment_revision" not in trace.plan
                    or trace.plan.get("no_derivation")
                ):
                    return
                user = db.get(User, request.owner_id)
                state = self.f.require(
                    db,
                    user,
                    trace.scope_id,
                    FEATURE,
                    revision=trace.plan["commitment_revision"],
                    background=True,
                )
                clock = self.f.time.get(db, user, state.home_id)[2]
                s = Records(self.f.history, db, user, trace.scope_id)
                for start, end, kind in detect(request.response):
                    anchor = s.address(KIND, [request.id, request.attempt, start])
                    if s.find(KIND, anchor):
                        continue
                    s.save(
                        KIND,
                        OwnPromise(
                            start=start,
                            end=end,
                            capability=kind,
                            deadline=due(
                                request.response[start:end],
                                request.finished_at,
                                clock.zone if clock else None,
                            ),
                            event_at=request.finished_at,
                            sources=[Ref(kind="request", id=request.id, revision=request.attempt)],
                        ),
                        anchor=anchor,
                    )
        except (SQLAlchemyError, ValueError, TypeError, KeyError, ServiceError):
            # Optional observations cannot undo a completed reply.
            return

    def item(self, s, state, row):
        require(row.kind == KIND and not row.quarantined, 404, "commitment_unavailable")
        p = s.open(row)
        require(p.status != "withdrawn", 404, "commitment_unavailable")
        rid = p.sources[0].id
        origin = s.db.get(Request, (s.user.id, rid))
        text = origin.response[p.start : p.end]
        status = p.status
        proof = None
        reason = "No reminder or alert has been scheduled."
        can = False
        if p.capability == "reminder":
            can = status == "said"
            if p.receipt:
                status, proof = scheduled(s, row, p)
                reason = {
                    "completed": "Delivered to the ADA inbox.",
                    "missed": "No delivery before expiry.",
                    "changed": "Schedule changed or disabled.",
                    "planned": "Scheduled in the ADA inbox. Delivery pending.",
                }[status]
            elif status == "accepted":
                reason = "Waiting for your separate schedule confirmation."
        elif p.capability in self.links and has(
            state, {"study": "self_study", "followup": "followups"}.get(p.capability, p.capability)
        ):
            if p.target:
                status, proof = self.links[p.capability](s, p)
                reason = (
                    "A linked result is available." if proof else "Waiting for a verified result."
                )
            else:
                can = True
                reason = "Choose an approved item before I can do this."
        else:
            status = "unsupported"
            reason = "I offered an action I cannot carry out here. Nothing was scheduled or sent."
        if (
            status not in ("completed", "unsupported", "changed")
            and p.deadline
            and p.deadline < s.instant
        ):
            status, reason = "missed", "The stated time passed without a verified outcome."
            can = False
        reminder = s.db.get(Schedule, (s.user.id, row.anchor)) if p.receipt else None
        pending = (
            reminder
            and reminder.epoch == s.user.data_epoch
            and reminder.scope_id == s.scope
            and reminder.status in ("paused", "active")
        )
        if pending:
            reason += " Cancel the reminder before retiring this offer."
        return View(
            id=row.id,
            stamp=s.address(KIND, [row.id, row.revision, status, proof]),
            request=rid,
            quote=text,
            capability=p.capability,
            created=origin.finished_at,
            deadline=p.deadline,
            schedule=row.anchor if p.capability == "reminder" and p.status != "said" else None,
            proof=proof,
            state=status,
            reason=reason,
            can_accept=can,
            can_withdraw=not pending,
        )

    def entries(self, s, state):
        for row in s.db.scalars(
            s._rows(KIND).filter_by(quarantined=False).order_by(Row.created_at.desc(), Row.id)
        ):
            try:
                yield self.item(s, state, row)
            except ServiceError as e:
                if e.status not in (404, 409, 410):
                    raise

    def apply(self, s, state, key, body):
        op = body.operation_id
        bind = fingerprint(s.user, s.scope + "/" + key, body)
        if old := s.find("memory_receipt", op):
            require(s.open(old).binding == bind)
            return
        row = s.by_id(key)
        item = self.item(s, state, row)
        require(item.stamp == body.stamp)
        p = s.open(row)
        if body.action == "withdraw":
            require(item.can_withdraw, 409, "cancel_reminder_first")
            changes = dict(status="withdrawn")
        else:
            require(item.can_accept)
            changes = dict(status="accepted", event_at=s.instant)
            if item.capability == "study":
                from ada.study_desk import PLAN, files

                require(body.target)
                plan = s.by_id(body.target)
                require(plan.kind == PLAN)
                study = s.open(plan)
                require(not study.paused and study.stage not in ("invalid", "finished"))
                files(s, study)
                changes.update(target=plan.id)
            elif item.capability == "followup":
                from ada.followups import target

                require(body.target)
                changes.update(target=target(s, body.target))
            elif item.capability == "memory_test":
                from ada.recall_trial import resolve

                require(body.target)
                resolve(s, str(body.target))
                changes.update(target=str(body.target))
            else:
                require(item.capability == "reminder" and not body.target)
        s.save(KIND, p.model_copy(update=changes), anchor=row.anchor, expected=row.revision)
        s.save("memory_receipt", Reversal(binding=bind), anchor=op)

    def fence(self, db, user, scope, definition, approval):
        state = self.f.require(db, user, scope, FEATURE)
        s = Records(self.f.history, db, user, scope, instant=self.clock())
        row = s.by_id(approval.commitment)
        item = self.item(s, state, row)
        require(
            item.state == "accepted"
            and item.schedule == approval.schedule_id
            and not approval.request_id
            and approval.expected_generation == 0
            and definition.frequency == "once",
            409,
            "commitment_changed",
        )

    def link(self, db, user, scope, approval, op):
        s = Records(self.f.history, db, user, scope)
        row = s.by_id(approval.commitment)
        p = s.open(row)
        require(row.kind == KIND and p.status == "accepted" and not p.receipt)
        s.save(
            KIND,
            p.model_copy(update=dict(status="planned", receipt=op)),
            anchor=row.anchor,
            expected=row.revision,
        )

    def opening(self, s, state, rid, op):
        f = self.f
        req = s.db.get(Request, (s.user.id, rid))
        if not f.initiative._eligible(s.db, s.user, req, s.scope, s.instant) or not typed_turn(
            f, s.db, s.user, req
        ):
            return Correction()
        for item in self.entries(s, state):
            if item.state not in ("unsupported", "missed", "changed"):
                continue
            row = s.by_id(item.id)
            data = s.open(row)
            if data.corrected:
                continue
            token = f.initiative.reserve(
                s.db,
                s.user,
                req,
                s.scope,
                "correction",
                row.anchor,
                op,
                related=[] if str(item.request) == rid else data.sources,
            )
            if token and f.initiative.authorize(
                s.db, s.user, req, s.scope, "correction", token, op
            ):
                s.save(
                    KIND,
                    data.model_copy(update=dict(corrected=True)),
                    anchor=row.anchor,
                    expected=row.revision,
                )
                return Correction(notice=item.reason)
            break
        return Correction()


def commitment_routes(api, f, auth):
    c = f.commitments = Commitments(f)

    @api.get("/v1/me/commitments", response_model=ListResult)
    def list_commitments(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, FEATURE)
            s = Records(f.history, db, user, sid, instant=c.clock())
            return ListResult(scope_id=sid, items=list(c.entries(s, state)))

    @api.post("/v1/me/commitments/{identity}/actions", response_model=ListResult)
    def decide_commitment(identity: UUID, body: Action, principal=auth):
        sid = str(body.scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, FEATURE, revision=body.expected_revision)
            require(body.epoch == state.epoch)
            s = Records(f.history, db, user, sid, instant=c.clock())
            c.apply(s, state, str(identity), body)
            return ListResult(scope_id=sid, items=list(c.entries(s, state)))

    @api.post("/v1/requests/{request_id}/commitment-correction", response_model=Correction)
    def offer_correction(request_id: UUID, body: Opening, principal=auth):
        sid = str(body.scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, FEATURE, revision=body.expected_revision)
            require(body.epoch == state.epoch)
            return c.opening(
                Records(f.history, db, user, sid), state, str(request_id), str(body.operation_id)
            )
