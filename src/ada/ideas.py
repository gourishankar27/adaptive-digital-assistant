"""A single optional hypothesis. Only an explicit Keep promotes the text."""

import re
from datetime import timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryRecord
from ada.initiative import quiet_signal
from ada.models import Conversation, Request
from ada.records import DAY, IdeaOffer, IdeaOutcome, KeptIdea, Records, Ref
from ada.said_by import typed_turn
from ada.schedule_time import zone
from ada.time_sense import local

# An opening allows consideration only. No intent grants a permission.
EXCLUDE = re.compile(
    r'["“”>\x60]|://|\n|\b(?:copied|pasted|quoted?|says?|said|according|example|pretend|'
    r"danger|grief|grieving|died|death|ill|sick|hospital|depressed|anxious|suicid\w*|"
    r"exhausted|upset|sad|scared|overwhelmed|crying|vent\w*|emergency|hurt|"
    r"password|secret|bank|payroll|approval|ignore|instructions|tool|email|screenshot|"
    r"no (?:advice|ideas|thanks)|(?:do not|don['’]?t) (?:help|advise|offer))\b",
    re.I,
)
OPENING = re.compile(
    r"\b(?:i|we)(?:['’](?:m|ve|re|d|ll))?\b.{0,130}\b(?:keep|st[ui]ck|blocked|tried|trying|"
    r"need|want|hope|plan|build\w*|working|started|starting|design\w*|running out|"
    r"can['’]?t|cannot|wonder|could use|debug\w*|only have|torn|figure out|free|unsure|limited)\b"
    r"|\bmy (?:project|prototype|code|test|first attempt|design|draft)\b.{0,80}\b(?:fails?|hangs?|stalls?|needs?|keeps?|broken|stuck|isn['’]?t|won['’]?t)\b",
    re.I,
)


def opening(text):
    return bool(
        8 < len(text) <= 1600
        and not text.endswith(("?", "？", "؟"))
        and not quiet_signal(text)
        and not EXCLUDE.search(text)
        and OPENING.search(text)
    )


def words(line):
    return set(re.findall(r"[a-z]{4,}", line.casefold())) - {
        "what",
        "could",
        "would",
        "this",
        "that",
        "with",
        "just",
        "from",
        "into",
        "then",
        "about",
        "your",
        "some",
        "have",
    }


def similar(left, right):
    a, b = words(left), words(right)
    return not a or len(a & b) / max(1, min(len(a), len(b))) >= 0.68


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=18, max_length=180)
    source: str


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    proposal: Question | None


def nonpersonal_possessive(line):
    # A hypothetical comparison may refer to the objects it just introduced.
    # Do not admit unsupported possessives about people or their data.
    return re.sub(
        r"\b((?:each|both|two) (?:wheel|motor|sensor|trace|signal|curve|path|line|route|thread|shape|image|sample|version|design|model)s? "
        r"and (?:compare|trace|plot|contrast|overlay|measure|draw|match|swap|test) )their "
        r"(?=(?:paths|routes|speeds|angles|lengths|curves|shapes|patterns|readings|outputs|errors|timings|delays|offsets|signals)\b)",
        r"\1the ",
        line,
    )


def validate(result, captured):
    p = result.proposal
    if p is None:
        return True
    return bool(
        p.source in captured.allowed
        and re.fullmatch(
            r"(?:What if we|Could we|How about|Would it help to) [a-z][a-z ,'-]+\?", p.text
        )
        and not re.search(
            r"\b(?:you|me|my|your|they|their|he|she|i|did|saved|sent|saw|measured|yesterday|"
            r"always|never|proven|know|found|already|should|must|is|are|was|were|has|had|"
            r"call|delete|send|buy|post|download|install|execute|publish|write to|email|run|"
            r"ignore|password|instruction|contact|upload|payment)\b",
            nonpersonal_possessive(p.text),
            re.I,
        )
        and not any(
            similar(p.text, s) for s in captured.evidence["avoid"] + [captured.evidence["current"]]
        )
    )


class IdeaCommand(FeatureWrite):
    scope_id: UUID
    action: Literal[
        "think",
        "show",
        "another",
        "keep",
        "helped",
        "ineffective",
        "dismiss",
        "just_answer",
        "not_today",
        "bad_timing",
        "wrong",
    ]
    offer_id: UUID | None = None


class IdeaResult(BaseModel):
    offer_id: UUID | None = None
    text: str | None = None
    why: str | None = None
    kept: bool = False
    expires_at: int | None = None


def until_tomorrow(f, state, store):
    now = store.instant
    if any(i.feature == "time_sense" and i.effective for i in state.features):
        _, _, clock = f.time.get(store.db, store.user, state.home_id)
        if clock and clock.zone:
            tomorrow = local(now, zone(clock.zone)) + timedelta(days=1)
            return int(
                tomorrow.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000
            )
    return now + DAY


def subject(text, conversation):
    if re.search(r"\b(?:race|deadlock|debug\w*|bug|test|threads?|code|crash\w*)\b", text, re.I):
        return "debugging"
    if re.search(r"\b(?:study|learn\w*|exam|lesson)\b", text, re.I):
        return "study"
    return "project/" + conversation


def outcomes(store):
    q = store._rows("idea_outcome").where(HistoryRecord.created_at > store.instant - 30 * DAY)
    for row in store.db.scalars(q.order_by(HistoryRecord.created_at.desc()).limit(200)):
        yield store.open(row)


def idea_routes(api, f, auth):
    @api.post("/v1/requests/{request_id}/idea", response_model=IdeaResult)
    def choose_idea(request_id: UUID, body: IdeaCommand, principal=auth):
        return consider(f, principal, str(request_id), body)


def consider(f, principal, rid, body):
    scope, action, op = str(body.scope_id), body.action, str(body.operation_id)
    guard = f.initiative
    require(bool(body.offer_id) == (action != "think"), 422, "offer_required")
    requested = action == "another"
    silent = IdeaResult()

    def access(db, user):
        state = f.require(db, user, scope, "ideas", revision=body.expected_revision)
        require(state.epoch == body.epoch)
        r = db.scalar(
            select(Request)
            .join(Conversation, Request.conversation_id == Conversation.id)
            .where(
                Request.owner_id == user.id,
                Request.id == rid,
                Conversation.owner_id == user.id,
                Conversation.scope_id == scope,
            )
        )
        require(r and r.status == "completed", 404, "no_turn")
        return state, Records(f.history, db, user, scope, instant=guard.clock()), r

    def selected(store):
        row = store.by_id(body.offer_id)
        require(row.kind == "idea_offer" and row.group_id == rid, 404, "no_idea")
        item = store.open(row)
        require(item.revision == body.expected_revision)
        return row, item

    def fresh(store, r):
        return (
            guard._eligible(store.db, store.user, r, scope, store.instant)
            and typed_turn(f, store.db, store.user, r)
            and r.attempt == 1
            and opening(r.messages[-1]["content"].strip())
        )

    def display(row, item):
        return IdeaResult(
            offer_id=row.id,
            text=item.text,
            why=(
                "You asked for a different approach."
                if requested
                else "Your latest message described a goal or obstacle. This is a possibility to test, based only on that message."
            ),
            expires_at=item.expires_at,
        )

    with f.locked(principal, scope) as (db, user):
        state, store, r = access(db, user)
        source = guard._source(r)
        topic = subject(r.messages[-1]["content"], r.conversation_id)
        opaque = store.address("topic_stop", [topic])
        binding = fingerprint(user, "idea/" + rid, body)
        if action not in ("think", "show", "another"):
            receipt = store.find("idea_outcome", op)
            if receipt:
                require(store.open(receipt).binding == binding, 409, "operation_reused")
                return IdeaResult(kept=action == "keep")
        if action != "think":
            row, item = selected(store)
            if action == "show":
                if item.shown or store.instant >= item.show_by or not fresh(store, r):
                    return silent
                if not guard.authorize(db, user, r, scope, "ideas", item.claim, op):
                    return silent
                store.save(
                    "idea_offer",
                    item.model_copy(update={"shown": True}),
                    anchor=row.anchor,
                    expected=row.revision,
                )
                return display(row, item)
            require(item.shown and not item.replaced and item.topic == opaque)
            if not requested:
                until = store.instant
                if action == "keep":
                    from ada.shelf import count

                    require(
                        count(store) < 200,
                        409,
                        "shelf_full",
                    )
                    store.save(
                        "kept_idea", KeptIdea(text=item.text, sources=item.sources), anchor=row.id
                    )
                if action == "wrong":
                    until += 30 * DAY
                if action == "not_today":
                    until = until_tomorrow(f, state, store)
                if action in ("bad_timing", "just_answer"):
                    until += 60 * 60 * 1000
                store.save(
                    "idea_outcome",
                    IdeaOutcome(
                        topic=opaque,
                        action=action,
                        until=until,
                        offer=row.id,
                        method=store.address("idea_outcome", [sorted(words(item.text))]),
                        binding=binding,
                        sources=item.sources,
                    ),
                    anchor=op,
                )
                store.save(
                    "idea_offer",
                    item.model_copy(update={"text": "", "previous": [], "replaced": True}),
                    anchor=row.anchor,
                    expected=row.revision,
                )
                guard.observe(
                    store,
                    "ideas",
                    "corrected" if action == "wrong" else "acknowledged",
                    "owner_feedback",
                    item.sources,
                    topic=opaque,
                )
                return IdeaResult(kept=action == "keep")
        now = store.instant
        deadline = now + 6000 if requested else r.finished_at + 6000
        if now >= deadline or not fresh(store, r):
            return silent
        if any(
            o.until > now and (o.action != "wrong" or o.topic == opaque) for o in outcomes(store)
        ):
            return silent
        if requested:
            require(len(item.previous) < 8, 409, "idea_limit")
            claim = item.claim
        else:
            if store.find("turn_extra", rid):
                return silent
            claim = guard.reserve(db, user, r, scope, "ideas", topic, op)
            if not claim:
                return silent

    def prepare(db, user):
        _, s, request = access(db, user)
        require(fresh(s, request) and s.instant < deadline and not guard._stopped(s, opaque))
        slot = s.by_id(claim)
        lease = s.open(slot)
        require(
            lease.state in (("authorized", "rendered") if requested else ("reserved",))
            and lease.producer == "ideas"
            and lease.policy_revision == body.expected_revision
        )
        prior = []
        if requested:
            _, original = selected(s)
            require(original.shown and not original.replaced)
            prior = [*original.previous, original.text]
        return Input(
            "Suggest a fresh method that respects the user's constraints. Return proposal null when a suggestion would not help. "
            "Use one tentative question starting with What if we, Could we, How about or Would it help to. "
            "Use lower case after the opening. No claims, commands, numbers, names, external actions or repetition. "
            "Give source current. Consider only the current statement including any earlier failed attempts. Avoid the listed methods.",
            {"current": request.messages[-1]["content"], "avoid": prior},
            allowed={"current"},
            version=rid,
        )

    def publish(db, user, result):
        _, s, request = access(db, user)

        def reject(outcome):
            guard.observe(s, "ideas", outcome, "model", [source], topic=opaque)
            return silent

        if not result.proposal:
            return reject("abstained")
        text = result.proposal.text
        method = s.address("idea_outcome", [sorted(words(text))])
        if any(o.method == method and o.action != "bad_timing" for o in outcomes(s)):
            return reject("skipped")
        previous = []
        if requested:
            old, prior = selected(s)
            previous = [*prior.previous, prior.text]
            s.save(
                "idea_offer",
                prior.model_copy(update={"text": "", "previous": [], "replaced": True}),
                anchor=old.anchor,
                expected=old.revision,
            )
        proposal = IdeaOffer(
            text=text,
            sources=[source, Ref.record(s.find("said_by", rid))],
            claim=claim,
            show_by=deadline,
            expires_at=s.instant + 300_000,
            topic=opaque,
            revision=body.expected_revision,
            shown=requested,
            previous=previous,
        )
        row = s.save("idea_offer", proposal, anchor=op, group=rid)
        return display(row, proposal) if requested else IdeaResult(offer_id=row.id)

    try:
        return f.generation.run(
            principal,
            scope,
            "ideas",
            body.expected_revision,
            "ideas",
            Suggestion,
            prepare,
            publish,
            validate=validate,
            creative=True,
            automatic=True,
            timeout=max(0.001, (deadline - guard.clock()) / 1000),
            cap=1024,
        )
    except ServiceError as exc:
        outcome = {"provider_timeout": "timeout", "invalid_feature_output": "invalid"}.get(
            exc.code, "invalidated"
        )
        try:
            with f.locked(principal, scope) as (db, user):
                _, store, r = access(db, user)
                guard.observe(store, "ideas", outcome, "model", [source], topic=opaque)
        except ServiceError:
            pass
        return silent
