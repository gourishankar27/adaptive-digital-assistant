"""Owner-selected retrieval checks. The answer and evaluation context stay in RAM."""

import re
from types import SimpleNamespace
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.forget import material
from ada.history_models import HistoryRecord as Row
from ada.idle_work import Unit, Window
from ada.models import Claim, Conversation, SourceVersion, now_ms
from ada.personality import IDENTITY_PROMPT_VERSION, build_prompt
from ada.providers import Completion, ProviderError
from ada.records import DAY, MemoryQuestion, MemoryResult, Records, Ref, Reversal, dependent_rows
from ada.retrieval import plan_query, response_citations
from ada.sureness import detail

NAME = "memory_test"
Q = "memory_question"
R = "memory_result"
MAX = 24


class TrialAction(FeatureWrite):
    action: Literal["approve", "retire", "run"]
    target: UUID
    stamp: UUID | None = None
    question: str = Field("", max_length=240)
    expected: str = Field("", max_length=512)


class Draft(BaseModel):
    claim: UUID
    stamp: UUID
    question: str
    expected: str
    quote: str


class TestLine(Draft):
    id: UUID
    nights: list[str]
    attempts: list[str]
    regression: bool


class Checks(BaseModel):
    scope_id: UUID
    day: int
    items: list[TestLine]
    draft: Draft | None = None


def verified(s, k):
    info = detail(s, k)
    require(info.can_confirm, 409, "review_conflicts")
    fact = s.db.scalar(select(Claim).filter_by(owner_id=s.user.id, scope_id=s.scope, id=k))
    require(
        0 < len(fact.value.strip()) <= 512 and not re.search(r"[\r\n\[\]]", fact.value),
        422,
        "unsupported_answer",
    )
    return fact


def proposal(s, fact):
    name = fact.subject
    predicate = fact.predicate.replace("_", " ")
    text = f"What is the {predicate} for {name}?"
    return Draft(
        claim=fact.id,
        stamp=s.address(Q, [material(fact)]),
        question=text[:240],
        expected=fact.value,
        quote=fact.quote,
    )


def resolve(s, key):
    row = s.by_id(key)
    require(row.kind == Q and not row.quarantined, 404, "question_retired")
    fact = verified(s, row.anchor)
    item = s.open(row)
    require(item.stamp == material(fact), 404, "question_retired")
    return row, item, fact


def history(s, row):
    today = s.instant // DAY
    rows = s.db.scalars(
        s._rows(R)
        .where(
            Row.group_id == row.id,
            Row.quarantined.is_(False),
            Row.created_at > s.instant - 90 * DAY,
        )
        .order_by(Row.created_at.desc())
        .limit(90)
    ).all()
    return [result for _, result in s.read_batch(rows) if result.day <= today]


def active(s):
    for row in s.db.scalars(
        s._rows(Q).filter_by(quarantined=False).order_by(Row.created_at, Row.id)
    ):
        try:
            yield resolve(s, row.id)
        except ServiceError as exc:
            if exc.status not in (404, 409, 422):
                raise


def describe(s, claim=None):
    day = s.instant // DAY
    items = []
    for row, item, fact in active(s):
        entries = history(s, row)
        by_day = {r.day: r.stages[-1] for r in entries}
        items.append(
            TestLine(
                id=row.id,
                claim=fact.id,
                question=item.question,
                stamp=s.address(Q, [row.id, row.revision, item.stamp]),
                expected=fact.value,
                quote=fact.quote,
                nights=[by_day.get(day - i, "gap") for i in range(14)],
                attempts=entries[0].stages if entries else [],
                regression=bool(entries and entries[0].regression and entries[0].day >= day - 1),
            )
        )
    return Checks(
        scope_id=s.scope,
        day=day,
        items=items,
        draft=proposal(s, verified(s, claim)) if claim else None,
    )


def replay(s, body):
    if body is None:
        return False
    prior = s.find("memory_receipt", body.operation_id)
    if prior:
        require(s.open(prior).binding == fingerprint(s.user, s.scope + "/test", body))
    return bool(prior)


def receipt(s, body):
    if body:
        s.save(
            "memory_receipt",
            Reversal(binding=fingerprint(s.user, s.scope + "/test", body)),
            anchor=body.operation_id,
        )


def edit(s, body, fence):
    if replay(s, body):
        return
    key = str(body.target)
    if body.action == "approve":
        fact = verified(s, key)
        d = proposal(s, fact)
        require(d.stamp == body.stamp and d.expected == body.expected)
        question = body.question.strip()
        require(
            question
            and all(c.isprintable() for c in question)
            and plan_query(question)["time_mode"] == "current",
            422,
            "invalid_question",
        )
        require(not s.find(Q, key), 409, "already_approved")
        require(sum(1 for _ in active(s)) < MAX, 409, "test_capacity")
        version = s.db.get(SourceVersion, fact.source_version_id)
        refs = [
            Ref(kind="claim", id=key),
            Ref(kind="version", id=version.id, revision=version.version),
        ]
        s.save(Q, MemoryQuestion(question=question, stamp=material(fact), sources=refs), anchor=key)
    else:
        row, item, _ = resolve(s, key)
        require(s.address(Q, [row.id, row.revision, item.stamp]) == str(body.stamp))
        linked = dependent_rows(s.db, s.user, s.history, {("record", row.id)})
        fence()
        s.history.erase(s.db, s.user, [*linked, row])
    receipt(s, body)


def grade(trace, k, value, answer):
    if not any(r["claim_id"] == k for r in trace["candidates"]):
        return "retrieval"
    selected = trace["selected"]
    if not any(r["claim_id"] == k for r in selected):
        return "selection"
    cites, unknown = response_citations(answer, SimpleNamespace(selected=selected))
    if unknown or len(cites) != 1 or cites[0]["claim_id"] != k or cites[0].get("conflict"):
        return "citation"
    # Exact short answers rule out negation, contrary clauses and value-only substring matches.
    response = re.sub(r"\[M\d+\]", "", answer).strip()
    return "pass" if response == value or response.removesuffix(".").rstrip() == value else "answer"


def regression(prior, stages):
    return (
        len(stages) == 2
        and stages[-1] != "pass"
        and len(prior) >= 2
        and all(p.stages[-1] == "pass" for p in prior[:2])
    )


def offer(b):
    from ada.moves import Target

    if NAME in b.enabled:
        for row, _, _ in active(b.store):
            results = history(b.store, row)
            if results and results[0].regression and results[0].day >= b.now // DAY - 1:
                yield Target(
                    NAME,
                    row.id,
                    results[0].day,
                    "Review a possible recall regression",
                    suggestion=True,
                    parent=Ref.record(row),
                    group="today",
                )


def answer(chat, messages, lease):
    try:
        for part in chat.provider.stream(messages, lease.cancel):
            require(not lease.cancel.is_set(), 409, "idle_interrupted")
            if isinstance(part, Completion) and part.text and len(part.text.encode()) <= 16384:
                return part.text
    except ProviderError:
        raise ServiceError(503, "feature_provider_unavailable") from None
    require(not lease.cancel.is_set(), 409, "idle_interrupted")
    raise ServiceError(503, "feature_provider_unavailable")


class Trials:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms

    def store(self, db, user, sid):
        return Records(self.f.history, db, user, sid, instant=self.clock())

    def run(self, principal, sid, key, body=None, *, owner=None, window=None):
        f = self.f
        owner = principal.owner if principal else owner
        with f.locked(principal, sid, owner=owner) as (db, user):
            state = f.require(
                db,
                user,
                sid,
                NAME,
                revision=body.expected_revision if body else None,
                background=True,
            )
            require(not body or body.epoch == state.epoch)
            s = self.store(db, user, sid)
            if replay(s, body):
                return
            row, item, fact = resolve(s, key)
            day = s.instant // DAY
            address = s.address(R, [row.id, day])
            if s.find(R, address):
                return
            q = (
                item.question
                + " Answer with only the exact stored value followed by its [M] citation."
            )
            tick = f.idle.clock()
            window = window or Window(s.address("idle_run", [NAME, day]), tick, tick + 60000, MAX)
            unit = Unit("tests", NAME, address, tick, window.end, state.revision)
        lease = f.idle.claim(owner, sid, unit, window)
        chat = f.chat
        acquired = False
        try:
            acquired = chat.capacity.acquire(blocking=False)
            require(acquired, 503, "generation_capacity_busy")
            eid = str(uuid4())
            conv = Conversation(
                id=eid,
                owner_id=owner,
                scope_id=sid,
                prompt_version=IDENTITY_PROMPT_VERSION,
                system_prompt=build_prompt({"name": "ADA"}, version=IDENTITY_PROMPT_VERSION),
            )

            def capture(db, user, prepared):
                f.require(db, user, sid, NAME, revision=state.revision, background=True)
                f.idle._current(db, user, lease)
                s = self.store(db, user, sid)
                checked, current, fact = resolve(s, key)
                require(
                    current == item and user.data_epoch == state.epoch and s.instant // DAY == day
                )
                require(not s.find(R, address) and not lease.cancel.is_set())
                messages, trace, _ = chat._context(db, conv, q, None, True, prepared=prepared)
                require(
                    not any(
                        c.get("conflict") for c in trace["selected"] if c["claim_id"] == fact.id
                    ),
                    409,
                    "review_conflicts",
                )
                return s, checked, fact, messages, trace

            stages = []
            first = None
            for attempt in range(2):
                require(not lease.cancel.is_set(), 409, "idle_interrupted")
                prepared = chat.semantic.prepare(q, admitted=True)
                require(
                    prepared.diagnostic.get("state") != "degraded",
                    503,
                    "feature_provider_unavailable",
                )
                with f.locked(principal, sid, owner=owner) as (db, user):
                    _, _, fact, messages, trace = capture(db, user, prepared)
                    k, value = fact.id, fact.value
                    if stages:
                        require(trace["selected"] == first)
                    first = trace["selected"]
                response = answer(chat, messages, lease)
                stages.append(grade(trace, k, value, response))
                if stages[-1] == "pass":
                    break
            with f.locked(principal, sid, owner=owner) as (db, user):

                def commit(db, user):
                    s, row, _, _, fresh = capture(db, user, prepared)
                    require(
                        fresh["selected"] == trace["selected"]
                        and fresh["candidates"] == trace["candidates"]
                    )
                    lost = regression(history(s, row), stages)
                    s.save(
                        R,
                        MemoryResult(
                            day=day,
                            stages=stages,
                            regression=lost,
                            evaluation=eid,
                            sources=[Ref.record(row)],
                        ),
                        anchor=address,
                        group=row.id,
                    )
                    receipt(s, body)

                f.idle.finish_in(db, user, lease, commit)
        except Exception as exc:
            try:
                f.idle.abandon(
                    lease,
                    "failed"
                    if isinstance(exc, ServiceError) and exc.status >= 500
                    else "cancelled",
                )
            except ServiceError:
                pass
            raise
        finally:
            if acquired:
                chat.capacity.release()
            f.idle._remove(lease)


def trial_routes(api, f, auth):
    f.trials = Trials(f)
    f.move_sources[NAME] = offer

    @api.get("/v1/scopes/{scope_id}/memory/tests", response_model=Checks)
    def get_questions(scope_id: UUID, claim: UUID | None = None, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, NAME)
            return describe(f.trials.store(db, user, sid), str(claim) if claim else None)

    @api.post("/v1/scopes/{scope_id}/memory/tests", response_model=Checks)
    def review_question(scope_id: UUID, body: TrialAction, principal=auth):
        sid = str(scope_id)
        if body.action == "run":
            f.trials.run(principal, sid, str(body.target), body)
        with f.protected_change(principal, sid, erases=body.action == "retire") as (
            db,
            user,
            fence,
        ):
            state = f.require(db, user, sid, NAME, revision=body.expected_revision)
            require(body.epoch == state.epoch)
            s = f.trials.store(db, user, sid)
            if body.action != "run":
                edit(s, body, fence)
            return describe(s)
