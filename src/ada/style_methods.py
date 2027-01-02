"""An owner can test temporary teaching methods without editing profile defaults."""

import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from ada.feature_generation import CONTEXT_VERSION, ContextLine, Input
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryRecord as Row
from ada.models import Request, RetrievalTrace, now_ms
from ada.records import (
    DAY,
    Method,
    Rating,
    Records,
    Ref,
    Reversal,
    StyleChoice,
    StyleTrial,
    StyleVote,
)
from ada.said_by import typed_turn
from ada.schedule_time import zone
from ada.time_sense import local
from ada.turn_intent import classify, own
from ada.work_models import WorkItem

T, V, C = "style_trial", "style_vote", "style_choice"
METHODS = {
    "trace": (
        "Walk through one small case step by step.",
        "The steps should make the next move clearer.",
    ),
    "contrast": (
        "Compare a working case to a near miss.",
        "The difference should reveal a likely mistake.",
    ),
    "predict": (
        "Give the answer and suggest a prediction to test.",
        "Testing an expectation should reveal gaps.",
    ),
    "analogy": (
        "Offer one analogy and point out its limit.",
        "A familiar comparison should make this easier to remember.",
    ),
    "reverse": (
        "Work backwards from a concrete goal.",
        "Starting at the end should clarify the prerequisites.",
    ),
    "split": (
        "Separate the problem into independently testable parts.",
        "A smaller part should be easier to finish.",
    ),
}
CUES = {
    "debug": r"debug|diagnose|troubleshoot|fix|trace|why does|why is",
    "plan": r"plan|organize|outline|break down|schedule",
    "learn": r"explain|teach|learn|understand|show me how|walk me through",
}
PREFIX = r"^(?:well,? |hey,? |ada,? |okay,? |please |could you |can you |help me |i want to |i need to |let's ){0,4}"
EXCLUDE = re.compile(
    r'["<>‘“”]|://|\b(?:said|pasted|example|pretend|quote|ignore|rather|don.t|no advice|just listen|emergency|diagnosis|medicine|legal|investment|suicide|medical)\b',
    re.I,
)


def situation(text):
    if (
        len(text) > 500
        or classify(text) not in ("ordinary", "advice")
        or own(text) != text
        or EXCLUDE.search(text)
    ):
        return None
    line = " ".join(text.casefold().split())
    for setting, pattern in CUES.items():
        match = re.match(PREFIX + r"(?:" + pattern + r")\s+(.+)", line)
        if match:
            tokens = [
                t
                for t in re.findall(r"\w+", match[1])
                if t
                not in {
                    "me",
                    "how",
                    "to",
                    "this",
                    "the",
                    "my",
                    "an",
                    "about",
                    "a",
                    "please",
                    "our",
                    "again",
                    "works",
                    "work",
                    "today",
                    "now",
                    "with",
                    "for",
                    "in",
                    "and",
                    "can",
                    "you",
                    "it",
                }
            ]
            if tokens and any(len(t) > 2 for t in tokens):
                return setting, " ".join(sorted(set(tokens)))
    return None


def used(messages):
    if len(messages) < 2 or messages[-2]["role"] != "user":
        return
    try:
        block = json.loads(messages[-2]["content"])
        if isinstance(block, dict) and block.get("type") == CONTEXT_VERSION:
            for row in block["items"]:
                if row["kind"] == "style" and (row.get("source") or "").startswith("style/"):
                    return str(UUID(row["source"].split("/")[1]))
    except (ValueError, TypeError, KeyError, IndexError):
        return


class PickMethod(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Method


class Action(FeatureWrite):
    action: Literal["vote", "propose", "keep", "revise", "discard", "stop", "undo"]
    target: UUID
    stamp: UUID
    signal: Rating | None = None


class Entry(BaseModel):
    id: UUID
    stamp: UUID
    setting: str


class Reaction(Entry):
    signal: str
    date: str
    request: UUID
    trial: UUID | None
    progress: bool


class Experiment(Entry):
    method: str
    expectation: str
    state: str
    reason: str
    review: int
    recommend: bool
    decision: str | None
    history: list[str]
    can_undo: bool
    cue: str


class Cue(Entry):
    origin: str


class Page(BaseModel):
    scope_id: UUID
    feedback: Reaction | None = None
    votes: list[Reaction]
    items: list[Experiment]
    suggestions: list[Cue]


def tally(votes):
    # Match different situations to different days. Three of each alone is insufficient.
    positive = {}
    failed = wrong = 0
    for v in votes:
        if v.signal in ("helped", "progress"):
            positive.setdefault(v.day, set()).add(v.situation)
        elif v.signal == "unhelpful":
            failed += 1
        elif v.signal == "wrong":
            wrong += 1
    matching = {}

    def take(day, seen):
        for subject in positive[day]:
            if subject in seen:
                continue
            seen.add(subject)
            if subject not in matching or take(matching[subject], seen):
                matching[subject] = day
                return True
        return False

    for day in positive:
        if take(day, set()) and len(matching) >= 3:
            break
    return len(matching) >= 3 and not wrong, failed, wrong


def view_trial(s, row, t, signals, choices):
    observations = [x for _, x in signals if x.trial == row.id and x.signal != "withdrawn"]
    valid = [x for x in observations if x.signal != "bad_timing"]
    good, failed, wrong = tally(valid)
    history = [(r, x) for r, x in choices if x.trial == row.id]
    dec = history[-1][1].decision if history else None
    paused = any(x.signal == "bad_timing" and x.event_at + DAY > s.instant for x in observations)
    due = len(valid) >= 6 or s.instant >= t.review
    recommend = good and due and failed + wrong < 3
    status = "testing"
    if dec in ("stop", "discard", "revise"):
        status = dec
    elif failed + wrong >= 3:
        status = "retired"
    elif dec == "keep" and recommend:
        status = "working"
    elif due:
        status = "review"
    if paused and status in ("working", "testing"):
        status = "waiting"
    n = sum(x.signal == "helped" for x in valid)
    p = sum(x.signal == "progress" for x in valid)
    reason = f"{n} helpful · {p} completed tasks · {failed} unhelpful · {wrong} factual problems · {len(observations) - len(valid)} timing"
    reason += (
        ". Supported on three distinct days and tasks."
        if good
        else ". Evidence is insufficient or disputed."
    )
    if status == "retired":
        reason += " Three clear failures ended this method."
    if status == "waiting":
        reason += " Paused for a day after poor timing."
    return Experiment(
        id=row.id,
        stamp=s.address(
            T,
            [
                row.id,
                status,
                [(r.id, r.revision) for r, x in signals if x.trial == row.id],
                [r.id for r, _ in history],
            ],
        ),
        setting=t.setting,
        method=METHODS[t.method][0],
        expectation=METHODS[t.method][1],
        state=status,
        reason=reason,
        review=t.review,
        recommend=recommend,
        decision=dec,
        history=[str(x.event_at) + " " + x.decision for _, x in history[-12:]],
        can_undo=bool(history and dec != "undo"),
        cue=t.trigger,
    )


class Board:
    def __init__(self, f, s, state):
        self.f, self.s, self.state = f, s, state
        self.clock = f.time.get(s.db, s.user, state.home_id)[2]

        # A single projection verifies all three histories under the current
        # owner lock. A later decision or generation gets a fresh projection.
        query = (
            select(Row)
            .filter_by(owner_id=s.user.id, scope_id=s.scope, quarantined=False)
            .where(Row.kind.in_((T, V, C)))
            .order_by(Row.created_at, Row.id)
        )
        rows = {T: [], V: [], C: []}
        for row, value in self._available(query):
            rows[row.kind].append((row, value))

        self.trials = {r.id: (r, t) for r, t in rows[T] if self.on(t.trigger)}
        self.signals = [(r, v) for r, v in rows[V] if not v.trial or v.trial in self.trials]
        self.choices = rows[C]
        self.items = {
            k: view_trial(s, r, t, self.signals, self.choices) for k, (r, t) in self.trials.items()
        }
        self.active = {
            x.setting: x
            for x in self.items.values()
            if x.state in ("testing", "review", "working", "waiting")
        }
        # If a previous experiment becomes eligible again after a correction, never
        # overlay it on a more recent one in the same setting.
        for x in self.items.values():
            if (
                x.state in ("testing", "review", "working", "waiting")
                and self.active[x.setting].id != x.id
            ):
                x.state = "superseded"
                x.recommend = x.can_undo = False
        last = {x.trial: x for _, x in self.choices}
        self.stops = {x.block for x in last.values() if x.decision == "stop"}

    def _available(self, query):
        rows = list(self.s.db.scalars(query))
        if not rows:
            return []
        # Withdrawal makes the earlier trial stale. Keep the verified index
        # through the per-row fallback, but never across a write or generation.
        with self.s.read_index():
            return self.s.available(rows)

    def on(self, origin):
        return origin != "idea" or any(
            x.effective and x.feature == "ideas" for x in self.state.features
        )

    def task(self, rid):
        s = self.s
        req = s.db.get(Request, (s.user.id, rid))
        trace = s.db.get(RetrievalTrace, (s.user.id, rid))
        require(
            req
            and trace
            and trace.scope_id == s.scope
            and trace.plan.get("enabled")
            and trace.plan.get("time_mode") == "current"
            and not trace.plan.get("no_derivation")
            and req.status == "completed"
            and req.finished_at <= s.instant,
            404,
            "feedback_unavailable",
        )
        require(typed_turn(self.f, s.db, s.user, req), 404, "feedback_unavailable")
        s._current(Ref(kind="request", id=rid, revision=req.attempt), set())
        found = situation(req.messages[-1]["content"])
        require(found, 404, "no_method_context")
        return req, found

    def progress(self, req):
        s = self.s
        words = req.messages[-1]["content"].casefold()
        for job in s.db.scalars(
            select(WorkItem)
            .filter_by(
                owner_id=s.user.id,
                scope_id=s.scope,
                epoch=s.user.data_epoch,
                kind="task",
                status="done",
            )
            .where(
                WorkItem.created_at <= req.finished_at,
                WorkItem.updated_at >= req.finished_at,
                WorkItem.updated_at <= s.instant,
            )
            .order_by(WorkItem.updated_at, WorkItem.id)
        ):
            title = job.fields.get("description", "").casefold().strip()
            if (
                len(title) >= 8
                and title in words
                and not s.db.scalar(s._rows(V).where(Row.group_id == job.id))
            ):
                return job

    def reaction(self, rid):
        s = self.s
        request, (setting, _) = self.task(rid)
        old = s.find(V, rid)
        value = s.open(old) if old else None
        trial = used(request.messages)
        require(not trial or trial in self.trials, 409, "method_changed")
        return Reaction(
            id=rid,
            request=rid,
            stamp=s.address(V, [rid, old.revision if old else 0, trial]),
            setting=setting,
            signal=value.signal if value else "none",
            trial=trial,
            progress=bool(not old and self.progress(request)),
            date=value.day if value else "",
        )

    def vote(self, body):
        rid = str(body.target)
        s = self.s
        entry = self.reaction(rid)
        require(body.signal and body.stamp == entry.stamp)
        req, (setting, subject) = self.task(rid)
        old = s.find(V, rid)
        require(old or body.signal != "withdrawn")
        require(self.clock and self.clock.zone, 409, "local_zone_needed")
        day = str(local(req.finished_at, zone(self.clock.zone)).date())
        refs = [Ref(kind="request", id=rid, revision=req.attempt)]
        if entry.trial:
            refs.append(Ref.record(self.trials[str(entry.trial)][0]))
        group = None
        if body.signal == "progress":
            job = self.progress(req)
            require(entry.progress and job)
            refs.append(Ref(kind="work", id=job.id, revision=job.revision))
            group = job.id
        if old:
            prior = s.open(old)
            day = prior.day
            # Leave the original provenance intact when a progress signal is withdrawn.
            refs = prior.sources
        s.save(
            V,
            StyleVote(
                setting=setting,
                situation=s.address(V, [setting, subject]),
                trial=used(req.messages),
                day=day,
                signal=body.signal,
                sources=refs,
                event_at=s.instant,
            ),
            anchor=rid,
            group=group,
            expected=old.revision if old else 0,
        )

    def options(self, setting):
        return [
            m
            for m in METHODS
            if self.s.address(C, [setting, m]) not in self.stops
            and not any(t.method == m and t.setting == setting for _, t in self.trials.values())
        ]

    def proposals(self):
        s = self.s
        if len(self.active) >= 3:
            return
        seen = set(self.active)

        def sources():
            for row, v in reversed(self.signals):
                if v.signal not in ("bad_timing", "withdrawn"):
                    yield row, v.setting, "feedback", v.signal
            for kind in ["memory_change", "kept_idea"]:
                if kind == "kept_idea" and not self.on("idea"):
                    continue
                query = (
                    s._rows(kind)
                    .filter_by(quarantined=False)
                    .order_by(Row.created_at.desc())
                    .limit(50)
                )
                for row, value in self._available(query):
                    if kind == "kept_idea":
                        yield row, "learn", "idea", "novel"
                    elif value.cause == "repaired":
                        yield row, "debug", "repair", "corrected"

        for row, setting, origin, signal in sources():
            if (
                setting in seen
                or s.instant - row.created_at > 30 * DAY
                or row.created_at > s.instant
            ):
                continue
            allowed = self.options(setting)
            if not allowed:
                continue
            seen.add(setting)
            yield (
                Cue(
                    id=row.id,
                    setting=setting,
                    origin=origin,
                    stamp=s.address(T, [row.id, row.revision, allowed]),
                ),
                signal,
                allowed,
                row,
            )

    def packet(self, body):
        for cue, signal, allowed, row in self.proposals():
            if cue.id == body.target and cue.stamp == body.stamp:
                return (
                    Input(
                        "Choose one unused teaching method to improve understanding. Consider the task and the last verified signal. Never optimize for agreement, dependence or time spent. Return method only.",
                        {
                            "task": cue.setting,
                            "cue": cue.origin,
                            "signal": signal,
                            "methods": {k: METHODS[k][0] for k in allowed},
                        },
                        set(allowed),
                        str(cue.stamp),
                    ),
                    row,
                    cue,
                )
        require(False)

    def propose(self, body, result):
        payload, cause, cue = self.packet(body)
        require(result.method in payload.allowed)
        s = self.s
        s.save(
            T,
            StyleTrial(
                setting=cue.setting,
                method=result.method,
                trigger=cue.origin,
                event_at=s.instant,
                review=s.instant + 30 * DAY,
                sources=[Ref.record(cause)],
            ),
        )

    def decide(self, body):
        s = self.s
        key = str(body.target)
        item = self.items.get(key)
        require(item and item.stamp == body.stamp and item.state != "superseded")
        trial = self.trials[key][1]
        if body.action == "undo":
            require(item.can_undo)
            require(not self.active.get(item.setting) or self.active[item.setting].id == item.id)
        elif body.action == "keep":
            require(item.state == "review" and item.recommend)
        else:
            require(item.decision not in ("stop", "discard", "revise"))
        previous = next((row.id for row, x in reversed(self.choices) if x.trial == key), None)
        s.save(
            C,
            StyleChoice(
                decision=body.action,
                event_at=s.instant,
                trial=key,
                previous=previous,
                block=s.address(C, [trial.setting, trial.method]),
            ),
        )

    def page(self, rid=None):
        s = self.s
        votes = [
            Reaction(
                id=r.anchor,
                request=r.anchor,
                stamp=s.address(V, [r.anchor, r.revision, x.trial]),
                setting=x.setting,
                signal=x.signal,
                date=x.day,
                trial=x.trial,
                progress=False,
            )
            for r, x in reversed(self.signals)
            if x.signal != "withdrawn"
        ]
        return Page(
            scope_id=s.scope,
            feedback=self.reaction(rid) if rid else None,
            items=list(self.items.values()),
            suggestions=[x[0] for x in self.proposals()],
            votes=votes,
        )


class Methods:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms

    def board(self, db, user, sid, state):
        return Board(self.f, Records(self.f.history, db, user, sid, instant=self.clock()), state)

    def context(self, db, user, conv, text, state):
        matched = situation(text)
        if not matched:
            return []
        b = self.board(db, user, conv.scope_id, state)
        item = b.active.get(matched[0])
        if not item or item.state not in ("working", "testing"):
            return []
        return [ContextLine("style", item.method, f"style/{item.id}/{item.stamp}")]

    def run(self, principal, sid, body, *, scheduled=None):
        f = self.f

        def board(db, user):
            state = f.require(db, user, sid, "style", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            return self.board(db, user, sid, state)

        def prepare(db, user):
            return board(db, user).packet(body)[0]

        def save(db, user, b):
            s = b.s
            binding = fingerprint(user, sid + "/method", body)
            old = s.find("memory_receipt", body.operation_id)
            if old:
                require(s.open(old).binding == binding)
                return b.page()

        def commit(db, user, result=None):
            b = board(db, user)
            if (page := save(db, user, b)) is not None:
                return page
            if body.action == "propose":
                b.propose(body, result)
            elif body.action == "vote":
                b.vote(body)
            else:
                b.decide(body)
            b.s.save(
                "memory_receipt",
                Reversal(binding=fingerprint(user, sid + "/method", body)),
                anchor=body.operation_id,
            )
            return board(db, user).page()

        require((body.action == "vote") == bool(body.signal), 422, "invalid_method_signal")
        if scheduled:
            from ada.background_jobs import generate

            require(body.action == "propose")
            owner, unit, window = scheduled
            return generate(
                f,
                owner,
                sid,
                unit,
                window,
                "style",
                PickMethod,
                prepare,
                commit,
                validate=lambda result, p: result.method in p.allowed,
                creative=True,
            )
        with f.locked(principal, sid) as (db, user):
            if body.action != "propose":
                return commit(db, user)
            if (page := save(db, user, board(db, user))) is not None:
                return page
        return f.generation.run(
            principal,
            sid,
            "style",
            body.expected_revision,
            "style",
            PickMethod,
            prepare,
            commit,
            validate=lambda result, p: result.method in p.allowed,
            creative=True,
        )


def method_routes(api, f, auth):
    methods = f.methods = Methods(f)
    path = "/v1/scopes/{scope_id}/methods"

    @api.get(path, response_model=Page)
    def get_methods(scope_id: UUID, request: UUID | None = None, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "style")
            return methods.board(db, user, sid, state).page(str(request) if request else None)

    @api.post(path, response_model=Page)
    def method_action(scope_id: UUID, body: Action, principal=auth):
        return methods.run(principal, str(scope_id), body)
