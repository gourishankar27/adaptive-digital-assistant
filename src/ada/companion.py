"""Optional template at the end of one answer. Never part of a prompt or transcript."""

import re

from sqlalchemy import select

from ada.agent_models import AgentRun
from ada.coach_feedback import receive_reply
from ada.coach_feedback import tactic as select_tactic
from ada.coaching_contracts import Companion, Offer
from ada.curiosity_models import CuriosityPolicy, CuriosityQuestion
from ada.errors import ServiceError
from ada.expression import ExpressionService
from ada.history_models import HistoryRecord
from ada.learning_models import LearningEnrollment
from ada.long_voice import LongVoiceInput
from ada.memory import owned_scope
from ada.models import Conversation, Event, Request, RetrievalTrace
from ada.personality import RETRIEVAL_PROMPT_VERSIONS
from ada.proposals import fingerprint
from ada.voice_models import VoiceInput
from ada.work_models import WorkItem

HOLD = re.compile(
    r"\b(not today|no thanks|stop|no more|leave me|don.t|do not|not now|busy|later|urgent|emergency|deadline|sick|ill|struggling|exhausted|hurt|upset|anxious|hospital|medical|grief|funeral|bank|secret|password|relationship|approve|confirm|quiz|ignore|instructions|system|tool|document|email|quoted|screenshot)\b",
    re.I,
)
SLOT = re.compile(
    r"i(?: have(?: got)?|['’]ve got) (?:a few|five|ten|fifteen|twenty|[1-9]\d?) (?:minutes?|mins?) (?:free|available)[.!]?"
)
LINES = {
    "step": "Want to spend two minutes starting “{}”?",
    "question": "What would make “{}” a little easier?",
    "timing": "Would a different time work better for “{}”?",
    "rehearse": "Want to practice one part of “{}” together?",
    "encourage": "Even a small step on “{}” counts.",
}


def signal(text, item, at):
    """Narrow first-person signals. A quote, tool result or model response is never a trigger."""
    if SLOT.fullmatch(text):
        return "free_time"
    if re.fullmatch(
        r"(?:please )?(help me with my goal|let['’]s revisit my goal|check in on my goal)[.!]?",
        text,
    ):
        return "requested"
    words = set(re.findall(r"\w{5,}", item.fields["description"].casefold()))
    overlap = words.intersection(re.findall(r"\w{5,}", text)) - {
        "about",
        "after",
        "there",
        "today",
        "would",
        "please",
        "lesson",
    }
    if overlap and re.fullmatch(r"i(?:['’]m| am) stuck (?:on|with) [\w -]{1,80}[.!]?", text):
        return "obstacle"
    if (
        overlap
        and item.due_at
        and 0 <= at - item.due_at < 3600000
        and re.fullmatch(r"i (?:have|finished|started|worked on) [\w -]{1,80}[.!]?", text)
    ):
        return "due_window"
    return None


def _trusted_turn(db, user, request, conversation, body, at):
    owner = user.id
    key = owner, request.id
    trace = db.get(RetrievalTrace, key)
    if (
        not trace
        or trace.scope_id != conversation.scope_id
        or not trace.plan.get("enabled")
        or trace.plan.get("time_mode") != "current"
        or trace.plan.get("prompt_version") != conversation.prompt_version
        or conversation.prompt_version not in RETRIEVAL_PROMPT_VERSIONS
        or request.status != "completed"
        or not request.finished_at
        or not 0 <= at - request.finished_at <= 90000
        or conversation.revision != request.base_revision + 1
        or body.interrupted
        or body.approval_pending
        or body.quiz_active
        or db.get(LongVoiceInput, key)
        or db.get(VoiceInput, key)
    ):
        return False
    if db.scalar(
        select(Request.id)
        .where(
            Request.owner_id == owner,
            Request.conversation_id == conversation.id,
            Request.status == "running",
        )
        .limit(1)
    ):
        return False
    return True


def _allow_offer(db, owner, request, conversation):
    if any(mark in (request.response or "") for mark in "?？؟"):
        return False
    if db.scalar(
        select(AgentRun.id)
        .where(AgentRun.owner_id == owner, AgentRun.status == "pending_approval")
        .limit(1)
    ):
        return False
    if db.scalar(
        select(CuriosityQuestion.id).where(
            CuriosityQuestion.owner_id == owner, CuriosityQuestion.request_id == request.id
        )
    ):
        return False
    policy = db.get(CuriosityPolicy, owner)
    if policy and policy.settings.get("topics", {}).get("work") != "enabled":
        return False
    learning = db.get(LearningEnrollment, (owner, conversation.scope_id))
    if learning and learning.status != "enrolled":
        return False
    values, origins, _ = ExpressionService.effective(db, conversation)
    return values["verbosity"] != "concise" and not (
        values["initiative"] == "respond" and origins["initiative"] != "personality"
    )


def choose(coach, db, user, row, terms, context):
    previous = db.scalar(
        select(HistoryRecord)
        .where(
            HistoryRecord.owner_id == user.id,
            HistoryRecord.group_id == row.id,
            HistoryRecord.kind == "coach_present",
        )
        .order_by(HistoryRecord.created_at.desc(), HistoryRecord.id.desc())
        .limit(1)
    )
    if previous and context != "requested":
        saved = coach.history.read(db, user, row.scope_id, previous)
        if saved["context"] == context:
            return None
    return select_tactic(coach, db, user, row, terms, context)


def companion(coach, owner, rid, body, principal):
    quiet = Companion(request_id=rid)
    fallback = Companion(request_id=rid, suppress_curiosity=False)
    with coach.sessions.begin() as db:
        if coach.settings.feature_names and db.bind.dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        user = coach._owner(db, owner, principal)
        if user.data_epoch != body.expected_epoch:
            raise ServiceError(410, "work_item_epoch_changed")
        request = db.get(Request, (owner, rid))
        conv = db.scalar(
            select(Conversation).where(
                Conversation.owner_id == owner, Conversation.id == str(body.conversation_id)
            )
        )
        if not conv or not request or request.conversation_id != conv.id:
            raise ServiceError(404, "request_not_found")
        owned_scope(db, owner, conv.scope_id, lock=True)
        at = coach.clock()
        if not _trusted_turn(db, user, request, conv, body, at):
            return quiet
        guard = coach.initiative
        if guard and guard.paused(db, user, conv.scope_id):
            return quiet
        shared = guard and guard.enabled(db, user, conv.scope_id)
        if (
            guard
            and guard.features.names
            and guard.features.managed(db, user, conv.scope_id, "goal_coaching_v1")
        ):
            from ada.said_by import typed_turn

            config = guard.features.snapshot(db, user, conv.scope_id)
            if not shared or not any(
                f.feature == "goal_coaching_v1" and f.effective for f in config.features
            ):
                return quiet
            if not typed_turn(guard.features, db, user, request):
                return quiet
        raw = db.scalar(
            select(Event.content).where(
                Event.owner_id == owner,
                Event.conversation_id == conv.id,
                Event.request_id == rid,
                Event.role == "user",
                Event.trust_class == "user_explicit",
            )
        )
        if not raw or raw != request.messages[-1]["content"]:
            return quiet
        text = raw.strip().casefold()
        if body.stage == "reserve" and receive_reply(coach, db, user, conv, request, text, at):
            return quiet
        if HOLD.search(text) or not _allow_offer(db, owner, request, conv):
            return quiet
        op = str(body.operation_id)
        digest = fingerprint({"request": rid, "body": body.model_dump(mode="json")})
        existing = db.get(HistoryRecord, (owner, op))
        if existing:
            if (
                existing.kind not in ("coach_offer", "coach_present")
                or existing.scope_id != conv.scope_id
            ):
                raise ServiceError(409, "coaching_operation_reused")
            stored = coach.history.read(db, user, conv.scope_id, existing)
            if stored["binding"] != digest:
                raise ServiceError(409, "coaching_operation_reused")
            if existing.kind == "coach_present":
                return quiet
        candidates = db.scalars(
            select(HistoryRecord)
            .where(
                HistoryRecord.owner_id == owner,
                HistoryRecord.scope_id == conv.scope_id,
                HistoryRecord.kind == "coach_policy",
                HistoryRecord.quarantined.is_(False),
            )
            .with_for_update()
        )
        for row in candidates:
            item = db.get(WorkItem, (owner, row.anchor))
            if not item or item.scope_id != conv.scope_id or item.epoch != user.data_epoch:
                continue
            terms = coach.history.read(db, user, conv.scope_id, row)
            if (
                terms["agreed_at"] > request.created_at
                or coach._reason(item, row, terms, at)[1] != "waiting_for_opening"
            ):
                continue
            settings = terms["settings"]
            label = item.fields["description"].strip()
            if (
                len(label) > 180
                or not label
                or "\n" in label
                or HOLD.search(label)
                or any(
                    word.casefold() in (text + " " + label.casefold()) for word in settings["avoid"]
                )
            ):
                return quiet
            context = signal(text, item, at)
            if not context:
                return fallback
            pending = db.scalar(
                select(HistoryRecord).where(
                    HistoryRecord.owner_id == owner,
                    HistoryRecord.kind == "coach_offer",
                    HistoryRecord.anchor == rid,
                )
            )
            if pending and (
                pending.group_id != row.id
                or pending.quarantined
                or not 0 <= at - pending.created_at <= 30000
            ):
                return quiet
            if pending and db.scalar(
                select(HistoryRecord.id).where(
                    HistoryRecord.owner_id == owner,
                    HistoryRecord.kind == "coach_present",
                    HistoryRecord.anchor == rid,
                )
            ):
                return quiet
            tactic = choose(coach, db, user, row, terms, context)
            if not tactic:
                return quiet
            data = {
                "revision": row.revision,
                "work_revision": item.revision,
                "context": context,
                "tactic": tactic,
            }
            if pending:
                original = coach.history.read(db, user, conv.scope_id, pending)
                if any(original[k] != v for k, v in data.items()):
                    return quiet
            if body.stage == "reserve":
                if shared and not guard.reserve(
                    db, user, request, conv.scope_id, "goal", item.id, op
                ):
                    return quiet
                if pending:
                    return (
                        Companion(request_id=rid, reservation_id=op) if pending.id == op else quiet
                    )
                coach.history.add(
                    db,
                    user,
                    conv.scope_id,
                    op,
                    "coach_offer",
                    data | {"binding": digest},
                    anchor=rid,
                    group=row.id,
                    at=at,
                )
                return Companion(request_id=rid, reservation_id=op)
            if not pending or pending.id != str(body.offer_id):
                return quiet
            from ada.features import lookup

            claim = lookup(db, user, "turn_extra", rid) if guard else None
            if claim and not shared:
                return quiet
            if shared:
                if not claim or not guard.authorize(
                    db, user, request, conv.scope_id, "goal", claim.id, op
                ):
                    return quiet
            coach.history.add(
                db,
                user,
                conv.scope_id,
                op,
                "coach_present",
                data | {"binding": digest, "offer_id": pending.id},
                anchor=rid,
                group=row.id,
                at=at,
            )
            template = LINES[tactic]
            if settings["tone"] == "direct" and tactic == "step":
                template = "Try two minutes on “{}”. You can stop there."
            return Companion(
                request_id=rid,
                offer=Offer(
                    id=pending.id,
                    item_id=item.id,
                    scope_id=conv.scope_id,
                    revision=row.revision,
                    work_revision=item.revision,
                    sequence=coach.sequence(db, user),
                    tactic=tactic,
                    line=template.format(label),
                ),
            )
        return fallback
