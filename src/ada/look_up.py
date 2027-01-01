"""Optional, finite-vocabulary study questions. Only reviewed public terms enter a web run."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select

from ada.chat_library import normal
from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.models import Scope
from ada.notebook import study_source
from ada.records import DAY, LookupDraft, LookupReceipt, LookupRule, LookupUsage, Records, Ref
from ada.research_contracts import ResearchApproval, ResearchCreate, ResearchOutput, ResearchPreview
from ada.time_sense import local, zone
from ada.web_policy import fingerprint as preview_hash

NAME = "look_up"
RULE = "lookup_rule"
SLOT = "lookup_draft"
USAGE = "lookup_usage"
RECEIPT = "lookup_receipt"
LOCAL_TEST = "Repeat one measurement with only one changed condition. Compare it with the locked prediction and keep conflicting results."
# Constrain optional network egress by construction. Never infer public safety from a negative name detector.
PUBLIC = tuple(
    sorted(
        {
            "robotics",
            "sensor latency",
            "wheel slip",
            "encoder",
            "traction",
            "motion planning",
            "control theory",
            "feedback control",
            "signal processing",
            "sensor fusion",
            "robot kinematics",
            "robot dynamics",
            "odometry",
            "actuator",
            "electric motor",
            "torque",
            "battery",
            "frequency response",
            "embedded systems",
            "localization",
            "navigation",
            "path planning",
            "computer vision",
            "optical flow",
            "depth perception",
            "filtering",
            "state estimation",
            "neural networks",
            "machine learning",
            "reinforcement learning",
            "speech recognition",
            "speech synthesis",
            "computer science",
            "data structures",
            "algorithms",
            "operating system",
            "concurrency",
            "software testing",
            "memory management",
            "distributed computing",
            "numerical analysis",
            "probability",
            "statistics",
            "linear algebra",
            "calculus",
            "geometry",
            "matrix multiplication",
            "optimization",
            "error analysis",
            "simulation",
            "measurement",
            "physics",
            "mechanics",
            "energy",
            "thermodynamics",
            "electricity",
            "optics",
            "astronomy",
            "biology",
            "chemistry",
            "music theory",
            "language learning",
            "spaced repetition",
            "retrieval practice",
            "experimental design",
            "scientific method",
            "observation",
            "hypothesis",
            "latency",
            "velocity",
            "acceleration",
            "friction",
            "gearing",
            "circuit analysis",
            "microcontroller",
            "power electronics",
            "human factors",
        }
    )
)


def allowed(value):
    return isinstance(value, str) and value in PUBLIC


class LookupAction(FeatureWrite):
    action: Literal["prepare", "send", "decline", "authorize", "revoke", "study"]
    chat_id: UUID
    query: str | None = Field(None, max_length=60, repr=False)
    stamp: UUID | None = None
    rule_revision: int | None = Field(None, ge=0, strict=True)
    terms: list[str] = Field(default_factory=list, max_length=8, repr=False)
    budget: int | None = Field(None, ge=1, le=10, strict=True)
    note_id: UUID | None = None


class DraftView(BaseModel):
    stamp: str
    query: str
    request: ResearchPreview


class LookupPage(BaseModel):
    rule_revision: int
    choices: list[str]
    terms: list[str]
    project: bool
    destination: str
    until: int
    budget: int
    remaining: int
    available: bool
    reason: str
    alternative: str
    preview: DraftView | None = None
    run: ResearchOutput | None = None


def revoke_grant(s):
    rule = s.find(RULE, s.scope)
    if rule and not rule.quarantined and s.open(rule).terms:
        s.save(RULE, LookupRule(), anchor=s.scope, expected=rule.revision)


def contact(f, sid, principal, db, user, body=None):
    st = f.require(db, user, sid, NAME, revision=body.expected_revision if body else None)
    if body:
        require(body.epoch == st.epoch)
    return Gate(f, Records(f.history, db, user, sid, instant=f.research.clock()), st)


class Gate:
    def __init__(self, f, s, state):
        self.f = f
        self.s = s
        self.state = state
        self.now = s.instant
        self.rules = s.find(RULE, s.scope)
        self.rule = s.open(self.rules) if self.rules else LookupRule()
        self.revision = self.rules.revision if self.rules else 0
        self.project = (
            s.db.scalar(select(Scope.kind).filter_by(owner_id=s.user.id, id=s.scope)) == "project"
        )
        self.home, self.clock_row, clock = f.time.get(s.db, s.user, state.home_id)
        self.tz = zone(clock.zone) if clock and clock.zone else None
        self.usage = self.home.find(USAGE, s.user.id)
        self.events = self.home.open(self.usage).events if self.usage else []
        self.today = self.times(self.events)
        self.reason = (
            "zone_required"
            if not self.tz
            else "broker_unavailable"
            if not (f.research.broker.available and f.research.operator_contact)
            else "ready"
        )
        self.active = self.project and self.rule.until > self.now and bool(self.rule.terms)

    def times(self, events):
        if not self.tz:
            return []
        now = local(self.now, self.tz).date()
        return [v for v in events if local(v, self.tz).date() >= now]

    def page(self, draft=None, run=None):
        return LookupPage(
            rule_revision=self.revision,
            choices=list(PUBLIC),
            terms=self.rule.terms if self.active else [],
            project=self.project,
            destination=self.rule.destination,
            until=self.rule.until,
            budget=self.rule.budget,
            remaining=max(0, 10 - len(self.today)),
            available=self.reason == "ready",
            reason=self.reason,
            alternative=LOCAL_TEST,
            preview=draft,
            run=run,
        )

    def chat(self, key):
        chat = normal(self.s.db, self.s.user.id, str(key))
        require(chat and chat.scope_id == self.s.scope, 404, "conversation_not_found")
        return Ref(kind="conversation", id=chat.id, revision=chat.revision)

    def update(self, b):
        require(b.rule_revision == self.revision, 409, "lookup_consent_changed")
        terms = b.terms
        if b.action == "authorize":
            require(
                self.project
                and terms
                and len(set(terms)) == len(terms)
                and all(map(allowed, terms))
                and b.budget,
                422,
                "public_terms_only",
            )
            require(self.reason == "ready", 503, "lookup_unavailable")
            value = LookupRule(terms=terms, budget=b.budget, until=self.now + 7 * DAY)
        else:
            value = LookupRule()
        self.s.save(RULE, value, anchor=self.s.scope, expected=self.revision)

    def ready(self):
        require(self.reason == "ready", 503, "lookup_unavailable")

    def study(self, b):
        require(
            self.active
            and b.rule_revision == self.revision
            and b.query in self.rule.terms
            and b.note_id
            and self.rule.destination == "en.wikipedia.org",
            409,
            "lookup_consent_changed",
        )
        return study_source(self.f, self.s, b.note_id)[0]

    def charge(self, standing):
        self.ready()
        require(len(self.today) < (self.rule.budget if standing else 10), 429, "lookup_daily_limit")
        events = [t for t in self.events if t >= self.now - 3 * DAY]
        require(len(events) < 64, 429, "lookup_daily_limit")
        self.home.save(
            USAGE,
            LookupUsage(events=[*events, self.now]),
            anchor=self.s.user.id,
            expected=self.usage.revision if self.usage else 0,
        )

    def stamp(self, row):
        return self.s.address(SLOT, [row.id, row.revision])

    def present(self, row, x):
        if (
            x.state != "pending"
            or x.issued > self.now
            or x.request["expires_at"] <= self.now
            or x.consent != self.revision
            or x.scope_revision != self.state.revision
        ):
            return
        return DraftView(
            query=x.query, request=ResearchPreview.model_validate(x.request), stamp=self.stamp(row)
        )

    def select(self, b, chat):
        s = self.s
        row = s.find(SLOT, chat.id)
        sources = [chat]
        if b.action in ("prepare", "study"):
            self.ready()
            require(allowed(b.query), 422, "public_terms_only")
            if b.action == "study":
                sources.append(Ref.record(self.study(b)))
            key = s.address(SLOT, [str(b.operation_id), b.query, chat.id, self.state.revision])
            preview = self.f.research._preview(request(key, b.query))
            preview["preview_hash"] = preview_hash(preview)
            plan = LookupDraft(
                query=b.query,
                request=preview,
                issued=self.now,
                consent=self.revision,
                scope_revision=self.state.revision,
                sources=sources,
                state="pending",
            )
        else:
            require(row and self.stamp(row) == str(b.stamp), 409, "lookup_changed")
            plan = s.open(row)
            require(plan.state == "pending", 409, "lookup_changed")
            require(self.present(row, plan), 410, "lookup_expired")
            if b.action == "send":
                require(plan.query == b.query and allowed(b.query), 409, "lookup_changed")
        if b.action in ("send", "study"):
            self.charge(b.action == "study")
            plan = plan.model_copy(update=dict(state="sent"))
        elif b.action == "decline":
            plan = plan.model_copy(update=dict(state="declined", query="", request={}))
        row = s.save(SLOT, plan, anchor=chat.id, expected=row.revision if row else 0)
        return row, plan


def request(key, query):
    return ResearchCreate(id=key, kind="search", target=query, question=query)


def routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/look-up"

    @api.get(path, response_model=LookupPage)
    def lookup(scope_id: UUID, principal=auth):
        with f.locked(principal, str(scope_id)) as (db, user):
            return contact(f, str(scope_id), principal, db, user).page()

    @api.post(path, response_model=LookupPage)
    def action(scope_id: UUID, body: LookupAction, principal=auth):
        sid = str(scope_id)
        b = body
        key = None
        with f.locked(principal, sid) as (db, user):
            g = contact(f, sid, principal, db, user, b)
            s = g.s
            chat = g.chat(b.chat_id)
            binding = fingerprint(user, path, b)
            if old := s.find(RECEIPT, b.operation_id):
                prev = s.open(old)
                require(prev.binding == binding, 409, "operation_reused")
                if prev.run:
                    run = f.research._owned(db, user.id, prev.run)
                    require(run.scope_id == sid and run.conversation_id == chat.id)
                    return g.page(run=f.research._output(db, run))
                if prev.action == "prepare":
                    r = s.find(SLOT, chat.id)
                    require(
                        r
                        and s.open(r).request.get("id")
                        == s.address(
                            SLOT, [str(b.operation_id), b.query, chat.id, g.state.revision]
                        )
                    )
                    return g.page(g.present(r, s.open(r)))
                return g.page()
            draft = None
            if b.action in ("authorize", "revoke"):
                g.update(b)
            else:
                row, plan = g.select(b, chat)
                draft = g.present(row, plan)
                if plan.state == "sent":
                    key = plan.request["id"]
                    tag = g.stamp(row)
                    clock = g.clock_row.revision
            s.save(
                RECEIPT,
                LookupReceipt(binding=binding, run=key, action=b.action, sources=[chat]),
                anchor=b.operation_id,
            )
            if key is None:
                return contact(f, sid, principal, db, user, b).page(draft)

        # No transaction spans the service's broker call. A lost receipt never re-dispatches.
        def guard():
            try:
                with f.locked(principal, sid) as (db, user):
                    fresh = contact(f, sid, principal, db, user, b)
                    fresh.ready()
                    require(fresh.clock_row.revision == clock and fresh.revision == plan.consent)
                    if b.action == "study":
                        fresh.study(b)
                    latest = fresh.s.find(SLOT, chat.id)
                    require(latest and fresh.stamp(latest) == tag and fresh.s.open(latest) == plan)
                    current = f.research._owned(db, user.id, key)
                    return (
                        current.scope_id == sid
                        and current.conversation_id == chat.id
                        and current.status == "running"
                        and current.lease_until > fresh.now
                        and plan.issued <= fresh.now < plan.request["expires_at"]
                    )
            except ServiceError:
                return False

        uid = principal.owner
        run = f.research.create(
            uid, chat.id, request(key, plan.query), frozen=plan.request, study_scope=sid
        )
        require(run["calls"][0]["preview"]["preview_hash"] == plan.request["preview_hash"])
        approval = ResearchApproval(
            id=b.operation_id, call_id=key, preview_hash=plan.request["preview_hash"]
        )
        result = f.research.approve(
            uid, key, approval, lambda: f.security.current(principal), dispatch=guard
        )
        with f.locked(principal, sid) as (db, user):
            active = contact(f, sid, principal, db, user, b)
            active.chat(chat.id)
            return active.page(run=result)
