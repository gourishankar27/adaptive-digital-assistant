"""Separate study for the assistant. No access to personal practice, unrelated files or tools."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ada.background import Task
from ada.background_jobs import generate
from ada.errors import ServiceError
from ada.evidence import content_hash
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.idle_work import Unit, Window
from ada.models import DocumentChunk, DocumentUpload
from ada.reading_desk import current
from ada.records import DAY, ReadingPlan, Records, Ref, Reversal, StudyNote, dependent_rows

FEATURE = "self_study"
PLAN = "study_plan"
NOTE = "study_note"
STAGES = ("predict", "read", "exam")


class Change(FeatureWrite):
    action: Literal["create", "revise", "pause", "resume", "advance", "direction", "remove"]
    plan_id: UUID | None = None
    stamp: UUID | None = None
    topic: str | None = Field(None, min_length=1, max_length=96)
    versions: list[UUID] = Field(default_factory=list, max_length=100)


class Entry(BaseModel):
    id: UUID
    version: UUID
    ordinal: int
    start: int
    end: int
    quote: str
    kind: str
    question: str
    prediction: str
    inference: str
    uncertainty: str
    verdict: str
    score: int
    tested: int
    recall: int
    corrects: UUID | None
    argument: bool


class Plan(BaseModel):
    id: UUID
    stamp: UUID
    topic: str | None
    versions: list[UUID]
    filenames: list[str]
    cursors: list[int]
    paused: bool
    stage: str
    due: int
    ready: bool
    slower: bool
    review_due: bool
    prediction: str
    question: str
    method: str
    notes: list[Entry]
    affected: int = 0


class Plans(BaseModel):
    items: list[Plan]
    background: bool


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Direction(Strict):
    method: Literal["forward", "recall", "revisit", "connect", "rest"]
    document: int = Field(ge=0, le=99)
    prediction: str = Field(min_length=2, max_length=180)
    question: str = Field(min_length=2, max_length=180)
    recall: list[str] = Field(max_length=2)


class Reading(Strict):
    quote: str = Field(min_length=1, max_length=160)
    kind: Literal["claim", "measurement", "narrative"]
    inference: str = Field(min_length=1, max_length=410)
    uncertainty: str = Field(min_length=1, max_length=170)
    verdict: Literal["supported", "contradicted", "unresolved"]


class Exam(Strict):
    answers: list[str] = Field(min_length=3, max_length=3)


def exam(passage, salt):
    # Independent cloze construction. The writer never receives this selection.
    tokens = list(re.finditer(r"[^\W_]+", passage, re.UNICODE))
    if len(tokens) < 3:
        tokens = list(re.finditer(r"[^\W_]", passage, re.UNICODE))
    unique = {}
    for m in tokens:
        if 0 < len(m[0]) <= 60:
            unique.setdefault(m[0].casefold(), m)
    ordered = sorted(unique.values(), key=lambda m: content_hash(f"{salt}/{m.start()}"))
    if len(ordered) < 3:
        return []
    selected = sorted(ordered[:3], key=lambda m: m.start())
    masked = passage
    for i, m in reversed(list(enumerate(selected))):
        masked = masked[: m.start()] + f"[gap {i + 1}]" + masked[m.end() :]
    questions = []
    for i, m in enumerate(selected):
        at = masked.index(f"[gap {i + 1}]")
        questions.append(
            (
                dict(
                    start=m.start(),
                    end=m.end(),
                    gap=i + 1,
                    prompt=masked[max(0, at - 65) : at + 70],
                ),
                m[0],
            )
        )
    return questions


def score(questions, answers, text):
    require(
        len(questions) == len(answers)
        and all(key and text[q["start"] : q["end"]] == key for q, key in questions),
        409,
        "invalid_assessment",
    )
    return sum(
        k.casefold() == a.strip().casefold() for (_, k), a in zip(questions, answers, strict=True)
    )


def passage(s, version, ordinal):
    v, _ = current(s.db, s.user.id, s.scope, version, s.instant)
    row = s.db.scalar(
        select(DocumentChunk).filter_by(
            owner_id=s.user.id, scope_id=s.scope, source_version_id=version, ordinal=ordinal
        )
    )
    require(
        row
        and row.content_hash == v.content_hash
        and v.content[row.span_start : row.span_end] == row.quote
        and content_hash(row.quote) == row.quote_hash
        and len(row.quote.encode()) <= 6000,
        409,
        "invalid_assessment",
    )
    return row


def files(s, p):
    docs = []
    for source in p.sources:
        _, ref = current(s.db, s.user.id, s.scope, source.id, s.instant)
        require(source == ref, 409, "source_changed")
        doc = s.db.scalar(
            select(DocumentUpload).filter_by(
                owner_id=s.user.id, scope_id=s.scope, source_version_id=source.id
            )
        )
        docs.append(doc)
    return docs


def rows(s):
    return s.available(s.db.scalars(s._rows(PLAN).filter_by(quarantined=False)))


def notes(s, key):
    results = s.available(s.db.scalars(s._rows(NOTE).filter_by(group_id=key, quarantined=False)))
    return sorted(results, key=lambda pair: pair[1].sequence, reverse=True)


def note_now(s, note):
    row = passage(s, note.document, note.ordinal)
    start = note.start - row.span_start
    require(
        start >= 0
        and row.quote[start : start + len(note.quote)] == note.quote
        and note.end == note.start + len(note.quote)
    )
    return row


def technical(note):
    from ada.opinions import argument

    return argument(note.quote)


def ground(f, s, key):
    from ada.opinions import CHANGE, Ground, origin

    f.require(s.db, s.user, s.scope, FEATURE)
    row = s.by_id(key)
    require(row.kind == NOTE)
    x = s.open(row)
    plan = s.open(s.by_id(row.group_id))
    require(x.document in {v.id for v in plan.sources}, 404, "no_argument")
    note_now(s, x)
    triple = technical(x)
    if not triple and f.readings.enabled and x.interpretation.strip() and x.quote.strip():
        triple = ("empirical", x.interpretation, x.quote)
    require(triple is not None, 404, "no_argument")
    category, claim, basis = triple
    return Ground(
        category,
        claim,
        basis,
        [Ref.record(row), *x.sources],
        s.address(CHANGE, sorted(origin(basis))),
        row.created_at,
        "study",
    )


def linked(s, commitment):
    try:
        row = s.by_id(commitment.target)
        require(row.kind == PLAN)
        files(s, s.open(row))
        for r, x in notes(s, row.id):
            if r.created_at > commitment.event_at and x.score == 3:
                note_now(s, x)
                return "completed", r.id
    except ServiceError:
        return "changed", None
    return "planned", None


def item(s, r, p, detail=False):
    stale = False
    try:
        docs = files(s, p)
    except ServiceError as error:
        if error.status not in (404, 409, 410):
            raise
        docs = []
        stale = True
    output = []
    if not stale and detail:
        for nr, n in notes(s, r.id)[:32]:
            if n.document not in {v.id for v in p.sources}:
                continue
            try:
                note_now(s, n)
            except ServiceError:
                continue
            output.append(
                Entry(
                    id=nr.id,
                    version=n.document,
                    inference=n.interpretation,
                    argument=bool(n.interpretation.strip() and n.quote.strip() or technical(n)),
                    **{k: v for k, v in n.model_dump().items() if k != "version"},
                )
            )
    review = s.instant >= p.review
    return Plan(
        id=r.id,
        stamp=stamp(s, r),
        topic=p.topic,
        paused=p.paused,
        versions=[x.id for x in p.sources],
        filenames=[d.filename for d in docs],
        cursors=p.cursors,
        stage="stale" if stale else p.stage,
        ready=not stale and not p.paused and p.stage in STAGES and p.due <= s.instant,
        due=p.due,
        slower=p.failures >= 2,
        review_due=review,
        question="" if stale else p.question,
        prediction="" if stale else p.prediction,
        method=p.method,
        notes=output,
        affected=p.sequence,
    )


def stamp(s, r):
    return s.address(PLAN, [r.id, r.revision])


def listing(s, state):
    return Plans(
        items=[item(s, r, p, True) for r, p in rows(s)],
        background=not state.pause_background
        and any(i.feature == "background" and i.effective for i in state.features),
    )


def reviewed(s, body):
    require(body.plan_id and body.stamp, 422)
    r = s.by_id(body.plan_id)
    require(r.kind == PLAN and stamp(s, r) == str(body.stamp), 409, "plan_changed")
    return r, s.open(r)


def manage(s, body, fence):
    action = body.action
    if action == "create":
        require(not body.plan_id and not body.stamp, 422)
        r = p = None
    else:
        r, p = reviewed(s, body)
    if action in ("create", "revise"):
        require(
            body.versions
            and len(set(body.versions)) == len(body.versions)
            and (body.topic is None or (body.topic.strip() and body.topic.isprintable())),
            422,
        )
        count = sum((x.topic is None) == (body.topic is None) for other, x in rows(s) if other != r)
        require(count < (1 if body.topic is None else 2), 409, "study_capacity")
        refs = [current(s.db, s.user.id, s.scope, k, s.instant)[1] for k in body.versions]
        value = ReadingPlan(
            sources=refs,
            topic=body.topic,
            cursors=[1] * len(refs),
            due=s.instant,
            review=s.instant + 7 * DAY,
            event_at=s.instant,
            sequence=p.sequence if p else 0,
        )
    else:
        require(not body.versions and not body.topic, 422)
        if action == "remove":
            targets = [r, *s.db.scalars(s._rows(NOTE).filter_by(group_id=r.id))]
            deps = dependent_rows(s.db, s.user, s.history, {("record", q.id) for q in targets})
            fence()
            s.history.erase(s.db, s.user, [*targets, *deps])
            return
        if action == "direction":
            value = p.model_copy(update=dict(review=s.instant + 7 * DAY))
        else:
            require(action in ("pause", "resume"))
            value = p.model_copy(update=dict(paused=action == "pause"))
    s.save(PLAN, value, anchor=r.anchor if r else None, expected=r.revision if r else 0)


def selected(p):
    return p.sources[p.selected].id, p.cursors[p.selected]


def check_text(result, info):
    if isinstance(result, Exam):
        return all(len(x) <= 90 for x in result.answers)
    if isinstance(result, Direction):
        return bool(
            result.document in info.evidence["choices"]
            and len(result.recall) == len(info.evidence["recall"])
            and all(len(x) <= 90 for x in result.recall)
            and "?" in result.question
            and all(t.isprintable() for t in (result.question, result.prediction))
        )
    q = result.quote
    return bool(
        q.strip()
        and info.evidence["passage"].count(q) == 1
        and (result.kind != "measurement" or any(c.isdigit() for c in q))
        and not re.search(r'["“”`]', result.inference + result.uncertainty)
        and sum(
            len(v.split())
            for v in [
                q,
                result.inference,
                result.uncertainty,
                info.evidence["question"],
                info.evidence["prediction"],
            ]
        )
        <= 150
    )


def prior_exam(s, r):
    approved = {v.id for v in s.open(r).sources}
    recent = [(nr, n) for nr, n in notes(s, r.id) if n.document in approved]
    if not recent:
        return [], ""
    latest = recent[0][1]
    try:
        text = note_now(s, latest).quote
    except ServiceError:
        return [], ""
    return exam(text, latest.sequence)[:2], text


def load(s, key, ticket):
    row = s.by_id(key)
    require(row.kind == PLAN and stamp(s, row) == ticket, 409, "plan_changed")
    p = s.open(row)
    require(not p.paused and p.due <= s.instant and p.stage in STAGES, 409, "study_rest")
    try:
        docs = files(s, p)
    except ServiceError as exc:
        raise ServiceError(409, "source_changed") from exc
    return row, p, docs


def context(s, key, ticket):
    r, p, docs = load(s, key, ticket)
    if p.stage == "predict":
        questions, _ = prior_exam(s, r)
        choices = [i for i, d in enumerate(docs) if p.cursors[i] <= d.chunk_count]
        # Rotate large lists instead of exceeding the prompt budget.
        if len(choices) > 8:
            head = p.sequence % len(choices)
            choices = (choices[head:] + choices[:head])[:8]
        if p.failures:
            choices = [p.selected]
        return Input(
            "Choose an approved document by zero-based index. Answer previous gaps in order without keys. "
            "Choose forward reading, recall, revisiting an error, a connection or rest. Choose an original question ending in ? and predict before reading. "
            "Respect the owner's topic if present. Use method, document, question, prediction, recall.",
            {
                "topic": p.topic,
                "choices": choices,
                "titles": [docs[i].filename[:64] for i in choices],
                "retry": p.failures,
                "recall": [q for q, k in questions],
            },
            version=ticket,
        )
    doc, ordinal = selected(p)
    part = passage(s, doc, ordinal)
    if p.stage == "read":
        method = {
            "recall": "Explain what the prior recall got wrong. Do not invent absent observations.",
            "revisit": "Challenge the prior estimate using the new excerpt.",
            "connect": "Compare the prior question with this observation, stating the proposed connection as an inference.",
        }.get(p.method, "Read forward.")
        earlier = next(
            (n.question for _, n in notes(s, r.id) if n.document in {v.id for v in p.sources}), None
        )
        return Input(
            method
            + " "
            + "Test the prediction against this passage. Return one exact short quote, kind, verdict, inference and a specific uncertainty. "
            "Distinguish a measured value from a claim or narrative. Do not quote in the inference. Keep the whole note under 150 words.",
            {
                "passage": part.quote,
                "question": p.question,
                "prediction": p.prediction,
                "prior_question": earlier if p.method in ("recall", "revisit", "connect") else None,
                "previous_correct": p.recall,
                "previous_count": p.tested,
            },
            version=ticket,
        )
    keys = exam(part.quote, p.sequence + 1)
    require(len(keys) == 3, 409, "invalid_assessment")
    explanation = p.interpretation
    for _, answer in keys:
        explanation = re.sub(re.escape(answer), "[…]", explanation, flags=re.I)
    return Input(
        "Fill the three numbered gaps from memory in order. Use one exact source token for each. Return answers only.",
        {"questions": [q for q, k in keys], "explanation": explanation},
        version=ticket,
    )


def apply_stage(s, key, ticket, result):
    r, p, docs = load(s, key, ticket)
    updates = {"event_at": s.instant}
    if isinstance(result, Direction):
        previous, text = prior_exam(s, r)
        updates.update(
            method=result.method,
            question=result.question,
            prediction=result.prediction,
            selected=result.document,
            tested=len(previous),
            recall=score(previous, result.recall, text),
        )
        if result.method == "rest":
            updates.update(due=s.instant + DAY)
        else:
            part = passage(s, p.sources[result.document].id, p.cursors[result.document])
            updates.update(stage="read" if exam(part.quote, p.sequence + 1) else "invalid")
    elif isinstance(result, Reading):
        updates.update(
            stage="exam",
            quote=result.quote,
            kind=result.kind,
            interpretation=result.inference,
            uncertainty=result.uncertainty,
            verdict=result.verdict,
        )
    else:
        version, ordinal = selected(p)
        part = passage(s, version, ordinal)
        seq = p.sequence + 1
        keys = exam(part.quote, seq)
        require(len(keys) == 3, 409, "invalid_assessment")
        grade = score(keys, result.answers, part.quote)
        start = part.span_start + part.quote.index(p.quote)
        prior = next(
            (
                nr.id
                for nr, n in notes(s, r.id)
                if n.document == version and n.ordinal == ordinal and n.score < 3
            ),
            None,
        )
        s.save(
            NOTE,
            StudyNote(
                sources=[p.sources[p.selected]],
                event_at=s.instant,
                sequence=seq,
                document=version,
                ordinal=ordinal,
                start=start,
                end=start + len(p.quote),
                quote=p.quote,
                kind=p.kind,
                question=p.question,
                prediction=p.prediction,
                interpretation=p.interpretation,
                uncertainty=p.uncertainty,
                verdict=p.verdict,
                score=grade,
                recall=p.recall,
                tested=p.tested,
                corrects=prior if grade == 3 else None,
            ),
            group=r.id,
        )
        cursors = p.cursors.copy()
        if grade == 3:
            cursors[p.selected] += 1
            failures = delay = 0
        else:
            delay = (1, 3, 7, 16)[min(3, p.failures)]
            failures = p.failures + 1
        finished = all(cursors[i] > d.chunk_count for i, d in enumerate(docs))
        updates.update(
            stage="finished" if finished else "predict",
            cursors=cursors,
            sequence=seq,
            failures=failures,
            due=s.instant + delay * DAY,
            quote="",
            interpretation="",
            uncertainty="",
        )
    s.save(PLAN, p.model_copy(update=updates), anchor=r.anchor, expected=r.revision)


def routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/study-plans"

    def store(db, user, sid):
        return Records(f.history, db, user, sid, instant=f.idle.clock())

    @api.get(path, response_model=Plans)
    def study_plans(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, FEATURE)
            return listing(store(db, user, sid), state)

    def run(owner, sid, revision, key, ticket, stage, w, principal=None, body=None):
        unit = Unit("study", FEATURE, ticket, w.start, w.end, revision)

        def prepare(db, user):
            return context(store(db, user, sid), key, ticket)

        def finish(db, user, res):
            s = store(db, user, sid)
            state = f.require(db, user, sid, FEATURE, revision=revision)
            apply_stage(s, key, ticket, res)
            if body:
                s.save(
                    "memory_receipt",
                    Reversal(binding=fingerprint(user, path, body)),
                    anchor=body.operation_id,
                )
                return listing(s, state)

        model = {"predict": Direction, "read": Reading, "exam": Exam}[stage]
        if w.automatic:
            return generate(
                f,
                owner,
                sid,
                unit,
                w,
                "study_" + stage,
                model,
                prepare,
                finish,
                validate=check_text,
                creative=stage == "predict",
            )
        from ada.background_jobs import reservation

        with reservation(f, owner, sid, unit, w) as claim:
            return f.generation.run(
                principal,
                sid,
                FEATURE,
                revision,
                "study_" + stage,
                model,
                prepare,
                lambda db, user, result: f.idle.finish_in(
                    db, user, claim, lambda db, user: finish(db, user, result)
                ),
                validate=check_text,
                background=True,
                creative=stage == "predict",
                cancel=claim.cancel,
            )

    @api.post(path, response_model=Plans)
    def plan(scope_id: UUID, body: Change, principal=auth):
        sid = str(scope_id)
        with f.protected_change(principal, sid, erases=body.action == "remove") as (
            db,
            user,
            fence,
        ):
            state = f.require(db, user, sid, FEATURE, revision=body.expected_revision)
            require(body.epoch == state.epoch)
            s = store(db, user, sid)
            bind = fingerprint(user, path, body)
            if old := s.find("memory_receipt", body.operation_id):
                require(s.open(old).binding == bind)
                return listing(s, state)
            if body.action != "advance":
                manage(s, body, fence)
                s.save("memory_receipt", Reversal(binding=bind), anchor=body.operation_id)
                return listing(s, state)
            row, value = reviewed(s, body)
            key, ticket = row.id, stamp(s, row)
            load(s, key, ticket)
            now = s.instant
            w = Window(s.address("idle_run", [FEATURE, now // DAY]), now, now + 60000, 10)
        return run(
            principal.owner, sid, state.revision, key, ticket, value.stage, w, principal, body
        )

    def scheduled(s, state):
        for r, p in sorted(rows(s), key=lambda x: (x[1].due, x[1].event_at, x[0].id)):
            if p.paused or p.stage not in STAGES or s.instant < p.due:
                continue
            try:
                files(s, p)
            except ServiceError:
                continue
            owner, sid, key, token = s.user.id, s.scope, r.id, stamp(s, r)
            return Task(
                "study",
                FEATURE,
                token,
                lambda w: run(owner, sid, state.revision, key, token, p.stage, w),
            )

    f.background.providers[FEATURE] = scheduled
    f.positions.sources["study"] = ground
    f.commitments.links["study"] = linked
