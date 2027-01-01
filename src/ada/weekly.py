"""One local week of ADA's work. No generated page is a source for another."""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ada.background import Task
from ada.background_jobs import generate
from ada.diary import bounds, context, safe, take, validate
from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.idle_work import Unit
from ada.models import now_ms
from ada.recap_writer import Sentence
from ada.records import Records, Reversal, WeeklyAccount, WeeklyEdition, WeekPreference
from ada.shelf import approved, pieces
from ada.time_sense import local, zone

FEATURE = "weekly"
KIND = "weekly_page"
PREF = "weekly_due"
GUIDE = """Select the most meaningful revision, mistake, experiment, creation or unresolved question.
Return zero to five distinct sentences. Copy each exactly with its single source number and ordinary topic.
Preserve uncertainty. Do not turn a proposal into progress. A quiet week may select nothing."""


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sentences: list[Sentence] = Field(max_length=5)


class WeeklyWrite(FeatureWrite):
    action: Literal["refresh", "remove", "weekday", "cause"]
    stamp: UUID
    end: date
    weekday: int | None = Field(None, ge=0, le=6, strict=True)
    edition: int | None = Field(None, ge=1, le=8, strict=True)
    source: UUID | None = None


class WeeklyLine(BaseModel):
    source: str
    kind: str
    day: date
    text: str


class WeeklyView(BaseModel):
    stamp: str
    end: date
    start: date
    zone: str
    weekday: int
    revision: int
    edition: int
    changed: bool
    latest: bool
    removed: bool
    count: int
    lines: list[WeeklyLine]
    weeks: list[date]
    detail: str | None = None


def period(end, name):
    return bounds(end - timedelta(days=7), name)[0], bounds(end, name)[0]


def check(result, data):
    return all(x.topic == "ordinary" for x in result.sentences) and validate(result, data)


def collect(f, s, state, end, name):
    """Project typed outcomes. Only controlled lines can enter model input."""
    start, finish = period(end, name)
    items = {}

    def add(kind, row, when, text, detail, extra=""):
        if not when or not start <= when < finish or when > s.instant or not safe(text):
            return
        day = local(when, zone(name)).date()
        token = s.address(KIND, [row.id, row.revision, day.isoformat(), kind, extra, text])
        line = WeeklyLine(source=token, kind=kind, day=day, text=text)
        items[token] = (
            when,
            line,
            f"{day} · {kind} · {row.id} · revision {row.revision}\n" + detail[:1250],
        )

    def rows(kind):
        return s.available(s.db.scalars(s._rows(kind).filter_by(quarantined=False)))

    if approved(state, "style"):
        signals = {
            "helped": "You marked my approach helpful.",
            "unhelpful": "You said my approach did not help.",
            "wrong": "You flagged my answer as wrong.",
            "progress": "You reported progress. Its cause is uncertain.",
            "bad_timing": "You flagged the timing of my response.",
        }
        for row, v in rows("style_vote"):
            if v.signal in signals:
                add(
                    "Feedback",
                    row,
                    v.event_at,
                    signals[v.signal],
                    f"Owner feedback · {v.setting} · {v.signal}",
                )
        for row, v in rows("style_trial"):
            add(
                "Teaching",
                row,
                v.event_at,
                f"I proposed a {v.method} experiment. Its effect was unknown.",
                f"Proposed method · {v.method} · {v.setting}",
            )
    if approved(state, "memory_changes"):
        for row, v in rows("memory_change"):
            if v.target_kind != "claim" or not start <= row.created_at < finish:
                continue
            verified = f.changes.describe(s, row, v)
            if verified.available:
                add(
                    "Memory review",
                    row,
                    row.created_at,
                    "A checked memory changed. Its source is still available.",
                    f"{v.actor} · {v.cause} · " + verified.detail,
                )
    if approved(state, "self_study"):
        from ada.study_desk import note_now

        for row, n in rows("study_note"):
            if not start <= n.event_at < finish:
                continue
            try:
                note_now(s, n)
            except ServiceError as e:
                if e.status in (404, 409, 410):
                    continue
                raise
            result = {
                "supported": "I marked a prediction supported by the passage.",
                "contradicted": "I marked my prediction contradicted by the passage.",
                "unresolved": "My prediction is still an open question.",
            }.get(n.verdict)
            if result:
                add(
                    "Study",
                    row,
                    n.event_at,
                    result + f" My separate source check scored {n.score} of 3.",
                    f"Passage {n.ordinal} · characters {n.start}–{n.end} · {n.document}\nPrediction · {n.prediction}\nExcerpt · {n.quote}\nUnresolved · {n.uncertainty}",
                )
    if approved(state, "notebook"):
        from ada.notebook import listing

        for plan in listing(f, s).items:
            if plan.study and not approved(state, "self_study"):
                continue
            for obs in plan.entries:
                if obs.kind != "observed" or obs.withdrawn or not start <= obs.at < finish:
                    continue
                from decimal import Decimal

                from ada.notebook import convert

                value = convert(obs.value, obs.unit, plan.unit)
                matches = sum(
                    Decimal(str(r.low)) <= value <= Decimal(str(r.high)) for r in plan.rivals
                )
                outcome = (
                    "fell outside every predicted range"
                    if not matches
                    else "matched overlapping ranges"
                    if matches > 1
                    else "matched one predicted range"
                )
                add(
                    "Notebook",
                    s.by_id(obs.id),
                    obs.at,
                    f"One observation {outcome}. This alone does not establish a cause.",
                    f"Prediction {plan.id} · edition {plan.edition} · {plan.metric}\nObservation · {obs.value} {obs.unit}\n{plan.conditions}",
                )
    if approved(state, "opinions"):
        for view in f.positions.page(s).items:
            for step in view.changes:
                if step.origin == "study" and not approved(state, "self_study"):
                    continue
                if step.origin == "notebook" and not approved(state, "notebook"):
                    continue
                if not start <= step.at < finish:
                    continue
                reason = {
                    "supports": "a supporting",
                    "challenges": "an opposing",
                    "unresolved": "an inconclusive",
                }[step.position]
                add(
                    "Position",
                    s.by_id(str(step.id)),
                    step.at,
                    f"I recorded {reason} argument. My assessment remains open to revision.",
                    f"{view.claim}\nBasis · {step.basis}\nRecorded change · {step.before} to {step.after}\nOpen test · {step.test}",
                )
    if approved(state, "shelf"):
        for item, versions, *_ in pieces(s, state):
            if item.away:
                continue
            for n, (row, v) in enumerate(versions, 1):
                if row.kind != "shelf_item":
                    continue
                piece = v.piece
                text = (
                    "I revised a creative piece for a different audience."
                    if n > 1 and v.audience != getattr(versions[n - 2][1], "audience", "general")
                    else "I revised a creative piece."
                    if n > 1
                    else "I drafted an analogy for the shelf."
                    if piece.medium == "analogy"
                    else f"I drafted a {piece.medium} for the shelf."
                )
                add(
                    "Shelf",
                    row,
                    v.event_at,
                    text,
                    f"Fiction or illustration · {piece.title}\nEdition {n} · {v.audience}\n{piece.purpose}",
                )
    return dict(sorted(items.items(), key=lambda pair: (pair[1][0], pair[0])))


def latest(today, weekday):
    return today - timedelta(days=(today.weekday() - weekday) % 7)


class Report:
    def __init__(self, f, s, state, end=None, edition=None):
        self.s = s
        name, zone_rev, now = context(f, s, state)
        self.pref = s.find(PREF, s.scope)
        self.weekday = s.open(self.pref).weekday if self.pref else 6
        due = latest(now.date(), self.weekday)
        requested = end or due
        require(date(1971, 1, 8) <= requested <= now.date(), 409, "week_changed")
        # A changed local day cannot mint a second page for the same ISO week.
        self.anchor = s.address(KIND, list(requested.isocalendar()[:2]))
        self.row = row = s.find(KIND, self.anchor)
        self.x = x = s.open(row) if row else WeeklyAccount(end=str(requested), zone=name)
        self.end = date.fromisoformat(x.end)
        self.current = self.anchor == s.address(KIND, list(due.isocalendar()[:2]))
        require(
            (requested == due and self.current) or (row and end == self.end), 409, "week_changed"
        )
        self.ready = period(self.end, x.zone)[1] <= s.instant
        self.rev = row.revision if row else 0
        self.options = options = (
            {} if x.removed or not self.ready else collect(f, s, state, self.end, x.zone)
        )
        self.packet = s.address(KIND, [x.end, x.zone, list(options)])
        self.stamp = s.address(
            KIND,
            [self.anchor, self.rev, self.packet, zone_rev, self.pref.revision if self.pref else 0],
        )
        number = edition if edition is not None else len(x.editions)
        require(
            0 <= number <= len(x.editions) and (edition is None or number > 0),
            404,
            "week_unavailable",
        )
        selected = x.editions[number - 1] if number else None
        lines = [options[k][1] for k in selected.selected if k in options] if selected else []
        self.result = WeeklyView(
            stamp=self.stamp,
            end=self.end,
            start=self.end - timedelta(days=7),
            zone=x.zone,
            weekday=self.weekday,
            revision=len(x.editions),
            edition=number,
            changed=bool(selected and selected.packet != self.packet),
            latest=self.current and self.ready,
            count=len(options),
            lines=lines,
            weeks=[],
            removed=x.removed,
        )

    def view(self, detail=None):
        weeks = sorted(
            (
                date.fromisoformat(x.end)
                for _, x in self.s.available(
                    self.s.db.scalars(self.s._rows(KIND).filter_by(quarantined=False))
                )
                if not x.removed and x.editions
            ),
            reverse=True,
        )
        return self.result.model_copy(update=dict(weeks=weeks[:104], detail=detail))

    def input(self):
        require(
            self.current and self.ready and not self.x.removed and len(self.x.editions) < 8,
            409,
            "week_changed",
        )
        rows = take(list(self.options.values()), 16)
        evidence = dict(
            items=[
                dict(n=j, line=line.text, day=str(line.day))
                for j, (_, line, _) in enumerate(rows, 1)
            ]
        )
        return Input(GUIDE, evidence, version=self.stamp)

    def publish(self, result):
        entries = take(list(self.options), 16)
        selected = [entries[i - 1] for i in sorted(x.sources[0] for x in result.sentences)]
        new = WeeklyEdition(packet=self.packet, at=self.s.instant, selected=selected)
        account = self.x.model_copy(
            update=dict(editions=[*self.x.editions, new], event_at=self.s.instant)
        )
        self.s.save(KIND, account, anchor=self.anchor, expected=self.rev)


class Weekly:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms

    def read(self, db, u, sid, b=None, *, worker=False, end=None, edition=None):
        f = self.f
        state = f.require(
            db, u, sid, FEATURE, revision=b.expected_revision if b else None, background=worker
        )
        require(not b or state.epoch == b.epoch)
        s = Records(f.history, db, u, sid, instant=f.idle.clock() if worker else self.clock())
        with s.read_index():
            return Report(f, s, state, b.end if b else end, b.edition if b else edition)

    def scheduled(self, s, state):
        f = self.f
        report = Report(f, s, state)
        if report.rev or not report.options or not report.ready:
            return
        owner, sid, key = s.user.id, s.scope, report.anchor

        def perform(window):
            unit = Unit("diary", FEATURE, key, window.start, window.end, state.revision)

            def fresh(db, u):
                current = self.read(db, u, sid, worker=True)
                require(current.stamp == report.stamp and not current.rev, 409, "week_changed")
                return current

            def publish(db, u, result):
                fresh(db, u).publish(result)
                return key

            return generate(
                f,
                owner,
                sid,
                unit,
                window,
                "weekly",
                Selection,
                lambda db, u: fresh(db, u).input(),
                publish,
                validate=check,
            )

        return Task("diary", FEATURE, key, perform, model=True)

    def action(self, p, sid, b):
        f = self.f
        op = str(b.operation_id)
        remove = b.action == "remove"

        def receipt(report, bind):
            report.s.save("memory_receipt", Reversal(binding=bind), anchor=op)

        with f.protected_change(p, sid, erases=remove) as (db, u, fence):
            report = self.read(db, u, sid, b)
            s = report.s
            bind = fingerprint(u, sid + FEATURE, b)
            if old := s.find("memory_receipt", op):
                require(s.open(old).binding == bind)
                return self.read(db, u, sid).view()
            require(report.stamp == str(b.stamp), 409, "week_changed")
            if b.action == "cause":
                line = next((v for v in report.result.lines if v.source == str(b.source)), None)
                require(line, 404, "week_unavailable")
                return report.view(report.options[line.source][2])
            if b.action == "weekday":
                require(b.weekday is not None, 422)
                s.save(
                    PREF,
                    WeekPreference(weekday=b.weekday),
                    anchor=s.scope,
                    expected=report.pref.revision if report.pref else 0,
                )
            elif remove:
                require(report.row and not report.x.removed)
                fence()
                s.history.erase(db, u, [report.row])
                s.save(
                    KIND,
                    WeeklyAccount(end=report.x.end, zone=report.x.zone, removed=True),
                    anchor=report.anchor,
                )
            else:
                report.input()
                if not report.options:
                    return report.view()
            if b.action != "refresh":
                receipt(report, bind)
                return self.read(db, u, sid, end=b.end if remove else None).view()

        def fresh(db, u):
            report = self.read(db, u, sid, b)
            require(
                report.stamp == str(b.stamp) and not report.s.find("memory_receipt", op),
                409,
                "week_changed",
            )
            return report

        def finish(db, u, result):
            report = fresh(db, u)
            report.publish(result)
            receipt(report, bind)
            return self.read(db, u, sid).view()

        return f.generation.run(
            p,
            sid,
            FEATURE,
            b.expected_revision,
            "weekly",
            Selection,
            lambda db, u: fresh(db, u).input(),
            finish,
            validate=check,
        )


def weekly_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/weekly"
    f.weekly = weekly = Weekly(f)
    f.background.providers[FEATURE] = weekly.scheduled

    @api.get(path, response_model=WeeklyView)
    def weekly_page(
        scope_id: UUID, end: date | None = None, edition: int | None = None, principal=auth
    ):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, u):
            return weekly.read(db, u, sid, end=end, edition=edition).view()

    @api.post(path, response_model=WeeklyView)
    def choose_week(scope_id: UUID, body: WeeklyWrite, principal=auth):
        return weekly.action(principal, str(scope_id), body)
