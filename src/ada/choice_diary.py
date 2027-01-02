"""Read choices from their encrypted originals. Never create a second private history."""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import require
from ada.forget import get_claim
from ada.history_models import HistoryRecord as Row
from ada.memory_changes import MutationRow
from ada.records import Records


class Entry(BaseModel):
    id: UUID
    at: int
    kind: str
    text: str
    reason: str
    undo: MutationRow | None = None


class Choices(BaseModel):
    scope_id: UUID
    epoch: int
    revision: int
    items: list[Entry]
    next: UUID | None


NEEDS = {
    "decision": "mind",
    "turn_reading": "said_by",
    "shelf_item": "shelf",
    "opinion_change": "opinions",
    "interest": "curiosity_open",
    "custom": "customs",
    "memory_change": "memory_changes",
    "memory_idea": "night_memory",
    "follow_thread": "followups",
    "own_promise": "own_promises",
    "pattern_observation": "patterns",
    "study_note": "self_study",
}

OFFERS = {
    "goal": ("goal_coaching_v1", "a goal check-in"),
    "curiosity": ("curiosity_open", "a question"),
    "association": ("mind", "a connection"),
    "ideas": ("ideas", "an idea"),
    "requested_return": ("own_promises", "a promise to revisit"),
    "followup": ("followups", "a follow-up"),
    "correction": ("corrections", "a clarification"),
    "other": ("mind", "another perspective"),
}


def sentence(value):
    words = " ".join(value.split())
    if not words:
        return "I didn’t record a reason."
    for i, letter in enumerate(words[:-1]):
        if letter in ".!?" and words[i + 1] == " ":
            return words[: i + 1]
    if len(words) > 420:
        return words[:417].rsplit(" ", 1)[0] + "…"
    return words if words[-1] in ".!?…" else words + "."


def decision(f, s, d, enabled):
    feature, label = OFFERS[d.producer]
    if feature not in enabled:
        return
    if d.outcome == "rendered":
        rid = next((r.id for r in d.sources if r.kind == "request"), None)
        if rid and d.producer in ("ideas", "other") and "said_by" in enabled:
            reading = f.readings.open(s, rid)
            if reading and reading.state == "complete":
                if d.producer == "other" and reading.challenge:
                    if "honest_friend" in enabled:
                        return "offered", reading.challenge, reading.reason
                    return
                if d.producer == "ideas" and reading.idea:
                    offers = s.available(
                        s.db.scalars(s._rows("idea_offer").filter_by(group_id=rid))
                    )
                    if any(
                        x.shown and not x.replaced and x.text == reading.idea for _, x in offers
                    ):
                        return "offered", reading.idea, reading.reason
        return (
            "offered",
            "I offered " + label + ".",
            d.explanation or "It fit the conversation and there was room for one extra thought.",
        )
    why = {
        "skipped": "The timing didn’t fit.",
        "abstained": "I didn’t have enough to add.",
        "invalid": "I couldn’t verify the result.",
        "invalidated": "Something changed before I could show it.",
        "timeout": "I ran out of time to check it.",
    }
    if d.outcome in why:
        return "declined", "I held back " + label + ".", d.explanation or why[d.outcome]
    # Eligibility and a delivery permit don't prove it was actually shown.


def view_change(f, s, row):
    from ada.opinions import projection

    topic = s.by_id(row.group_id)
    entries = f.positions.material(s, topic)
    for index, (event, _, basis) in enumerate(entries):
        if event.id != row.id:
            continue
        current = projection(s, topic, entries[: index + 1])
        earlier = projection(s, topic, entries[:index]) if index else None
        if not current:
            return
        changed = bool(earlier and current.position != earlier.position)
        verb = {"supports": "I lean toward", "challenges": "I question"}.get(
            current.position, "I’m unsure about"
        )
        return ("changed" if changed else "view", f"{verb} “{current.claim}”", basis.basis)


def describe(f, s, state, enabled, row, x, cache):
    match row.kind:
        case "decision":
            return decision(f, s, x, enabled)
        case "turn_reading":
            if not x.kinds and x.state != "started":
                why = (
                    "I chose to be careful and learn nothing from this exchange."
                    if x.state == "held"
                    else "I didn’t have anything useful to add."
                )
                return "declined", "I left the reply as it was.", x.reason or why
        case "shelf_item":
            from ada.shelf import pieces

            if "shelf" not in cache:
                cache["shelf"] = {
                    str(e.id) for p, *_ in pieces(s, state) if not p.away for e in p.editions
                }
            if row.id in cache["shelf"]:
                return "made", x.piece.title, x.piece.purpose
        case "interest":
            from ada.interests import permissions, stopped

            if (
                x.area in permissions(s)[0]
                and not x.quiet
                and not x.retired
                and not stopped(s, x.subject)
            ):
                return "wondered", x.question, x.why
        case "opinion_change":
            return view_change(f, s, row)
        case "memory_change":
            if x.target_kind == "claim" and x.actor == "automatic" and "night_memory" in enabled:
                item = f.changes.describe(s, row, x)
                if item.available:
                    claim = get_claim(s.db, s.user.id, s.scope, x.target)
                    if not claim:
                        return
                    item = item.model_copy(update={"detail": claim.value})
                    return (
                        "saved",
                        item.detail,
                        "You said this directly and it seemed likely to stay true.",
                        item if item.reversible else None,
                    )
        case "memory_idea":
            if x.state == "waiting" and x.value:
                return "noticed", x.value, "I want you to check this before I remember it."
        case "pattern_observation":
            if x.labels and "night_memory" in enabled:
                return (
                    "noticed",
                    " · ".join(v for _, v in x.labels),
                    "You mentioned a possible goal or routine.",
                )
        case "custom":
            from ada.customs import stops

            if any(s.find("custom_stop", k) for k in stops(s, x)):
                return
            return "noticed", x.phrase, "This sounded like something we agreed to call our own."
        case "follow_thread":
            if x.status in ("waiting", "open", "invited"):
                return "noticed", x.topic, "You gave me a date to come back to this."
        case "own_promise":
            promise = f.commitments.item(s, state, row)
            return "noticed", promise.quote, "I said I’d come back to this."
        case "study_note":
            from ada.reading_effects import reflection_source

            reflection_source(f, s, row)
            return "noticed", x.interpretation, x.question


def page(f, principal, sid, before, limit):
    with f.locked(principal, sid) as (db, user):
        state = f.require(db, user, sid, "mind")
        s = Records(f.history, db, user, sid)
        enabled = {o.feature for o in state.features if o.effective}
        allowed = {k for k, v in NEEDS.items() if v in enabled}
        q = (
            select(Row)
            .filter_by(owner_id=user.id, scope_id=sid, quarantined=False)
            .where(Row.kind.in_(allowed), Row.created_at <= s.instant)
        )
        if before:
            cursor = s.by_id(before)
            require(cursor.kind in allowed and not cursor.quarantined, 404, "record_not_found")
            q = q.where(
                (Row.created_at < cursor.created_at)
                | ((Row.created_at == cursor.created_at) & (Row.id < cursor.id))
            )
        rows = list(db.scalars(q.order_by(Row.created_at.desc(), Row.id.desc()).limit(201)))
        items = []
        cache = {}
        next_id = rows[199].id if len(rows) > 200 else None
        with s.read_index():
            for row in rows[:200]:
                try:
                    line = describe(f, s, state, enabled, row, s.open(row), cache)
                except ServiceError as error:
                    if error.status not in (404, 409, 410):
                        raise
                    continue
                if not line:
                    continue
                if len(items) == limit:
                    next_id = items[-1].id
                    break
                kind, text, reason, *undo = line
                items.append(
                    Entry(
                        id=row.id,
                        at=row.created_at,
                        kind=kind,
                        text=text[:700],
                        reason=sentence(reason),
                        undo=undo[0] if undo else None,
                    )
                )
        return Choices(
            scope_id=sid, epoch=user.data_epoch, revision=state.revision, items=items, next=next_id
        )
