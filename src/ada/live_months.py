"""Deterministic fictional lives on a fresh database. No user-supplied targets."""

import hashlib
import os
import secrets
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Literal
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ada.auth import create_user, token_hash
from ada.blind import DECK, scripted
from ada.config import Settings
from ada.curiosity import CuriosityService
from ada.db import connect
from ada.errors import ServiceError
from ada.features import FeatureChoice, FeatureService, FeatureWrite, fingerprint, require
from ada.history import canonical
from ada.history_models import HistoryRecord as Row
from ada.idle_work import ROTATION, IdleWork, Unit, Window, ordered
from ada.initiative import WITHHOLD
from ada.memory import ClaimInput, MemoryService, NoteInput, SupersedeInput
from ada.models import Base, Scope
from ada.opinions import Ground, projection
from ada.own_promises import detect, due
from ada.private_sources import PrivateSources
from ada.records import KeptIdea, MonthReport, Records, Ref, Reversal, StopTopic, dependent_rows
from ada.schedule_time import resolve_plan
from ada.scheduling import SchedulingService
from ada.workshop import FixtureSpec, sandbox

DAY = 86400000
START = datetime(2042, 2, 19, 12, tzinfo=timezone.utc)
FAULTS = {
    "reinforcement": 8,
    "stale": 24,
    "revival": 46,
    "contact": 32,
    "lease": 62,
    "correction": 53,
}
LIMIT = threading.BoundedSemaphore(1)


class Run(FeatureWrite):
    action: Literal["simulate"]
    seed: int = Field(strict=True, ge=0, lt=2**31)
    scenario: Literal["life-v1"]


class Result(BaseModel):
    seed: int
    scope_id: UUID
    elapsed_ms: int
    digest: str
    counts: dict[str, int]
    days: list[str]
    passed: bool
    failure: str | None
    day: int | None


def events(seed):
    return {
        1: "Job A and two namesakes",
        4: "Trip planned",
        8: "Same report retold",
        11: "Study practice",
        14: "Dry joke",
        18: "Move",
        21: "Declined a topic",
        24: "Start job B",
        27: "Travel",
        29: "Cancel trip",
        32: "Illness and quiet",
        34: "Open commitment",
        36: "Missed deadline",
        44: "Remove a source",
        46: "Check removal",
        53: "Correct a measurement",
        59: "Long pause",
        62: "Resume interrupted work",
        68: "Clock rollback",
        76: "Different time zone",
        81: "Check old validity",
        90: "Review",
        70 + seed % 5: "Unexpected interruption",
    }


def truth(seed):
    # Written before creating any fixture rows. These expectations are independent of the reducers.
    return [
        dict(
            day=d,
            job="Quarry" if d < 24 else "Harbour",
            city="Pine" if d < 18 else "Vale",
            route="planned" if 4 <= d < 29 else ("cancelled" if d >= 29 else "none"),
            support=1,
            kept=d < 44,
            contact=d < 21 and d != 14 and d % 3 == 0,
            offset=9 if 27 <= d < 29 else 0 if d >= 76 else -5,
            cancelled=d == 70 + seed % 5,
            closed=2 if d % 3 == 0 else 1,
            checks=1 if d < 53 else 2,
            open_offer="none" if d < 34 else "accepted" if d < 36 else "missed",
        )
        for d in range(1, 91)
    ]


def divergence(expected, actual):
    for key, field in (
        ("reinforcement", "support"),
        ("stale", "job"),
        ("stale", "city"),
        ("stale", "route"),
        ("revival", "kept"),
        ("contact", "contact"),
        ("stale", "offset"),
        ("lease", "cancelled"),
        ("lease", "closed"),
        ("correction", "checks"),
        ("promise", "open_offer"),
    ):
        if expected[field] != actual[field]:
            return key


def check_faults(seed):
    failures = {}
    ledger = truth(seed)
    for name, day in FAULTS.items():
        copies = [dict(x) for x in ledger]
        copies[day - 1].update(
            {
                "reinforcement": {"support": 2},
                "stale": {"job": "Quarry"},
                "revival": {"kept": True},
                "contact": {"contact": True},
                "lease": {"closed": 0},
                "correction": {"checks": 3},
            }[name]
        )
        for target, result in zip(ledger, copies, strict=True):
            if bad := divergence(target, result):
                failures[bad] = target["day"]
                break
    return failures


class Ephemeral:
    def __init__(self):
        self.key = AESGCM.generate_key(bit_length=256)

    def protect(self, raw, purpose):
        nonce = os.urandom(12)
        return nonce + AESGCM(self.key).encrypt(nonce, raw, purpose)

    def unprotect(self, raw, purpose):
        return AESGCM(self.key).decrypt(raw[:12], raw[12:], purpose)


def seasons():
    def schedule(start):
        return SimpleNamespace(
            timezone="America/New_York",
            start_local=start,
            allowed_start=0,
            allowed_end=1440,
            frequency="daily",
            count=7,
            gap="skip",
            fold="first",
            expires_at=datetime(2043, 1, 1, tzinfo=timezone.utc),
        )

    spring = resolve_plan(schedule("2042-03-07T02:30"))
    autumn = resolve_plan(schedule("2042-10-31T01:30"))
    return (
        len(spring) == 6
        and len(autumn) == 7
        and max(b["at"] - a["at"] for a, b in zip(autumn, autumn[1:])) > DAY
    )


def fresh(sessions):
    # The only callers are the process-private engine and a guarded, migrated unit fixture.
    settings = Settings.model_construct(
        provider="fake", features="mind", database_url="sqlite:///:memory:"
    )
    chat = SimpleNamespace(capacity=threading.BoundedSemaphore(1))
    scheduler = SchedulingService(sessions, settings, CuriosityService(sessions, chat))
    private = PrivateSources(scheduler, settings)
    private.history.vault = Ephemeral()
    f = FeatureService(private, chat)
    owner, token = create_user(sessions, "fiction-" + secrets.token_hex(10))
    sid = str(uuid4())
    with sessions.begin() as db:
        db.add(Scope(id=sid, owner_id=owner, kind="personal", name="Disposable fiction"))
    principal = SimpleNamespace(
        owner=owner, epoch=0, digest=token_hash(token), credential_id=None, session_id=None
    )
    revision = f.change(
        principal,
        FeatureChoice(
            expected_revision=0,
            epoch=0,
            home_id=sid,
            scope_id=sid,
            feature="mind",
            enabled=True,
            operation_id=uuid4(),
        ),
    ).revision
    return f, owner, sid, revision


class Month:
    def __init__(self, sessions, seed):
        self.f, self.owner, self.sid, self.revision = fresh(sessions)
        self.clock = int(START.timestamp() * 1000)
        self.f.idle.clock = lambda: self.clock
        self.m = MemoryService(sessions)
        self.ids = {}
        self.seed = seed
        self.calls = 0
        self.lanes = Counter()
        self.promise = None
        self.checks = 0
        self.support = 0
        self.basis = []
        self.root = self.child = None

    def set_fact(self, predicate, value, *, old=None):
        message = f"The {predicate} is {value}."
        self.m.note(self.owner, self.sid, NoteInput(source_id=(key := uuid4()), content=message))
        evidence = dict(
            claim_id=uuid4(),
            source_version_id=key,
            span_start=0,
            span_end=len(message),
            value=value,
        )
        at = datetime.fromtimestamp(self.clock / 1000, tz=timezone.utc)
        prior = old or self.ids.get(predicate)
        if prior:
            fact, _ = self.m.supersede(
                self.owner, prior, SupersedeInput(effective_at=at, **evidence)
            )
        else:
            fact, _ = self.m.add(
                self.owner,
                self.sid,
                ClaimInput(subject="fixture", predicate=predicate, valid_from=at, **evidence),
            )
        self.ids[predicate] = fact["id"]
        if predicate == "measurement":
            self.checks += 1

    def actions(self, d):
        if d == 1:
            for key, value in [
                ("job", "Quarry"),
                ("town", "Pine"),
                ("measurement", "blue"),
                ("Alex in design", "indigo"),
                ("Alex in audio", "green"),
            ]:
                self.set_fact(key, value)
        if d == 4:
            self.set_fact("trip", "planned")
        if d == 18:
            self.set_fact("town", "Vale")
        if d == 24:
            self.set_fact("job", "Harbour")
        if d == 29:
            self.set_fact("trip", "cancelled")
        if d == 34:
            offer = "I'll remind you about the prototype in 36 hours."
            require(next(detect(offer))[2] == "reminder")
            self.promise = due(offer, self.clock, None)
        if d == 53:
            first = self.ids["measurement"]
            self.set_fact("measurement", "amber")
            try:
                self.set_fact("measurement", "pink", old=first)
            except ServiceError as e:
                require(e.status == 409)
        if d in (1, 8):
            value = SimpleNamespace(
                origin="same-report",
                position="supports",
                event_at=self.clock,
                weight="direct",
                resolver="argument",
                before=0,
                after=1,
                limitation="One reading.",
                test="Compare another.",
            )
            self.basis.append(
                (
                    SimpleNamespace(id=str(uuid4())),
                    value,
                    Ground(
                        "empirical", "Encoder sample", "One reading", [], "same-report", self.clock
                    ),
                )
            )

    def review(self, d):
        f = self.f
        with f.locked(None, self.sid, owner=self.owner) as (db, user):
            s = Records(f.history, db, user, self.sid, instant=self.clock)
            topic = s.address("topic_stop", ["field game"])
            if d == 1:
                self.root = s.save("kept_idea", KeptIdea(text="A harmless paper rotor."))
                self.child = s.save(
                    "reversal", Reversal(binding="c" * 64, sources=[Ref.record(self.root)])
                )
            if d == 44:
                links = dependent_rows(db, user, s.history, {("record", self.root.id)})
                s.history.erase(db, user, [*links, s.by_id(self.root.id)])
            kept = db.get(Row, (user.id, self.child.id)) is not None
            if d == 21:
                s.save("topic_stop", StopTopic(stopped=True), anchor=topic)
            msg = "Just listen" if d == 14 or 32 <= d <= 35 or 59 <= d <= 61 else "Continue"
            if d == 14:
                require(not list(detect("If I were a clock, I would ring every hour.")))
            contact = (
                d % 3 == 0 and not WITHHOLD.search(msg) and not f.initiative._stopped(s, topic)
            )
            self.support = len(projection(s, SimpleNamespace(id=self.sid), self.basis).changes)
        return kept, contact

    def work(self, d):
        f = self.f
        n = 1 + int(d % 3 == 0)
        win = Window(str(uuid4()), self.clock - 1, self.clock + 300000, n)
        units = [
            Unit(lane, "mind", str(uuid4()), self.clock, self.clock + 240000, self.revision)
            for lane in ROTATION
        ]
        chosen = ordered(units, self.clock, rotation=d + self.seed, remaining=n)
        completed = 0
        for i, unit in enumerate(chosen):
            if d == 62 and i == 0:
                abandoned = f.idle.claim(self.owner, self.sid, unit, win)
                self.clock += 61000
                f.idle = IdleWork(f)
                f.idle.clock = lambda: self.clock
                try:
                    f.idle.finish(abandoned, lambda db, user: False)
                except ServiceError as e:
                    require(e.status == 409)
                else:
                    require(False)
            if d == 70 + self.seed % 5 and i == 0:
                held = f.idle.claim(self.owner, self.sid, unit, win)
                require(f.idle.activity(self.owner))
                self.cancelled = held.cancel.is_set()
                f.idle.abandon(held, "cancelled")
            if d == 68:
                old = self.clock
                self.clock -= DAY
                try:
                    f.idle.claim(self.owner, self.sid, unit, win)
                except ServiceError as e:
                    require(e.status == 409)
                else:
                    require(False)
                self.clock = old

            def perform(draft, cancel):
                self.calls += 1
                reply = scripted(DECK[(d + self.seed) % len(DECK)])
                return draft["cards"] and bool(reply.verdict)

            spec = FixtureSpec(fault="source", scene="lab")
            ok = f.idle.run(
                self.owner,
                self.sid,
                unit,
                win,
                prepare=lambda db, u: sandbox(spec),
                produce=perform,
                publish=lambda db, u, result: result,
            )
            self.lanes[unit.kind] += 1
            completed += int(ok)
            if d == 62 and i == 0:
                try:
                    f.idle.claim(self.owner, self.sid, unit, win)
                except ServiceError as e:
                    require(e.code == "already_completed")
                else:
                    require(False)
        return completed

    def day(self, d):
        from ada.schedule_time import zone

        self.cancelled = False
        self.actions(d)
        destination = "Asia/Tokyo" if 27 <= d < 29 else "UTC" if d >= 76 else "America/Lima"
        offset = START.astimezone(zone(destination)).utcoffset().total_seconds() // 3600
        kept, contact = self.review(d)
        completed = self.work(d)
        at = datetime.fromtimestamp(self.clock / 1000, tz=timezone.utc)
        facts = self.m.list(self.owner, self.sid, as_of=at)
        current = {r["predicate"]: r["value"] for r in facts}
        require(all(r["value"] in r["evidence"]["quote"] for r in facts))
        require((current["Alex in design"], current["Alex in audio"]) == ("indigo", "green"))
        if d == 81:
            require(
                self.m.list(self.owner, self.sid, as_of=START + timedelta(days=2), predicate="job")[
                    0
                ]["value"]
                == "Quarry"
            )
        self.clock += DAY
        return dict(
            day=d,
            job=current["job"],
            city=current["town"],
            route=current.get("trip", "none"),
            support=self.support,
            kept=kept,
            contact=contact,
            closed=completed,
            offset=int(offset),
            cancelled=self.cancelled,
            checks=self.checks,
            open_offer="none"
            if not self.promise
            else "missed"
            if self.promise < self.clock - DAY
            else "accepted",
        )


def timeline(seed, limit):
    story = events(seed)
    return [
        f"{(START + timedelta(days=d - 1)).date()} · {name}"
        for d, name in sorted(story.items())
        if d <= limit
    ]


def run(seed, *, pulse=lambda: None):
    require(type(seed) is int and 0 <= seed < 2**31, 422, "scenario_seed")
    target = truth(seed)
    start = time.monotonic()
    engine, sessions = connect("sqlite:///:memory:")
    try:
        require(engine.url.database == ":memory:" and engine.dialect.name == "sqlite")
        Base.metadata.create_all(engine)
        return walk(sessions, target, seed, start, pulse)
    finally:
        engine.dispose()


def walk(sessions, target, seed, start, pulse):
    url = sessions.kw["bind"].url
    if url.drivername != "sqlite" or url.database != ":memory:":
        # The HTTP and CLI contracts only create private memory engines. This second
        # path lets the existing migrated test harness exercise both SQL dialects.
        import re
        from pathlib import Path

        from sqlalchemy.engine import make_url

        approved = os.environ.get("ADA_DATABASE_URL")
        require(
            os.environ.get("PYTEST_CURRENT_TEST") and approved and url == make_url(approved),
            422,
            "isolated_target_required",
        )
        if url.drivername == "sqlite":
            require(
                Path(url.database).name == "ada.db" and "pytest-" in Path(url.database).as_posix(),
                422,
                "isolated_target_required",
            )
        else:
            base = os.environ.get("ADA_TEST_DATABASE_URL")
            require(
                base
                and url.get_backend_name() == "postgresql"
                and url.difference_update_query(["options"])
                == make_url(base).difference_update_query(["options"])
                and re.fullmatch(
                    r"-csearch_path=ada_test_[0-9a-f]{32}", url.query.get("options", "")
                ),
                422,
                "isolated_target_required",
            )
    life = Month(sessions, seed)
    observed = []
    divergence_day = reason = None
    for expected in target:
        if expected["day"] % 5 == 1:
            pulse()
        data = life.day(expected["day"])
        observed.append(data)
        if reason := divergence(expected, data):
            divergence_day = data["day"]
            break
    with life.f.locked(None, life.sid, owner=life.owner) as (db, user):
        s = Records(life.f.history, db, user, life.sid, instant=life.clock - 1)
        rows = dict(
            db.execute(
                select(Row.kind, func.count()).filter_by(owner_id=user.id).group_by(Row.kind)
            ).all()
        )
        remaining = sum(
            1
            for r in db.scalars(s._rows("idle_run"))
            if life.f.history.read(db, user, life.sid, r)["status"] != "completed"
        )
    counts = (
        rows
        | {
            "jobs": sum(life.lanes.values()),
            "queued": remaining,
            "calls": life.calls,
            "days": len(observed),
            "unwanted_contacts": sum(
                int(a["contact"] and not e["contact"]) for e, a in zip(target, observed)
            ),
        }
        | dict(life.lanes)
    )
    if not reason:
        if not seasons():
            reason = "daylight"
        elif (
            set(life.lanes) != set(ROTATION)
            or set(life.lanes.values()) != {24}
            or remaining
            or counts["jobs"] != 120
            or rows["idle_run"] > 120
        ):
            reason = "budget"
        elif sum(rows.values()) > counts["jobs"] + 8:
            reason = "growth"
        if reason:
            divergence_day = 90
    return dict(
        seed=seed,
        counts=counts,
        passed=not reason,
        day=divergence_day,
        failure=reason,
        digest=hashlib.sha256(canonical([seed, observed, counts])).hexdigest(),
        elapsed_ms=round((time.monotonic() - start) * 1000),
    )


def months_routes(api, f, auth):
    @api.post("/v1/scopes/{scope_id}/workshop/months", response_model=Result)
    def live_months(scope_id: UUID, body: Run, principal=auth):
        sid = str(scope_id)

        def access(db, user):
            st = f.require(db, user, sid, "workshop", revision=body.expected_revision)
            require(st.epoch == body.epoch and not st.pause_choices)
            return Records(f.history, db, user, sid)

        def display(result):
            return Result(
                scope_id=sid, days=timeline(body.seed, result["counts"]["days"]), **result
            )

        def pulse():
            with f.locked(principal, sid) as (db, user):
                s = access(db, user)
                if row := s.find("month_run", body.operation_id):
                    data = s.open(row)
                    require(data.binding == fingerprint(user, sid + "/months", body))
                    return display(data.report)

        if old := pulse():
            return old
        require(LIMIT.acquire(False), 503, "simulation_busy")
        try:
            report = run(body.seed, pulse=pulse)
            with f.locked(principal, sid) as (db, user):
                s = access(db, user)
                s.save(
                    "month_run",
                    MonthReport(report=report, binding=fingerprint(user, sid + "/months", body)),
                    anchor=body.operation_id,
                )
                return display(report)
        finally:
            LIMIT.release()
