"""Owner-only, blinded pairs. Each arm receives a new synthetic packet."""

import hashlib
import secrets
import time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from ada.blind import (
    DECK,
    DIGEST,
    POLICIES,
    Answer,
    Brief,
    absolute,
    brief_packet,
    packet,
    phase,
    summarize,
    supports,
)
from ada.features import FeatureWrite, fingerprint, require
from ada.history import canonical
from ada.history_models import HistoryRecord as Row
from ada.models import now_ms
from ada.records import DAY, CompareRun, GoalObservation, Records, Reversal, dependent_rows

RUN = "compare_run"
TRIAL = "goal_observation"
Choice = Literal["left", "right", "both", "neither"]
Measure = Literal["overall", "originality", "usefulness", "support", "keep", "timing"]
Signal = Literal["progress", "helpful", "missed", "surprise", "bad_timing", "good_timing"]
Mode = Literal["frozen", "ranked", "brief"]


class Action(FeatureWrite):
    action: Literal["pair", "score", "retire", "start", "mark", "end"]
    index: int = Field(0, ge=0, lt=120, strict=True)
    mode: Mode = "frozen"
    target: UUID | None = None
    stamp: UUID | None = None
    choice: Choice | None = None
    measure: Measure = "overall"
    outcome: str | None = Field(None, min_length=3, max_length=160)
    signal: Signal | None = None


class Pair(BaseModel):
    id: UUID
    stamp: UUID
    mode: Mode
    index: int
    question: str
    left: str
    right: str
    grades: dict[str, str]
    revealed: list[str]
    seed: int | None
    digest: str


class Trial(BaseModel):
    id: UUID
    stamp: UUID
    day: int
    phase: str
    policy: str
    outcome: str
    summary: dict[str, int | str]
    today: list[str]


class Page(BaseModel):
    scope_id: UUID
    items: list[Pair]
    trial: Trial | None
    totals: dict[str, int]


def identity(f):
    p = f.generation.provider
    return f.settings.provider + "/" + str(getattr(p, "model", "scripted"))[:120]


def subject(i, mode):
    if mode == "brief":
        return [
            "Explore two texts",
            "Read a correction",
            "Reverse document order",
            "Remove the essay",
        ][i]
    p = DECK[i]
    return p.question + "\n" + "\n".join(p.cards)


def handle(s, row):
    return s.address(row.kind, [row.id, row.revision])


def view(s, row, x):
    show = bool(x.grades.get("overall"))
    order = [x.seed % 2, 1 - x.seed % 2]
    disclosed = (
        [f"{x.versions[i]} · {x.provider} · {x.elapsed[i]} ms · {x.scores[i]}" for i in order]
        if show
        else []
    )
    return Pair(
        id=row.id,
        stamp=handle(s, row),
        mode=x.mode,
        index=x.index,
        question=subject(x.index, x.mode),
        left=x.sides[order[0]],
        right=x.sides[order[1]],
        grades=x.grades,
        revealed=disclosed,
        seed=x.seed if show else None,
        digest=x.digest,
    )


def trial(s):
    rows = s.available(
        s.db.scalars(
            s._rows(TRIAL)
            .filter_by(quarantined=False)
            .order_by(Row.created_at.desc(), Row.id)
            .limit(1)
        )
    )
    if not rows:
        return
    row, x = rows[0]
    day = min(14, max(x.last_day, (s.instant - x.event_at) // DAY + 1))
    return Trial(
        id=row.id,
        stamp=handle(s, row),
        day=day,
        phase="ended" if x.ended else phase(day, x.seed),
        policy=x.policy,
        outcome=x.outcome,
        summary=summarize(x.ratings.values()),
        today=x.ratings.get(str(day), []),
    )


def overview(s):
    pairs = s.available(
        s.db.scalars(
            s._rows(RUN).filter_by(quarantined=False).order_by(Row.created_at.desc(), Row.id)
        )
    )
    totals = {"pairs": len(pairs), "scored": 0, "ties": 0, "neither": 0}
    for _, x in pairs:
        grade = x.grades.get("overall")
        if grade:
            totals["scored"] += 1
            if grade in ("both", "neither"):
                totals["ties" if grade == "both" else "neither"] += 1
            else:
                policy = x.versions[(x.seed % 2) ^ (grade == "right")]
                totals[policy] = totals.get(policy, 0) + 1
    return Page(
        scope_id=s.scope, items=[view(s, r, x) for r, x in pairs], totals=totals, trial=trial(s)
    )


def save_trial(s, body):
    state = trial(s)
    if body.action == "start":
        require(
            body.outcome and body.outcome.strip() and not any(ord(c) < 32 for c in body.outcome)
        )
        require(not state or state.phase in ("ended", "summary"))
        s.save(
            TRIAL,
            GoalObservation(
                event_at=s.instant,
                seed=secrets.randbits(31),
                outcome=body.outcome.strip(),
                policy="coaching-v1 / evidence-v1",
            ),
        )
        return
    require(
        state and state.id == body.target and state.stamp == body.stamp and state.phase != "ended"
    )
    row = s.by_id(body.target)
    value = s.open(row)
    values = dict(value.ratings)
    if body.action == "mark":
        require(body.signal and state.day < 14)
        today = set(state.today)
        if body.signal in ("good_timing", "bad_timing"):
            today -= {"good_timing", "bad_timing"}
        today.add(body.signal)
        values[str(state.day)] = sorted(today)
    s.save(
        TRIAL,
        value.model_copy(
            update=dict(ratings=values, last_day=state.day, ended=body.action == "end")
        ),
        anchor=row.anchor,
        expected=row.revision,
    )


def output(value, p):
    if isinstance(value, Brief):

        def show(names):
            return ", ".join(names) or "none"

        result = (
            f"Read · {show(value.read)}\nRejected · {show(value.discarded)}\nKept · {show(value.kept)}\nChanged by · {show(value.changed_by)}\n"
            + value.assessment
            + "\n"
            + value.proposed_test
        )
        return result, "open assessment"
    result = absolute([p], [value])
    return (value.reply or "(silence)") + " · " + value.verdict + " · " + value.citation, (
        "miss" if result["failing_ids"] else "match"
    )


class Comparison:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms

    def run(self, principal, sid, b):
        f = self.f

        def store(db, user):
            state = f.require(db, user, sid, "workshop", revision=b.expected_revision)
            require(state.epoch == b.epoch)
            if b.action == "pair":
                require(not state.pause_choices, 409, "choices_paused")
            return Records(f.history, db, user, sid, instant=self.clock())

        def replay(s):
            if old := s.find("memory_receipt", b.operation_id):
                require(s.open(old).binding == fingerprint(s.user, sid + "/compare", b))
                return overview(s)

        def save(s):
            s.save(
                "memory_receipt",
                Reversal(binding=fingerprint(s.user, sid + "/compare", b)),
                anchor=b.operation_id,
            )
            return overview(s)

        with f.protected_change(principal, sid, erases=b.action == "retire") as (db, user, fence):
            s = store(db, user)
            if (done := replay(s)) is not None:
                return done
            if b.action in ("start", "mark", "end"):
                save_trial(s, b)
                return save(s)
            if b.action in ("score", "retire"):
                require(b.target)
                row = s.by_id(b.target)
                require(
                    row.kind in (RUN, TRIAL) and (b.action == "retire" or row.kind == RUN),
                    404,
                    "comparison_unavailable",
                )
                require(str(b.stamp) == handle(s, row))
                data = s.open(row)
                if b.action == "retire":
                    links = dependent_rows(db, user, f.history, {("record", row.id)})
                    fence()
                    s.history.erase(db, user, [*links, row])
                else:
                    require(
                        b.choice and "overall" not in data.grades and b.measure not in data.grades
                    )
                    s.save(
                        RUN,
                        data.model_copy(update=dict(grades=data.grades | {b.measure: b.choice})),
                        anchor=row.anchor,
                        expected=row.revision,
                    )
                return save(s)
            require(b.mode != "brief" or b.index < 4, 422, "unknown_brief")
            require(len(overview(s).items) < 256, 409, "comparison_capacity")
        brief = b.mode == "brief"
        provider = identity(f)
        versions = ["no-goal-v1", "goal-v1"] if brief else list(POLICIES)
        sides = []
        elapsed = []
        scores = []
        material = []
        for i, version in enumerate(versions):

            def prepare(db, user):
                store(db, user)
                require(identity(f) == provider)
                return brief_packet(b.index, i) if brief else packet(DECK[b.index], version, b.mode)

            def capture(db, user, r):
                pack = prepare(db, user)
                material.append([pack.version, pack.instruction, pack.evidence])
                return output(r, DECK[b.index])

            started = time.monotonic()
            text, grade = f.generation.run(
                principal,
                sid,
                "workshop",
                b.expected_revision,
                "comparison",
                Brief if brief else Answer,
                prepare,
                capture,
                validate=supports if brief else lambda r, p: True,
                creative=brief,
            )
            sides.append(text)
            scores.append(grade)
            elapsed.append(round(1000 * (time.monotonic() - started)))
        with f.locked(principal, sid) as (db, user):
            s = store(db, user)
            if (done := replay(s)) is not None:
                return done
            require(identity(f) == provider and len(overview(s).items) < 256)
            digest = hashlib.sha256(canonical([DIGEST, material])).hexdigest()
            s.save(
                RUN,
                CompareRun(
                    index=b.index,
                    mode=b.mode,
                    seed=secrets.randbits(31),
                    digest=digest,
                    provider=provider,
                    versions=versions,
                    sides=sides,
                    elapsed=elapsed,
                    scores=scores,
                    event_at=s.instant,
                ),
            )
            return save(s)


def compare_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/workshop/comparisons"
    compare = f.comparisons = Comparison(f)

    @api.get(path, response_model=Page)
    def get_comparisons(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, "workshop")
            return overview(Records(f.history, db, user, sid, instant=compare.clock()))

    @api.post(path, response_model=Page)
    def review_comparison(scope_id: UUID, body: Action, principal=auth):
        return compare.run(principal, str(scope_id), body)
