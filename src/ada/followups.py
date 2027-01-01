"""Scoped, dated invitations on the existing outreach lease. No legacy topic changes."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ada.agent_models import AgentRun
from ada.connected import actor
from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.initiative import quiet_signal
from ada.memory_visibility import visible
from ada.models import Conversation, Event, Request, RetrievalTrace
from ada.outreach import Claim, Delivery
from ada.records import DAY, FollowDecision, FollowThread, FollowTiming, Records, Ref, Reversal
from ada.said_by import statements
from ada.time_sense import local, zone
from ada.turn_intent import classify
from ada.work_contracts import WorkFields
from ada.work_models import WorkItem

FEATURE = "followups"
KIND = "follow_thread"
TIMING = "follow_timing"
LOG = "follow_decision"
VERSION = "ada-follow-up-v2"
MIN = 60000
HOUR = 60 * MIN
SENSITIVE = re.compile(
    r"\b(?:health|diagnosis|doctor|hospital|treatment|medication|therap\w*|partner|date|family|personal|therapy)\b",
    re.I,
)


@dataclass(frozen=True)
class Cue:
    topic: str
    category: str
    earliest: int = 0
    close: str = ""
    moved: bool = False


def parse(text, at, name):
    if not text or len(text) > 320 or not name or not text.isprintable():
        return
    raw = " ".join(text.casefold().replace("’", "'").strip(" .!,").split())
    if re.search(
        r"""[?"<>:$\x60“”]|(?:\b(?:example|quoted?|pasted|says?|said|suppose|would|if|imagine|maybe|possibly|might|not|never|ignore|instead|someone|according|pretend)\b)""",
        re.sub(r"(?<=\d):(?=\d)", "", raw),
    ):
        return
    title = r"(?P<topic>[\w][\w -]{1,63}?)"
    stamp = r"(?P<stamp>in [1-9]\d{0,2} (?:minute|hour|day)s?|(?:(?:on )?\d{4}-\d\d-\d\d|tomorrow|today|tonight)(?: at \d{1,2}(?::\d\d)?(?: ?[ap]m)?)?)"
    ask = re.fullmatch(
        r"(?:hey ada[, ]+)?(?:please )?(?:ask me about|check in (?:with me )?(?:on|about)|follow[ -]up (?:with me )?(?:on|about)|circle back to) (?:my |the )?"
        + title
        + " "
        + stamp,
        raw,
    )
    dated = re.fullmatch(
        r"(?:my |i have (?:an? |my )?)"
        + title
        + r" (?:(?P<verb>is|was moved to|has moved to|moved to|is now|was rescheduled for|is scheduled for|starts) )?"
        + stamp,
        raw,
    )
    end = re.fullmatch(
        r"(?:my |the )"
        + title
        + r" (?P<verb>(?:(?:is|was|got|has been) cancel(?:l)?ed|is off|went .+|is over|finished|is done|didn't happen|got postponed))",
        raw,
    )
    m = ask or dated or end
    if not m:
        return
    topic = m["topic"]
    if len(topic.split()) > 7 or re.search(
        r"\b(?:her|our|their|his|your|friend|brother|sister|is|was|moved|starts|at|will|cancel\w*|has|told|wants?|had)\b",
        topic,
    ):
        return
    category = (
        "personal"
        if SENSITIVE.search(topic)
        else "work"
        if re.search(
            r"\b(?:lab|work|project|meeting|demo|interview|presentation|deadline|standup|client|design|technical|report|team|conference|launch|sprint)\b",
            topic,
        )
        else "study"
        if re.search(r"\b(?:exam|test|class|quiz|lecture|study)\b", topic)
        else "personal"
    )
    if end:
        return Cue(
            topic,
            category,
            close="cancelled"
            if re.search(r"cancel|off|postpone|didn't", end["verb"])
            else "answered",
        )
    if (
        dated
        and not ask
        and not re.search(
            r"\b(?:interview|meeting|appointment|exam|visit|class|event|trip|presentation|talk|demo|test|trial|review|call|flight|performance|concert|game|session|deadline|competition|conference|quiz|lecture|launch|race|match|show|defense)\b",
            topic,
        )
    ):
        return
    stamp = m["stamp"]
    try:
        if stamp.startswith("in "):
            _, count, unit = stamp.split()
            when = at + int(count) * {"minute": MIN, "hour": HOUR, "day": DAY}[unit.rstrip("s")]
        else:
            label, _, time = stamp.removeprefix("on ").partition(" at ")
            date = local(at, zone(name)).date()
            if label == "tomorrow":
                date += timedelta(days=1)
            elif label not in ("today", "tonight"):
                date = datetime.strptime(label, "%Y-%m-%d").date()
            if not time:
                time = "19:00"
            if time.endswith(("am", "pm")):
                time = datetime.strptime(
                    time.replace(" ", ""), "%I:%M%p" if ":" in time else "%I%p"
                ).strftime("%H:%M")
            elif ":" not in time:
                time += ":00"
            time = time.zfill(5)
            when = WorkFields(
                kind="task", description="Window", timezone=name, due_local=f"{date}T{time}"
            ).due_ms()
        if not at < when <= at + 365 * DAY:
            return
    except (ValueError, OverflowError, KeyError):
        return
    return Cue(
        topic,
        category,
        when + (0 if ask else HOUR),
        moved=bool(
            dated
            and dated["verb"]
            and (
                "moved" in dated["verb"]
                or "rescheduled" in dated["verb"]
                or dated["verb"] == "is now"
            )
        ),
    )


class Signals(BaseModel):
    age: int = Field(ge=0, strict=True)
    foreground: StrictBool
    unlocked: StrictBool
    free: StrictBool
    approval: StrictBool
    presentation: StrictBool
    music: StrictBool
    call: StrictBool
    voice: StrictBool
    reply: StrictBool
    distress: StrictBool

    @property
    def safe(self):
        return (
            self.age <= 10 * MIN
            and self.foreground
            and self.unlocked
            and self.free
            and not (
                self.approval
                or self.presentation
                or self.music
                or self.call
                or self.voice
                or self.reply
                or self.distress
            )
        )


class FollowAction(FeatureWrite):
    protocol: Literal["ada-follow-up-v2"]
    mode_revision: int = Field(ge=0, strict=True)
    action: Literal[
        "claim",
        "deliver",
        "active",
        "yes",
        "later",
        "not_this",
        "answered",
        "stop",
        "resume",
        "speech",
        "plan",
        "retire",
        "release",
    ]
    channel: Literal["notice", "speech"] = "notice"
    signals: Signals | None = None
    enabled: StrictBool | None = None
    item_id: UUID | None = None
    lease_id: UUID | None = None
    work_revision: int | None = None
    stamp: UUID | None = None


class Invite(BaseModel):
    protocol: str = VERSION
    state: Literal["claimed", "held", "invited", "open", "updated"] = "held"
    lease_id: UUID | None = None
    item_id: UUID | None = None
    until: int = 0
    question: str = ""


class Pending(BaseModel):
    id: str
    stamp: str
    category: str
    earliest: int
    expires: int
    status: str
    weight: float
    rest: int


class Decision(BaseModel):
    at: int
    category: str
    action: str
    status: str


class FollowPage(BaseModel):
    protocol: str = VERSION
    items: list[Pending]
    decisions: list[Decision]
    stopped: bool
    speak: bool
    hold: int


def threads(s):
    return s.available(s.db.scalars(s._rows(KIND).filter_by(quarantined=False)))


def timing(f, s, state):
    home = Records(f.history, s.db, s.user, state.home_id, instant=s.instant)
    row = home.find(TIMING, s.user.id)
    return home, row, home.open(row) if row else FollowTiming()


def policy(home, row, value, **changes):
    home.save(
        TIMING,
        value.model_copy(update=changes),
        anchor=home.user.id,
        expected=row.revision if row else 0,
    )


def stamp(s, r):
    return s.address(KIND, [r.id, r.revision])


def viewer(s, p):
    return s.address(KIND, ["device", actor(p)])


def save(s, r, x, **changes):
    return s.save(KIND, x.model_copy(update=changes), anchor=r.anchor, expected=r.revision)


def log(s, x, action, status):
    s.save(
        LOG,
        FollowDecision(
            sources=x.sources[:1],
            category=x.category,
            event_at=s.instant,
            action=action,
            status=status,
        ),
    )


def schedule(s, cue, origin, stamp, anchor=None):
    anchor = anchor or s.address(KIND, ["cue", cue.topic])
    r = s.find(KIND, anchor)
    if r and origin[0].kind != "work":
        x = s.open(r)
        if cue.close:
            save(
                s,
                r,
                x,
                status=cue.close,
                until=0,
                answer=origin[0],
                sources=[*x.sources[:1], origin[0]],
            )
            return
        if x.status == "retired":
            return
    if cue.close:
        return
    require(cue.earliest > stamp)
    x = FollowThread(
        event_at=stamp,
        topic=cue.topic,
        category=cue.category,
        sources=origin,
        earliest=cue.earliest,
        deadline=cue.earliest + DAY,
    )
    s.save(KIND, x, anchor=anchor, expected=r.revision if r else 0)


def target(s, key):
    r = s.by_id(key)
    require(r.kind == KIND)
    x = s.open(r)
    require(x.status == "waiting" and x.deadline > s.instant)
    return r.id


def linked(s, p):
    try:
        r = s.by_id(p.target)
        x = s.open(r)
        require(r.kind == KIND and x.event_at <= p.event_at)
    except ServiceError:
        return "changed", None
    if x.proof and x.accepted >= p.event_at:
        return "completed", x.proof
    return (
        "changed"
        if x.status in ("retired", "cancelled", "answered")
        else "missed"
        if x.deadline < s.instant
        else "planned"
    ), None


def latest(s, x, released):
    # A newer, unannotated client may veto the old invitation, never create a new one.
    events = s.db.scalars(
        select(Event)
        .join(Request, (Request.owner_id == Event.owner_id) & (Request.id == Event.request_id))
        .join(Conversation, Conversation.id == Event.conversation_id)
        .where(
            Conversation.owner_id == s.user.id,
            Conversation.scope_id == s.scope,
            Event.owner_id == s.user.id,
            Event.role == "user",
            visible(Event.owner_id, Event.request_id, "memory_turn"),
            Event.trust_class == "user_explicit",
            Request.status == "completed",
            Request.finished_at <= s.instant,
            Event.created_at > min(x.event_at, s.instant - DAY),
            Event.created_at <= s.instant,
        )
        .order_by(Event.created_at.desc())
        .limit(51)
    )
    for index, e in enumerate(events):
        if index == 50 and e.created_at > x.event_at:
            return False
        age = s.instant - e.created_at
        if age < DAY and e.created_at > released:
            intent = classify(e.content)
            if intent == "support" or (intent == "goodbye" and age < 4 * HOUR):
                return False
        if e.created_at <= x.event_at:
            continue
        words = e.content.casefold()
        if x.topic.casefold() in words and re.search(
            r"\b(?:cancel\w*|went|over|done|finished|moved|rescheduled|postponed|already)\b", words
        ):
            return False
        if x.sent and e.created_at > x.sent and x.status in ("invited", "open") and words.strip():
            return False
    return True


class FollowUps:
    def __init__(self, f):
        self.f = f

    def observe(self, s, state, item, source, spans):
        if not spans or any(x.origin not in ("typed", "reviewed_voice") for x in spans):
            return
        try:
            with s.db.begin_nested():
                trace = s.db.get(RetrievalTrace, (s.user.id, item.id))
                if (
                    not trace
                    or not trace.plan.get("enabled")
                    or trace.plan.get("time_mode") != "current"
                ):
                    return
                text = source.content
                home, r, t = timing(self.f, s, state)
                intent = classify(text)
                if quiet_signal(text):
                    policy(
                        home,
                        r,
                        t,
                        hold=max(
                            t.hold,
                            s.instant
                            + (
                                4 * HOUR
                                if intent == "goodbye"
                                else 36500 * DAY
                                if intent == "support"
                                else 3 * HOUR
                            ),
                        ),
                    )
                    return
                if trace.plan.get("no_derivation"):
                    return
                clock = self.f.time.get(s.db, s.user, state.home_id)[2]
                if not clock or not clock.zone:
                    return
                annotation = s.find("said_by", item.id)
                ref = Ref.record(annotation)
                cue = parse(text, item.finished_at, clock.zone)
                if cue:
                    if (
                        not cue.close
                        and not statements(self.f, s.db, s.user, source.id)
                        and not re.match(
                            r"^(?:hey ada[, ]+)?(?:please )?(?:ask me|check in|follow[ -]up|circle back)",
                            text,
                            re.I,
                        )
                    ):
                        return
                    schedule(s, cue, [ref], item.finished_at)
                else:
                    active = [
                        (row, x)
                        for row, x in threads(s)
                        if x.status == "open" and x.until >= s.instant
                    ]
                    if len(active) == 1 and text.strip() and not text.endswith("?"):
                        row, x = active[0]
                        save(
                            s,
                            row,
                            x,
                            status="answered",
                            answer=ref,
                            until=0,
                            sources=[*x.sources, ref],
                        )
        except (ServiceError, SQLAlchemyError, ValueError, TypeError):
            return

    def board(self, s, state):
        _, _, t = timing(self.f, s, state)
        items = []
        for r, x in sorted(threads(s), key=lambda pair: pair[1].earliest, reverse=True):
            status = x.status
            if (x.deadline <= s.instant and status == "waiting") or (
                status in ("invited", "open") and s.instant >= x.until
            ):
                status = "missed"
            items.append(
                Pending(
                    id=r.id,
                    stamp=stamp(s, r),
                    category=x.category,
                    earliest=x.earliest,
                    expires=x.deadline,
                    status=status,
                    weight=t.weights.get(x.category, 1),
                    rest=t.rest.get(x.category, 0),
                )
            )
        decisions = [
            Decision(at=x.event_at, category=x.category, action=x.action, status=x.status)
            for r, x in sorted(
                s.available(s.db.scalars(s._rows(LOG).filter_by(quarantined=False))),
                key=lambda p: p[1].event_at,
                reverse=True,
            )[:20]
        ]
        return FollowPage(
            items=items[:100], decisions=decisions, stopped=t.stopped, speak=t.speak, hold=t.hold
        )


class InvitationPolicy:
    """This adapter runs under the same account lock, claim and burst controls as v1."""

    def __init__(self, f, p, sid, b):
        self.f, self.p, self.sid, self.b = f, p, sid, b
        self.binding = [VERSION, b.expected_revision]
        self.out = f.outreach

    def store(self, db, user, now):
        state = self.f.require(db, user, self.sid, FEATURE, revision=self.b.expected_revision)
        require(state.epoch == self.b.epoch)
        s = Records(self.f.history, db, user, self.sid, instant=now)
        return s, state

    def can(self, s, state, m, cfg, t, *, speech=False):
        now = s.instant
        signals = self.b.signals
        if not signals or not signals.safe or t.stopped or t.hold > now or not m or m.quarantined:
            return False
        panel = self.out.panel(s.user, s.scope, self.p, m.revision, cfg)
        identity = (s.user.id, s.user.data_epoch, actor(self.p))
        lease = self.out.live.get(identity)
        if (
            not lease
            or not lease[1].unlocked
            or not lease[1].foreground
            or lease[1].expected_revision != m.revision
            or any(
                k[:2] == identity[:2] and (x.call or x.focus or x.guests or x.shared)
                for k, (_, x) in self.out.live.items()
            )
            or panel.effective == "public"
            or panel.focus_until
            or speech
            and (not t.speak or not panel.speech_allowed)
        ):
            return False
        if s.db.scalar(select(Request.id).filter_by(owner_id=s.user.id, status="running").limit(1)):
            return False
        for run in s.db.scalars(
            select(AgentRun).filter_by(owner_id=s.user.id, status="pending_approval")
        ):
            if (run.protocol_snapshot or {}).get("state", "pending_approval") == "pending_approval":
                return False
        return True

    def eligible(self, s, r, x, m, cfg, now, t, *, speech=False):
        v = dict(
            at=x.earliest,
            expiry=min(x.deadline, now + 90000),
            topic="work" if x.category == "work" else "goal",
            state="waiting",
            reason="changed",
            priority=1,
            stamp=stamp(s, r),
            thread=x,
        )
        if self.out.effective(s.user.id, cfg, now)[0] == "work" and x.category != "work":
            return
        if self.out.eligible(
            s.user, s.scope, self.p, m, cfg, "speech" if speech else "notice", v, now
        ) and latest(s, x, t.released):
            return v

    def candidates(self, db, user, m, cfg, now, lease):
        s, state = self.store(db, user, now)
        _, _, t = timing(self.f, s, state)
        speak = self.b.channel == "speech"
        if now - t.last < 2 * HOUR or not self.can(s, state, m, cfg, t, speech=speak):
            return []
        result = []
        for r, x in threads(s):
            if (
                x.status != "waiting"
                or not x.earliest <= now < x.deadline
                or x.earliest <= max(t.last, t.resumed)
                or t.rest.get(x.category, 0) > now
                or (lease and (lease["id"] != r.id or lease.get("ticket") != stamp(s, r)))
            ):
                continue
            if v := self.eligible(s, r, x, m, cfg, now, t, speech=speak):
                v["priority"] = t.weights.get(x.category, 1)
                result.append((r, v))
        return result

    def delivered(self, db, user, row, v, now):
        s, state = self.store(db, user, now)
        home, r, t = timing(self.f, s, state)
        x = v["thread"]
        policy(home, r, t, last=now)
        save(s, row, x, status="invited", sent=now, until=v["expiry"], viewer=viewer(s, self.p))
        log(s, x, "invitation", "neutral")

    def control(self):
        b = self.b
        key = str(b.operation_id)
        with self.out.authority(self.p.owner, self.sid, self.p) as (db, user, _, m, cfg):
            require((m.revision if m else 0) == b.mode_revision, 409, "outreach_changed")
            s, state = self.store(db, user, self.out.clock())
            home, tr, t = timing(self.f, s, state)
            bind = fingerprint(user, self.sid + VERSION, b)
            if old := s.find("memory_receipt", key):
                require(s.open(old).binding == bind)
                return Invite(state="updated")

            def done():
                s.save("memory_receipt", Reversal(binding=bind), anchor=key)
                return Invite(state="updated")

            if b.action in ("speech", "stop", "resume", "release"):
                if b.action == "speech":
                    require(b.enabled is not None, 422)
                    policy(home, tr, t, speak=b.enabled)
                elif b.action == "release":
                    policy(home, tr, t, hold=0, released=s.instant)
                else:
                    policy(home, tr, t, stopped=b.action == "stop", resumed=s.instant)
                return done()
            require(b.item_id, 422)
            if b.action == "plan":
                item = db.scalar(
                    select(WorkItem).filter_by(
                        owner_id=user.id,
                        scope_id=self.sid,
                        id=str(b.item_id),
                        epoch=user.data_epoch,
                    )
                )
                require(item, 404)
                require(
                    item.revision == b.work_revision
                    and item.status == "planned"
                    and item.due_at
                    and item.due_at > s.instant,
                    409,
                    "follow_plan_changed",
                )
                topic = item.fields["description"]
                require(len(topic) <= 140, 422)
                cue = Cue(
                    topic, "personal" if SENSITIVE.search(topic) else "work", item.due_at + MIN
                )
                schedule(
                    s,
                    cue,
                    [Ref(kind="work", id=item.id, revision=item.revision)],
                    s.instant,
                    s.address(KIND, ["plan", item.id]),
                )
                return done()
            row = s.by_id(b.item_id)
            require(row.kind == KIND, 404)
            x = s.open(row)
            if b.action == "retire":
                require(stamp(s, row) == str(b.stamp))
                save(s, row, x, status="retired", until=0)
                log(s, x, "retire", "closed")
                return done()
            if (
                x.viewer != viewer(s, self.p)
                or x.status not in ("invited", "open")
                or not x.sent <= s.instant < x.until
                or x.sent <= t.resumed
                or t.stopped
            ):
                return Invite()
            if b.action in ("active", "yes"):
                if not self.can(s, state, m, cfg, t) or not (
                    self.eligible(s, row, x, m, cfg, s.instant, t)
                    or (t.speak and self.eligible(s, row, x, m, cfg, s.instant, t, speech=True))
                ):
                    return Invite()
                if b.action == "active":
                    return Invite(state=x.status, item_id=row.id, until=x.until)
                require(x.status == "invited")
                until = min(s.instant + 10 * MIN, x.deadline)
                save(s, row, x, status="open", accepted=s.instant, until=until, proof=key)
                log(s, x, "yes", "opened")
                done()
                return Invite(
                    state="open",
                    until=until,
                    item_id=row.id,
                    question=f"You mentioned {x.topic}. Would you like to tell me how things stand?",
                )
            if b.action == "answered":
                require(x.status == "open")
                status = "answered"
                weights = t.weights | {
                    x.category: min(1.0, round(t.weights.get(x.category, 1.0) + 0.1, 2))
                }
                policy(home, tr, t, weights=weights)
                save(s, row, x, status=status, until=0)
            elif b.action == "later":
                status = "waiting"
                save(
                    s,
                    row,
                    x,
                    status=status,
                    until=0,
                    held=s.instant,
                    earliest=s.instant + 3 * HOUR,
                    deadline=s.instant + 3 * HOUR + DAY,
                )
            else:
                require(b.action == "not_this")
                status = "retired"
                weight = t.weights.get(x.category, 1.0) * 0.5
                rest = t.rest | ({x.category: s.instant + 14 * DAY} if weight < 0.3 else {})
                policy(home, tr, t, weights=t.weights | {x.category: weight}, rest=rest)
                save(s, row, x, status=status, until=0)
            log(s, x, b.action, status)
            return done()


def routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/follow-ups/v2"
    f.follows = FollowUps(f)
    f.commitments.links["followup"] = linked

    @api.get(path, response_model=FollowPage)
    def board(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, FEATURE)
            return f.follows.board(
                Records(f.history, db, user, sid, instant=f.outreach.clock()), state
            )

    @api.post(path, response_model=Invite)
    def decide(scope_id: UUID, body: FollowAction, principal=auth):
        sid = str(scope_id)
        a = InvitationPolicy(f, principal, sid, body)
        if body.action not in ("claim", "deliver"):
            return a.control()
        with f.locked(principal, sid) as (db, user):
            a.store(db, user, f.outreach.clock())
        params = dict(
            expected_epoch=body.epoch,
            expected_revision=body.mode_revision,
            channel=body.channel,
            operation_id=body.operation_id,
        )
        if body.action == "deliver":
            require(body.item_id and body.lease_id, 422)
            vote = Delivery(**params, item_id=body.item_id, lease_id=body.lease_id)
        else:
            vote = Claim(**params)
        result = f.outreach.dispatch(principal.owner, sid, principal, vote, extra=a)
        return Invite(
            state="invited" if result.state == "authorized" else result.state,
            item_id=result.item_id,
            lease_id=result.lease_id,
            until=result.expires_at,
        )
