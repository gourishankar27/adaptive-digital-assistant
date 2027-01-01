"""Measure rival predictions without delegating physical actions to a model."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ada import study_desk
from ada.background import Task
from ada.background_jobs import generate
from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.idle_work import Unit
from ada.records import (
    DAY,
    Data,
    Measurement,
    PredictedRange,
    QuestionBook,
    Records,
    Ref,
    Reversal,
    dependent_rows,
)

NAME = "notebook"
PLAN = "question_book"
OBS = "measurement"
Units = Literal[
    "ms",
    "s",
    "mm",
    "cm",
    "m",
    "m/s",
    "V",
    "mV",
    "A",
    "mA",
    "Hz",
    "kHz",
    "g",
    "kg",
    "%",
    "count",
    "C",
    "rpm",
    "N",
    "deg",
]
SCALE = {
    k: (base, Decimal(scale))
    for base, pairs in (
        ("ms", {"ms": 1, "s": 1000}),
        ("mm", {"mm": 1, "cm": 10, "m": 1000}),
        ("mV", {"mV": 1, "V": 1000}),
        ("mA", {"mA": 1, "A": 1000}),
        ("Hz", {"Hz": 1, "kHz": 1000}),
        ("g", {"g": 1, "kg": 1000}),
    )
    for k, scale in pairs.items()
}


class Prediction(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    metric: str = Field(min_length=2, max_length=70)
    unit: Units
    conditions: str = Field(min_length=4, max_length=140)
    stop: str = Field(min_length=5, max_length=140)
    rivals: list[PredictedRange] = Field(min_length=2, max_length=3)


class Experiment(FeatureWrite):
    action: Literal["predict", "version", "observe", "cite", "withdraw", "remove"]
    book_id: UUID | None = None
    note_id: UUID | None = None
    stamp: UUID | None = None
    question: str | None = Field(None, min_length=5, max_length=200, repr=False)
    conditions: str | None = Field(None, min_length=4, max_length=140)
    origin: str | None = Field(None, max_length=96, repr=False)
    parent: UUID | None = None
    value: str | None = Field(None, pattern=r"^-?[0-9]{1,10}(?:\.[0-9]{1,9})?$")
    unit: Units | None = None
    kind: Literal["observed", "simulator", "reference", "quotation", "summary"] | None = None


class RivalStatus(PredictedRange):
    support: int
    contrary: int


class Entry(BaseModel):
    id: str
    parent: str | None
    root: str
    at: int
    kind: str
    origin: str
    value: str
    unit: str
    withdrawn: bool


class ExperimentView(BaseModel):
    id: str
    stamp: str
    question: str
    edition: int
    current: bool
    study: bool
    automatic: bool
    metric: str
    predicted_at: int
    unit: str
    conditions: str
    stop: str
    rivals: list[RivalStatus]
    independent: int
    outcome: Literal["one", "none", "conflict", "insufficient"]
    obsolete: bool
    entries: list[Entry]
    related: int


class Notebook(BaseModel):
    items: list[ExperimentView]


def clean(s):
    return " ".join(s.casefold().split())


def independent(parents, key):
    trail = set()
    while True:
        require(key in parents and key not in trail and len(trail) < 50, 409, "evidence_cycle")
        trail.add(key)
        if parents[key] is None:
            return key
        key = parents[key]


def convert(v, unit, target):
    base, factor = SCALE.get(unit, (unit, 1))
    other, divisor = SCALE.get(target, (target, 1))
    require(base == other, 422, "different_units")
    return Decimal(v) * factor / divisor


def valid(prediction, info):
    if info and info.evidence.get("conditions", prediction.conditions) != prediction.conditions:
        return False
    # Distinct, finite intervals leave room for a finding that would refute all of them.
    names = set()
    high = None
    for r in sorted(prediction.rivals, key=lambda v: v.low):
        name = clean(r.explanation)
        if not r.explanation.isprintable() or len(name.split()) < 3 or name in names:
            return False
        if r.low >= r.high or (high is not None and r.low <= high):
            return False
        high = r.high
        names.add(name)
    return all(
        s.strip() and s.isprintable()
        for s in (prediction.conditions, prediction.metric, prediction.stop)
    )


def study_source(f, s, key, automatic=False):
    f.require(s.db, s.user, s.scope, "self_study")
    r = s.by_id(key)
    require(r.kind == study_desk.NOTE, 404)
    n = s.open(r)
    plan = s.open(s.by_id(r.group_id))
    require(n.document in {ref.id for ref in plan.sources}, 409, "source_changed")
    require(not automatic or (not plan.paused and plan.topic is None and n.kind == "measurement"))
    study_desk.note_now(s, n)
    return r, n


def reports(s, row, book):
    records = s.read_batch(s.db.scalars(s._rows(OBS).filter_by(group_id=row.id)))
    records.sort(key=lambda t: t[1].seq)
    links = {r.id: n.parent for r, n in records if n.kind != "withdrawal"}
    removed = {n.parent for _, n in records if n.kind == "withdrawal"}
    entries = []
    for r, n in records:
        if n.kind == "withdrawal":
            continue
        root = independent(links, r.id)
        require(n.conditions == book.conditions and n.event_at >= book.event_at)
        entries.append(
            Entry(
                id=r.id,
                root=root,
                parent=n.parent,
                at=n.event_at,
                kind=n.kind,
                origin=n.origin,
                unit=n.unit,
                value=n.value,
                withdrawn=root in removed,
            )
        )
    return records, entries


def review(s, r, b, latest, total):
    records, entries = reports(s, r, b)
    values = [
        convert(x.value, x.unit, b.unit)
        for x in entries
        if not x.withdrawn and x.kind == "observed"
    ]
    counts = []
    for v in b.rivals:
        count = sum(Decimal(str(v.low)) <= val <= Decimal(str(v.high)) for val in values)
        counts.append(RivalStatus(**v.model_dump(), support=count, contrary=len(values) - count))
    best = max(t.support for t in counts)
    outcome = (
        "insufficient"
        if not values
        else "none"
        if not best
        else "one"
        if best == len(values)
        else "conflict"
    )
    return ExperimentView(
        id=r.id,
        stamp=s.address(PLAN, [r.id, latest, [m.id for m, _ in records]]),
        question=b.question,
        study=bool(b.sources),
        automatic=b.automatic,
        metric=b.metric,
        conditions=b.conditions,
        unit=b.unit,
        predicted_at=b.event_at,
        edition=b.edition,
        current=latest == b.edition,
        stop=b.stop,
        rivals=counts,
        independent=len(values),
        outcome=outcome,
        entries=entries,
        obsolete=any(x.withdrawn for x in entries),
        related=total,
    )


def plans(f, s):
    groups = {}
    for r, b in s.available(s.db.scalars(s._rows(PLAN).filter_by(quarantined=False))):
        if b.sources:
            try:
                study_source(f, s, b.sources[0].id)
            except ServiceError as error:
                if error.status in (404, 409, 410):
                    continue
                raise
        groups.setdefault(r.group_id, []).append((r, b))
    return groups


def listing(f, s):
    out = []
    for items in plans(f, s).values():
        latest = max(x.edition for _, x in items)
        for r, x in items:
            out.append(review(s, r, x, latest, len(items)))
    return Notebook(
        items=sorted(out, key=lambda x: (x.predicted_at, x.edition, x.id), reverse=True)
    )


def selected(f, s, body):
    require(body.book_id and body.stamp, 422)
    r = s.by_id(body.book_id)
    require(r.kind == PLAN, 404)
    b = s.open(r)
    if b.sources:
        study_source(f, s, b.sources[0].id)
    siblings = s.read_batch(s.db.scalars(s._rows(PLAN).filter_by(group_id=r.group_id)))
    page = review(s, r, b, max(x.edition for _, x in siblings), len(siblings))
    require(page.stamp == str(body.stamp) and page.current, 409, "notebook_changed")
    return r, b, page


def forecast(f, s, body, auto=False):
    require(
        body.action in ("predict", "version")
        and not any((body.kind, body.origin, body.parent, body.unit, body.value)),
        422,
    )
    context = {}
    if body.action == "version":
        require(
            not body.question
            and not body.note_id
            and body.conditions
            and body.conditions.isprintable(),
            422,
        )
        row, b, page = selected(f, s, body)
        require(clean(body.conditions) != clean(b.conditions) and clean(body.conditions), 422)
        refs = b.sources
        group = row.group_id
        question = b.question
        edition = b.edition + 1
        context["conditions"] = body.conditions
    else:
        require(
            not body.book_id
            and not body.stamp
            and not body.conditions
            and bool(body.question) != bool(body.note_id),
            422,
        )
        refs = []
        group = None
        question = body.question
        edition = 1
        if body.note_id:
            r, n = study_source(f, s, body.note_id, auto)
            if auto:
                require(not s.find("notebook_stop", r.id))
            question = n.question
            refs = [Ref.record(r)]
            context["excerpt"] = n.quote
    require(question and question.isprintable() and question.strip(), 422)
    require(len(list(s.db.scalars(s._rows(PLAN).limit(50)))) < 50, 409, "notebook_capacity")
    context["question"] = question
    tag = s.address(PLAN, [group, edition, str(body.stamp), [x.model_dump() for x in refs]])
    return (
        Input(
            "Suggest 2 or 3 distinct competing explanations. Propose one observable metric both would predict, common conditions, "
            "a clear stop rule and bounded nonoverlapping inclusive numeric intervals in one supported unit. Each must risk being wrong. "
            "Honor supplied conditions. This is a prospective thought experiment only. Never claim a test was run or suggest executing software or controlling devices.",
            context,
            version=tag,
        ),
        refs,
        group,
        edition,
    )


def apply(f, s, body, fence):
    r, b, page = selected(f, s, body)
    if body.action == "remove":
        all_plans = list(s.db.scalars(s._rows(PLAN).filter_by(group_id=r.group_id)))
        deps = dependent_rows(s.db, s.user, s.history, {("record", x.id) for x in all_plans})
        if b.sources and not s.find("notebook_stop", b.sources[0].id):
            s.save("notebook_stop", Data(sources=b.sources), anchor=b.sources[0].id)
        fence()
        s.history.erase(s.db, s.user, [*all_plans, *deps])
        return
    require(not body.question and not body.note_id, 422)
    entries = {x.id: x for x in page.entries}
    seq = len(entries) + sum(v.withdrawn and v.id == v.root for v in entries.values()) + 1
    refs = [Ref.record(r)]
    require(s.instant >= b.event_at, 409, "clock_changed")
    if body.action == "observe":
        require(
            body.kind in ("observed", "simulator") and body.unit and body.value and not body.parent,
            422,
        )
        require(body.conditions == b.conditions, 409, "conditions_changed")
        require(body.origin and body.origin.strip() and body.origin.isprintable(), 422)
        convert(body.value, body.unit, b.unit)
        require(
            all(
                x.withdrawn or x.root != x.id or clean(x.origin) != clean(body.origin)
                for x in page.entries
            ),
            409,
            "same_report",
        )
        kind, value, unit, origin, parent = body.kind, body.value, body.unit, body.origin, None
    else:
        require(body.parent and not any((body.value, body.unit, body.conditions)), 422)
        entry = entries.get(str(body.parent))
        require(entry and not entry.withdrawn, 409, "report_unavailable")
        parent = entry.id
        refs.append(Ref.record(s.by_id(entry.root)))
        if body.action == "withdraw":
            require(not body.kind and not body.origin and entry.id == entry.root, 422)
            kind, value, unit, origin = "withdrawal", "", "", ""
        else:
            require(
                body.kind in ("quotation", "summary", "reference")
                and body.origin
                and body.origin.strip()
                and body.origin.isprintable(),
                422,
            )
            kind, value, unit, origin = body.kind, entry.value, entry.unit, body.origin
            independent({x.id: x.parent for x in page.entries} | {"next": parent}, "next")
    require(kind == "withdrawal" or len(entries) < 100, 409, "measurement_capacity")
    s.save(
        OBS,
        Measurement(
            seq=seq,
            sources=refs,
            origin=origin,
            kind=kind,
            value=value,
            unit=unit,
            conditions=b.conditions,
            parent=parent,
            event_at=s.instant,
        ),
        group=r.id,
        anchor=body.operation_id,
    )


def ground(f, s, key):
    from ada.opinions import CHANGE, Ground, origin

    f.require(s.db, s.user, s.scope, NAME)
    target = s.by_id(key)
    require(target.kind == OBS, 404)
    row = s.by_id(target.group_id)
    b = s.open(row)
    if b.sources:
        study_source(f, s, b.sources[0].id)
    _, entries = reports(s, row, b)
    entry = next(
        (x for x in entries if x.id == target.id and not x.withdrawn and x.kind == "observed"), None
    )
    require(entry, 404, "no_argument")
    basis = f"{b.metric} measured {entry.value} {entry.unit} under {b.conditions}"
    return Ground(
        "empirical",
        b.question,
        basis,
        [Ref.record(target), Ref.record(row)],
        s.address(CHANGE, sorted(origin(basis))),
        entry.at,
        NAME,
    )


def routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/notebook"

    def store(db, user, sid):
        return Records(f.history, db, user, sid, instant=f.idle.clock())

    def run(sid, body, owner, principal=None, window=None):
        automatic = window is not None

        def prepare(db, user):
            return forecast(f, store(db, user, sid), body, automatic)[0]

        def publish(db, user, result):
            s = store(db, user, sid)
            info, refs, group, edition = forecast(f, s, body, automatic)
            require(s.user.data_epoch == body.epoch)
            plan = QuestionBook(
                question=info.evidence["question"],
                metric=result.metric,
                unit=result.unit,
                stop=result.stop,
                conditions=body.conditions or result.conditions,
                rivals=result.rivals,
                edition=edition,
                automatic=automatic,
                event_at=s.instant,
                sources=refs,
            )
            s.save(PLAN, plan, group=group, anchor=body.operation_id)
            if not automatic:
                s.save(
                    "memory_receipt",
                    Reversal(binding=fingerprint(user, path, body)),
                    anchor=body.operation_id,
                )
                return listing(f, s)

        if automatic:
            unit = Unit(
                "study",
                NAME,
                str(body.operation_id),
                window.start,
                window.end,
                body.expected_revision,
            )
            return generate(
                f,
                owner,
                sid,
                unit,
                window,
                "forecast",
                Prediction,
                prepare,
                publish,
                validate=valid,
            )
        return f.generation.run(
            principal,
            sid,
            NAME,
            body.expected_revision,
            "forecast",
            Prediction,
            prepare,
            publish,
            validate=valid,
        )

    @api.get(path, response_model=Notebook)
    def notebook(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, NAME)
            return listing(f, store(db, user, sid))

    @api.post(path, response_model=Notebook)
    def experiment(scope_id: UUID, body: Experiment, principal=auth):
        sid = str(scope_id)
        with f.protected_change(principal, sid, erases=body.action == "remove") as (
            db,
            user,
            fence,
        ):
            st = f.require(db, user, sid, NAME, revision=body.expected_revision)
            require(st.epoch == body.epoch)
            s = store(db, user, sid)
            bind = fingerprint(user, path, body)
            if old := s.find("memory_receipt", body.operation_id):
                require(s.open(old).binding == bind)
                return listing(f, s)
            if body.action not in ("predict", "version"):
                apply(f, s, body, fence)
                s.save("memory_receipt", Reversal(binding=bind), anchor=body.operation_id)
                return listing(f, s)
            forecast(f, s, body)
        return run(sid, body, principal.owner, principal)

    def scheduled(s, state):
        if not any(t.feature == "self_study" and t.effective for t in state.features):
            return
        books = plans(f, s)
        if len(books) >= 50:
            return
        seen = {b.sources[0].id for items in books.values() for _, b in items if b.sources}
        if any(
            b.automatic and s.instant - b.event_at < 7 * DAY
            for items in books.values()
            for _, b in items
        ):
            return
        for p, plan in study_desk.rows(s):
            if plan.paused or plan.topic is not None:
                continue
            for r, n in study_desk.notes(s, p.id):
                if n.kind != "measurement" or r.id in seen or s.find("notebook_stop", r.id):
                    continue
                op = s.address(PLAN, ["study", r.id, r.revision])
                body = Experiment(
                    operation_id=op,
                    action="predict",
                    expected_revision=state.revision,
                    epoch=state.epoch,
                    note_id=r.id,
                )
                try:
                    forecast(f, s, body, True)
                except ServiceError:
                    continue
                owner, sid = s.user.id, s.scope
                return Task("study", NAME, op, lambda w: run(sid, body, owner, window=w))

    f.positions.sources[NAME] = ground
    f.background.providers[NAME] = scheduled
