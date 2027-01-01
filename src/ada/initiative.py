"""A single authority for optional additions to completed ordinary chat turns."""

import re
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import select

from ada.agent_models import AgentRun
from ada.curiosity_models import CuriosityQuestion
from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, lookup, require
from ada.history_models import HistoryRecord
from ada.long_voice import LongVoiceInput
from ada.models import Conversation, Event, Request, RetrievalTrace, now_ms
from ada.records import (
    Decision,
    DecisionReceipt,
    Extra,
    Outcome,
    RaisedItem,
    Records,
    Ref,
    StopTopic,
    protected_value,
)
from ada.voice_models import VoiceInput

# This is a veto on optional delivery. It cannot be used as an action trigger.
WITHHOLD = re.compile(
    r"\b(?:j\s*ust (?:answer|listen)|(?:don['’]?t|do not) (?:ask|suggest|interrupt)|"
    r"(?<!bus )stop|not (?:today|now)|(?:good[ -]?)?bye|good[ -]?night|see you|"
    r"let me vent|(?:need|want) to vent|"
    r"emergency|danger|suicid\w*|hurt myself|panic|grieving|exhausted|leave me alone)\b",
    re.I,
)
PRIORITY = (
    "requested_return",
    "correction",
    "followup",
    "goal",
    "ideas",
    "curiosity",
    "association",
    "other",
)


def quiet_signal(text):
    """Limited to withholding extras. Never alter preferences with a language match."""
    from ada.turn_intent import classify

    if classify(text) in ("listen", "support", "goodbye"):
        return True
    if re.match(r"^\s*(?:>|[‘“\"`]|(?:copied|pasted)(?: message| text)?:)", text, re.I):
        return False
    unquoted = re.sub(r"“[^”]*”|\"[^\"]*\"|‘[^’]*’|(?<!\w)'[^']*'(?!\w)|`[^`]*`", "", text)
    return bool(WITHHOLD.search(unquoted))


@dataclass(frozen=True)
class Candidate:
    producer: str
    topic: str
    available: bool = True


def choose(options):
    eligible = (item for item in options if item.available and item.producer in PRIORITY)
    return min(eligible, key=lambda item: PRIORITY.index(item.producer), default=None)


class DecisionItem(BaseModel):
    id: UUID
    at: int
    producer: str
    outcome: Outcome
    cause: str
    explanation: str | None
    can_stop: bool
    can_resume: bool


class DecisionPage(BaseModel):
    items: list[DecisionItem]
    revision: int
    epoch: int
    cursor: UUID | None
    filtered: int


class DecisionAction(FeatureWrite):
    action: Literal["stop_topic", "resume_topic", "rendered", "acknowledged", "corrected"]


class Initiative:
    def __init__(self, features):
        self.features = features
        self.clock = now_ms

    def enabled(self, db, user, scope):
        if not self.features.names:
            return False
        return any(
            o.feature == "mind" and o.enabled
            for o in self.features.snapshot(db, user, scope).features
        )

    def paused(self, db, user, scope):
        if not self.features.names:
            return False
        return self.features.snapshot(db, user, scope).pause_choices

    def _eligible(
        self,
        db,
        user,
        request,
        scope,
        now,
        *,
        interrupted=False,
        approval_pending=False,
        focus=False,
        locked=False,
        **_,
    ):
        if any((interrupted, approval_pending, focus, locked)) or not request:
            return False
        key = user.id, request.id
        if (
            request.owner_id != user.id
            or request.status != "completed"
            or not request.finished_at
            or not 0 <= now - request.finished_at <= 90_000
            or not request.response
            or any(mark in request.response for mark in "?？؟")
            or db.get(LongVoiceInput, key)
            or db.get(VoiceInput, key)
        ):
            return False
        conv = db.scalar(
            select(Conversation).filter_by(
                owner_id=user.id, id=request.conversation_id, scope_id=scope
            )
        )
        if not conv or conv.revision != request.base_revision + 1:
            return False
        trace = db.get(RetrievalTrace, key)
        if (
            not trace
            or trace.scope_id != scope
            or trace.plan.get("no_derivation")
            or not trace.plan.get("enabled")
            or trace.plan.get("time_mode") != "current"
            or trace.plan.get("prompt_version") != conv.prompt_version
        ):
            return False
        event = db.scalar(
            select(Event).filter_by(
                owner_id=user.id,
                conversation_id=conv.id,
                request_id=request.id,
                role="user",
                trust_class="user_explicit",
            )
        )
        if (
            not event
            or event.content != request.messages[-1]["content"]
            or quiet_signal(event.content)
            or re.match(r"^\s*(?:copied|pasted)(?: message| text)?:", event.content, re.I)
            or "\n" in event.content
            or event.content.lstrip().startswith(('"', "“", ">", "`"))
        ):
            return False
        if db.scalar(
            select(Request.id)
            .filter_by(owner_id=user.id, conversation_id=conv.id, status="running")
            .limit(1)
        ):
            return False
        if db.scalar(
            select(AgentRun.id).filter_by(owner_id=user.id, status="pending_approval").limit(1)
        ):
            return False
        mode = db.scalar(select(HistoryRecord).filter_by(owner_id=user.id, kind="mode_control"))
        if mode:
            cfg = self.features.history.read(db, user, mode.scope_id, mode)
            if mode.quarantined or cfg.get("focus_until", 0) > now:
                return False
        values, origins, _ = self.features.chat.expression.effective(db, conv)
        return values["verbosity"] != "concise" and not (
            values["initiative"] == "respond" and origins["initiative"] != "personality"
        )

    @staticmethod
    def _source(request):
        return Ref(kind="request", id=request.id, revision=request.attempt)

    @staticmethod
    def _stopped(records, topic):
        row = records.find("topic_stop", topic)
        if not row:
            return False
        return row.quarantined or records.open(row).stopped

    def observe(self, records, producer, outcome, cause, sources, *, topic=None, explanation=None):
        if not self.enabled(records.db, records.user, records.scope):
            return None
        if producer not in PRIORITY:
            raise ServiceError(422, "unknown_producer")
        return records.save(
            "decision",
            Decision(
                producer=producer,
                outcome=outcome,
                cause=cause,
                topic_key=topic,
                sources=sources,
                explanation=explanation,
            ),
            anchor=next((s.id for s in sources if s.kind == "request"), None)
            if outcome == "authorized"
            else None,
        )

    def _daily_item(self, records, state, topic_key):
        from ada.schedule_time import zone
        from ada.time_sense import local

        if not any(r.feature == "moves" and r.effective for r in state.features):
            return None
        clock = None
        if any(r.feature == "time_sense" and r.effective for r in state.features):
            clock = self.features.time.get(records.db, records.user, state.home_id)[2]
        name = clock.zone if clock and clock.zone else "UTC"
        day = local(records.instant, zone(name)).date().isoformat()
        return records.address("raised_item", [topic_key, day, name])

    def reserve(self, db, user, request, scope, producer, topic, operation, **flags):
        now = self.clock()
        if producer not in PRIORITY or not self._eligible(db, user, request, scope, now, **flags):
            return None
        if self.paused(db, user, scope) or not self.enabled(db, user, scope):
            return None
        if db.scalar(
            select(CuriosityQuestion.id).filter_by(owner_id=user.id, request_id=request.id)
        ):
            return None
        if producer != "goal" and lookup(db, user, "coach_offer", request.id):
            return None
        records = Records(self.features.history, db, user, scope, instant=now)
        topic_key = records.address("topic_stop", [topic.strip().casefold()])
        if self._stopped(records, topic_key):
            return None
        row = records.find("turn_extra", request.id)
        state = self.features.snapshot(db, user, scope)
        deduplicate = bool(re.fullmatch(r"[0-9a-fA-F-]{36}", topic))
        if deduplicate:
            address = self._daily_item(records, state, topic_key)
            if address and records.find("raised_item", address):
                return None
        if row:
            if row.quarantined:
                return None
            prior = records.open(row)
            if (
                prior.state == "reserved"
                and prior.operation == operation
                and prior.lease_end > now
                and prior.topic_key == topic_key
                and prior.producer == producer
                and prior.policy_revision == state.revision
            ):
                return row.id
            # Expired claims are not a license to replay an earlier turn.
            return None
        source = self._source(request)
        row = records.save(
            "turn_extra",
            Extra(
                producer=producer,
                topic_key=topic_key,
                deduplicate=deduplicate,
                sources=[source, *flags.get("related", ())],
                operation=operation,
                policy_revision=state.revision,
                lease_end=min(request.finished_at + 90_000, now + 30_000),
                state="reserved",
            ),
            anchor=request.id,
        )
        self.observe(records, producer, "eligible", "completed_turn", [source], topic=topic_key)
        return row.id

    def authorize(self, db, user, request, scope, producer, token, operation, **flags):
        now = self.clock()
        if not token or not self._eligible(db, user, request, scope, now, **flags):
            return False
        records = Records(self.features.history, db, user, scope, instant=now)
        row = records.find("turn_extra", request.id)
        if not row or row.id != token or row.quarantined:
            return False
        value = records.open(row)
        if value.producer != producer or value.state != "reserved":
            return False
        state = self.features.snapshot(db, user, scope)
        valid = (
            state.revision == value.policy_revision
            and self.enabled(db, user, scope)
            and not state.pause_choices
            and now < value.lease_end
            and not self._stopped(records, value.topic_key)
        )
        if valid and value.deduplicate:
            address = self._daily_item(records, state, value.topic_key)
            if address:
                if records.find("raised_item", address):
                    valid = False
                else:
                    records.save(
                        "raised_item",
                        RaisedItem(event_at=now, sources=value.sources),
                        anchor=address,
                    )
        records.save(
            "turn_extra",
            value.model_copy(
                update={
                    "state": "authorized" if valid else "revoked",
                    "issued": operation,
                }
            ),
            anchor=request.id,
            expected=row.revision,
        )
        self.observe(
            records,
            producer,
            "authorized" if valid else "invalidated",
            "completed_turn" if valid else "policy_change",
            value.sources,
            topic=value.topic_key,
        )
        return valid

    def page(self, principal, scope, before, limit):
        with self.features.locked(principal, scope) as (db, user):
            state = self.features.snapshot(db, user, scope)
            require(self.enabled(db, user, scope), 404, "feature_unavailable")
            records = Records(self.features.history, db, user, scope, instant=self.clock())
            query = records._rows("decision")
            if before:
                cursor = records.by_id(before)
                require(cursor.kind == "decision", 404, "record_not_found")
                query = query.where(
                    (HistoryRecord.created_at < cursor.created_at)
                    | (
                        (HistoryRecord.created_at == cursor.created_at)
                        & (HistoryRecord.id < cursor.id)
                    )
                )
            batch = list(
                db.scalars(
                    query.order_by(HistoryRecord.created_at.desc(), HistoryRecord.id.desc()).limit(
                        limit + 1
                    )
                )
            )
            items = []
            shown_topics = set()
            for row in batch[:limit]:
                try:
                    value = records.open(row)
                except ServiceError:
                    continue
                control = bool(value.topic_key and value.topic_key not in shown_topics)
                stopped = control and self._stopped(records, value.topic_key)
                shown_topics.add(value.topic_key)
                items.append(
                    DecisionItem(
                        id=row.id,
                        at=row.created_at,
                        producer=value.producer,
                        outcome=value.outcome,
                        cause=value.cause,
                        explanation=value.explanation,
                        can_stop=control and not stopped,
                        can_resume=stopped,
                    )
                )
            return DecisionPage(
                items=items,
                revision=state.revision,
                epoch=state.epoch,
                cursor=batch[limit - 1].id if len(batch) > limit else None,
                filtered=min(limit, len(batch)) - len(items),
            )

    def act(self, principal, scope, key, body):
        with self.features.locked(principal, scope) as (db, user):
            require(self.enabled(db, user, scope), 404, "feature_unavailable")
            records = Records(self.features.history, db, user, scope, instant=self.clock())
            row = records.by_id(key)
            require(row.kind == "decision", 404, "record_not_found")
            value = records.open(row)
            binding = fingerprint(user, "decision/" + scope + "/" + key, body)
            operation = str(body.operation_id)
            old = lookup(db, user, "decision_receipt", operation)
            if old:
                saved = protected_value(self.features.history, db, user, old)
                require(saved.binding == binding, 409, "operation_reused")
                return dict(operation_id=operation, revision=saved.revision)
            state = self.features.snapshot(db, user, scope)
            require(body.epoch == state.epoch and state.revision == body.expected_revision)
            if body.action in ("stop_topic", "resume_topic"):
                require(value.topic_key, 422, "no_topic")
                target = records.find("topic_stop", value.topic_key)
                require(self._stopped(records, value.topic_key) == (body.action == "resume_topic"))
                records.save(
                    "topic_stop",
                    StopTopic(stopped=body.action == "stop_topic"),
                    anchor=value.topic_key,
                    expected=target.revision if target else 0,
                )
                outcome = "revoked" if body.action == "stop_topic" else "acknowledged"
                control = lookup(db, user, "feature_control", user.id)
                self.features.history.replace(
                    db,
                    user,
                    control.scope_id,
                    control,
                    protected_value(self.features.history, db, user, control).model_dump(
                        mode="json"
                    ),
                )
                state = self.features.snapshot(db, user, scope)
            else:
                require(value.outcome == "authorized")
                outcome = body.action
                if outcome == "rendered":
                    request = next(s for s in value.sources if s.kind == "request")
                    extra = records.find("turn_extra", request.id)
                    require(extra and not state.pause_choices)
                    claim = records.open(extra)
                    require(claim.state == "authorized" and claim.policy_revision == state.revision)
                    records.save(
                        "turn_extra",
                        claim.model_copy(update={"state": "rendered"}),
                        anchor=request.id,
                        expected=extra.revision,
                    )
            self.observe(
                records,
                value.producer,
                outcome,
                "owner_feedback",
                value.sources,
                topic=value.topic_key,
            )
            records.save(
                "decision_receipt",
                DecisionReceipt(
                    binding=binding, revision=state.revision, sources=[Ref.record(row)]
                ),
                anchor=operation,
            )
            return dict(operation_id=operation, revision=state.revision)


def routes(api, service, auth):
    from ada.features import FeatureReceipt

    @api.get("/v1/requests/{request_id}/delivery", response_model=UUID)
    def visible_decision(request_id: UUID, scope_id: UUID, issued: UUID, principal=auth):
        scope = str(scope_id)
        with service.locked(principal, scope) as (db, user):
            guard = service.initiative
            now = guard.clock()
            service.require(db, user, scope, "mind")
            store = Records(service.history, db, user, scope, instant=now)
            request = db.get(Request, (user.id, str(request_id)))
            require(guard._eligible(db, user, request, scope, now), 404, "decision_unavailable")
            slot = store.find("turn_extra", str(request_id))
            decision = store.find("decision", str(request_id))
            require(slot and decision, 404, "decision_unavailable")
            value = store.open(slot)
            require(
                value.issued == str(issued)
                and value.state == "authorized"
                and value.policy_revision == service.snapshot(db, user, scope).revision
                and value.lease_end > now
                and store.open(decision).outcome == "authorized",
                404,
                "decision_unavailable",
            )
            return decision.id

    @api.get("/v1/scopes/{scope_id}/decisions", response_model=DecisionPage)
    def read_decisions(
        scope_id: UUID,
        before: UUID | None = None,
        limit: int = Query(25, ge=1, le=50),
        principal=auth,
    ):
        return service.initiative.page(principal, str(scope_id), before, limit)

    @api.post("/v1/scopes/{scope_id}/decisions/{decision_id}", response_model=FeatureReceipt)
    def act_on_decision(scope_id: UUID, decision_id: UUID, body: DecisionAction, principal=auth):
        return service.initiative.act(principal, str(scope_id), str(decision_id), body)
