"""Short, source-bound reminders, never instructions or a second inference on the reply path."""

import json
import re
import unicodedata
from itertools import islice

from sqlalchemy import select

from ada.errors import ServiceError
from ada.feature_generation import CONTEXT_VERSION, ContextLine
from ada.history_models import HistoryRecord as Row
from ada.records import Records
from ada.work_models import WorkItem

LIMIT = 4


def corrections(f, s, state, conversation):
    from ada.meanings import enrollment
    from ada.models import Request
    from ada.records import DAY

    if enrollment(s.db, s.user, s.scope)[1] in ("off", "paused"):
        return
    for row, value in recent(s, "turn_reading"):
        if (
            not value.correction
            or value.state != "complete"
            or not value.event_at
            or s.instant - value.event_at > DAY
        ):
            continue
        item = s.db.get(Request, (s.user.id, row.anchor))
        if (
            item
            and item.conversation_id == conversation.id
            and not s.find("meaning_rule", row.anchor)
        ):
            yield (
                "clarification",
                row.id,
                value.correction,
                f"You were corrected. The intended reference was “{value.correction}”.",
            )


def opinions(f, s, state):
    from ada.opinions import projection

    for row, _ in recent(s, "opinion"):
        view = projection(s, row, f.positions.material(s, row))
        if view:
            basis = view.changes[-1].basis
            stance = {
                "supports": "lean toward",
                "challenges": "question",
                "unresolved": "are unsure about",
                "undecided": "are unsure about",
            }[view.position]
            yield (
                "opinion",
                row.id,
                view.claim + " " + basis,
                f"You {stance} “{view.claim}” ({view.strength}) because {basis}",
            )


def interests(f, s, state):
    from ada.interests import permissions, stopped

    areas, _ = permissions(s)
    for r, t in recent(s, "interest"):
        if t.area in areas and not t.retired and not t.quiet and not stopped(s, t.subject):
            yield (
                "curiosity",
                r.id,
                t.subject + " " + t.question,
                f"You are curious about {t.subject}. {t.question}",
            )


def studies(f, s, state):
    from ada.study_desk import item

    for r, p in recent(s, "study_plan"):
        if p.paused or p.stage == "invalid":
            continue
        plan = item(s, r, p, detail=True)
        if plan.stage == "stale":
            continue
        topic = plan.topic or plan.prediction
        if topic:
            thought = plan.notes[0].inference if plan.notes else plan.prediction
            yield (
                "study",
                r.id,
                topic + " " + thought,
                f"You have been studying {topic}. Your current interpretation is {thought}"
                if thought
                else f"You are studying {topic}.",
            )


def promises(f, s, state):
    for item in f.commitments.entries(s, state):
        if item.state not in ("completed", "changed", "missed", "withdrawn"):
            yield (
                "promise",
                item.id,
                item.quote,
                f"You said “{item.quote}” This is still open. {item.reason}",
            )


def returns(f, s, state):
    from ada.followups import timing

    _, _, policy = timing(f, s, state)
    if policy.stopped or policy.hold > s.instant:
        return
    for r, x in recent(s, "follow_thread"):
        if (
            x.status in ("open", "waiting", "invited")
            and x.earliest <= s.instant < x.deadline
            and x.held <= s.instant
            and policy.rest.get(x.category, 0) <= s.instant
        ):
            yield (
                "return",
                r.id,
                x.topic,
                f"You wanted to come back to {x.topic}. The outcome is unknown.",
            )


def goals(f, s, state):
    work = s.db.scalars(
        select(WorkItem)
        .filter_by(
            owner_id=s.user.id,
            scope_id=s.scope,
            epoch=s.user.data_epoch,
            status="planned",
            kind="goal",
        )
        .where(WorkItem.updated_at <= s.instant)
        .order_by(WorkItem.updated_at.desc(), WorkItem.id)
        .limit(24)
    )
    for goal in work:
        row, agreement = f.coach._agreement(s.db, s.user, goal)
        if f.coach._reason(goal, row, agreement, s.instant)[1] == "waiting_for_opening":
            title = goal.fields["description"]
            yield "goal", goal.id, title, f"You are helping with this goal: {title}."


def routines(f, s, state):
    from ada.patterns import matches
    from ada.schedule_time import zone
    from ada.time_sense import local

    name = f.patterns.zone(s.db, s.user, state)
    if not name:
        return
    day = local(s.instant, zone(name)).date().toordinal()
    for m in matches(f.patterns.observed(s, state, name), day, name):
        if m.kind != "routine" or day - m.last >= 30:
            continue
        key = s.address("pattern_choice", [m.topic])
        row = s.find("pattern_choice", key)
        if row:
            if row.quarantined:
                continue
            old = s.open(row)
            if old.choice in ("no", "shelved", "shelve_offer") or old.wait > day:
                continue
        yield (
            "routine",
            key,
            m.title,
            f"You noticed a possible routine on {m.days} days: {m.title}.",
        )


def customs(f, s, state):
    from ada.customs import active

    for item, _, _, _ in active(s):
        if item.next_at <= s.instant:
            yield (
                "joke",
                item.id,
                item.topic + " " + item.phrase,
                f"You share a {item.style} about {item.topic}: {item.phrase}",
            )


def creations(f, s, state):
    from ada.shelf import pieces

    for piece, _, _, _ in pieces(s, state):
        if piece.away:
            continue
        work = piece.editions[-1]
        yield (
            "creation",
            piece.id,
            work.title + " " + work.purpose,
            f"You made “{work.title}”, an imagined {work.medium}. {work.purpose}",
        )


# Probe once for available kinds. In particular an empty profile never scans the link index.
PRODUCERS = {
    "corrections": ("turn_reading", corrections),
    "opinions": ("opinion", opinions),
    "curiosity_open": ("interest", interests),
    "self_study": ("study_plan", studies),
    "own_promises": ("own_promise", promises),
    "followups": ("follow_thread", returns),
    "goal_coaching_v1": ("coach_policy", goals),
    "patterns": ("pattern_observation", routines),
    "customs": ("custom", customs),
    "shelf": ("shelf_item", creations),
}


def recent(s, kind):
    q = s._rows(kind).filter_by(quarantined=False).where(Row.created_at <= s.instant)
    return s.available(s.db.scalars(q.order_by(Row.created_at.desc(), Row.id).limit(24)))


def terms(text):
    return {
        word
        for word in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
        if len(word) >= 3
    }


def gather(f, db, user, conversation, state, text):
    if (
        conversation.owner_id != user.id
        or str(state.scope_id) != conversation.scope_id
        or state.epoch != user.data_epoch
    ):
        return []
    query = terms(text)
    if not query:
        return []
    active = {x.feature for x in state.features if x.effective}
    choices = {key: kind for key, (kind, _) in PRODUCERS.items() if key in active}
    # A v6 chat cannot commit a fact during the answer. Its separate, post-reply
    # reader can. Distinguish those capabilities without editing any prompt snapshot.
    review = (
        "auto_memory" in active
        and f.readings.enabled
        and not state.pause_choices
        and not state.pause_background
    )
    probe = set(choices.values())
    if review:
        probe.add("turn_reading")
    if not probe:
        return []
    s = Records(f.history, db, user, conversation.scope_id)
    found = set(
        db.scalars(
            select(Row.kind)
            .filter_by(owner_id=user.id, scope_id=s.scope, quarantined=False)
            .where(Row.kind.in_(probe), Row.created_at <= s.instant)
            .distinct()
        )
    )
    if not found:
        return []
    ranked = []
    with s.read_index():
        for key, kind in choices.items():
            if kind not in found:
                continue
            try:
                producer = f.context_producers[key]
                for i, (category, identity, subject, content) in enumerate(
                    islice(
                        producer(f, s, state, conversation)
                        if key == "corrections"
                        else producer(f, s, state),
                        24,
                    )
                ):
                    overlap = query & terms(subject)
                    if not overlap:
                        continue
                    score = sum(min(len(term), 12) ** 2 for term in overlap)
                    value = " ".join(content.split())
                    if len(value) > 320:
                        value = value[:317].rsplit(" ", 1)[0] + "…"
                    source = f"inner/{key}/{identity}"
                    ranked.append((-score, i, source, ContextLine(category, value, source)))
            except ServiceError as error:
                if error.status not in (404, 409, 410):
                    raise
    notes = [r[-1] for r in sorted(ranked)[:LIMIT]]
    if review and "turn_reading" in found and len(notes) < LIMIT:
        from ada.night_memory import origin

        if origin(s, conversation.id)[2]:
            notes.append(
                ContextLine(
                    "grounding",
                    "Here, a separate ADA service can review eligible messages after a reply. "
                    "It can save clear personal facts with undo or leave suggestions for review. "
                    "This describes a capability and confirms no particular save.",
                    "inner/auto_memory/server",
                )
            )
    return notes


def recheck(f, db, user, conv, state, request, notes):
    expected = {
        (n.source, n.kind, n.value)
        for n in gather(f, db, user, conv, state, request.messages[-1]["content"])
    }
    return all((r["source"], r["kind"], r["value"]) in expected for r in notes)


def explain(f, db, conv, request):
    from ada.lexicon import current_context

    if len(request.messages) < 2:
        return []
    content = request.messages[-2]
    if content["role"] != "user" or CONTEXT_VERSION not in content["content"]:
        return []
    try:
        packet = json.loads(content["content"])
        if packet.get("type") != CONTEXT_VERSION or not current_context(f, db, request, conv):
            return []
        return [r["value"] for r in packet["items"]]
    except (ValueError, KeyError, TypeError, AttributeError, ServiceError):
        return []
