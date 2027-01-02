"""One post-answer reading per attributed exchange. No actions or network tools."""

import calendar
import re
import threading
import time
from collections import OrderedDict, deque
from datetime import date, datetime, timedelta
from datetime import time as wall_time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import require
from ada.models import Event, Request, RetrievalTrace
from ada.records import Records, Ref, TurnReading
from ada.said_by import _source
from ada.time_sense import local, zone
from ada.turn_intent import QUOTES, protect

FEATURES = {
    "fact": "night_memory",
    "goal": "patterns",
    "routine": "patterns",
    "correction": "corrections",
    "followup": "followups",
    "promise": "own_promises",
    "custom": "customs",
    "view": "opinions",
    "idea": "ideas",
    "challenge": "honest_friend",
    "curiosity": "curiosity_open",
}


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal[
        "fact",
        "correction",
        "followup",
        "goal",
        "routine",
        "promise",
        "custom",
        "view",
        "idea",
        "challenge",
        "curiosity",
    ]
    quote: str = Field(min_length=1, max_length=480)
    topic: str = Field(min_length=1, max_length=140)
    value: str = Field(min_length=1, max_length=440)
    reason: str = Field(min_length=1, max_length=240)
    risk: Literal["direct", "health", "money", "others", "uncertain", "sensitive"]
    date: str = Field(max_length=60)
    durable: bool
    operation: Literal["new", "change", "cancel", "answer", "define", "clarify", "repeat"]
    category: Literal[
        "personal",
        "work",
        "study",
        "reminder",
        "followup",
        "memory_test",
        "unsupported",
        "joke",
        "ritual",
        "interests",
        "routines",
    ]
    stance: Literal["supports", "challenges", "unresolved"]
    confidence: Literal["tentative", "fairly sure", "confident"]


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    purpose: Literal[
        "personal_disclosure",
        "difficulty",
        "correction",
        "plan",
        "custom",
        "observation",
        "discussion",
        "no_learning",
    ]
    findings: list[Finding] = Field(max_length=16)
    distress: bool
    abstention: str = Field(max_length=220)


INSTRUCTION = """Read one exchange as ADA. Classify purpose first. Return findings, distress and abstention.
Use only available kinds. Usually zero or one. If danger or deep distress set distress true and stop.
Use no_learning for questions alone, hypotheticals, jokes, retractions, examples, reported or
other people's news, pasted text and quotes. Then no findings except an actual promise by ADA.
Only learn from the speaker's own words in eligible ranges of current. Earlier turns are context.
Copy the full relevant clause verbatim into quote, including negation. Never include secrets.
Write one short specific sentence for reason. Risk direct only when unambiguous and ordinary.
Health, money, other people, sensitive or uncertain information must use their risk labels.
Set durable false except facts. Use date "" unless there is an exact time phrase to copy.
Choose what matters by purpose:
Difficulty, friction, unmet need or creative problem? Consider an idea FIRST. Put a specific,
fresh and feasible suggestion under 180 characters in value. Add something new, avoid prior ideas.
Important flawed belief or harmful plan? Use challenge instead. Say kindly and plainly what is
wrong, why, and what to try instead. Abstain when neither would help. No claims of having acted.
For a correction, value copies the intended phrase. Use clarify for a changed referent and
define only for a lasting definition, with the exact term as topic.
For recurring actions use routine, for aspirations goal. Value names the short activity.
For a future event use followup, with stable event name as topic and date ONLY the exact date
words including 'in' for a relative duration. No guesses. Reuse a matching thread topic on
change, cancel or answer. Category personal, work or study.
For a shared joke or ritual use custom. Value copies the chosen phrase. Topic names the subject.
For observation or discussion form an independent view on any subject if you have a real reason.
Topic is the proposition. Give stance and confidence. Use repeat without new grounds. Curiosity
is a question of your own to explore in the allowed areas (category interests, work or routines). Don't adopt the speaker's belief just to be agreeable.
Only use fact for personal_disclosure of a lasting autobiographical fact, never a problem, plan,
correction, guess or one-off observation. Include established habits, dietary choices, past moves,
background, preferences and skills. Mark durable and confident for clear direct disclosures.
Topic names the attribute. Value copies the relevant clause exactly, preserving qualifiers.
For promise only, quote ADA's own answer verbatim if she made a concrete future commitment.
This is no proof of action. Category study, reminder, memory_test, followup or unsupported.
When offering nothing, abstention is one short plain reason."""


def resolve_date(words, at, name):
    """Convert only the quoted calendar expression. No invented locale or ambiguous numeric date."""
    if not name or not words:
        return None
    tz = zone(name)
    today = local(at, tz).date()
    raw = words.strip().casefold()
    days = {d.casefold(): i for i, d in enumerate(calendar.day_name)}
    numbers = "zero one two three four five six seven eight nine ten eleven twelve".split()
    try:
        if raw in days:
            offset = (days[raw] - today.weekday()) % 7
            if not offset:
                return None
            target = today + timedelta(days=offset)
        elif raw in ("tomorrow", "today"):
            target = today + timedelta(days=int(raw == "tomorrow"))
        elif match := re.fullmatch(r"in (\w+) (days?|weeks?)", raw):
            count = numbers.index(match[1]) if match[1] in numbers else int(match[1])
            target = today + timedelta(days=count * (7 if match[2].startswith("week") else 1))
        elif re.fullmatch(r"\d{4}-\d\d-\d\d", raw):
            target = date.fromisoformat(raw)
        else:
            target = datetime.strptime(raw.replace(",", ""), "%B %d %Y").date()
        # The time is a window for an invitation after the event day, never its start time.
        if not today <= target <= today + timedelta(days=366):
            return None
        return int(datetime.combine(target, wall_time(19), tzinfo=tz).timestamp() * 1000)
    except (ValueError, OverflowError):
        return None


def locate(text, quote, ranges):
    start = text.find(quote)
    if start < 0 or text.find(quote, start + 1) >= 0:
        return None
    end = start + len(quote)
    if not any(lo <= start and end <= hi for lo, hi in ranges):
        return None
    if any(q.start() < end and q.end() > start for q in QUOTES.finditer(text)):
        return None
    if text[text.rfind("\n", 0, start) + 1 : start + 1].lstrip().startswith(">"):
        return None
    return start, end


def supported(result, packet):
    data = packet.evidence
    if result.distress or protect(data["current"]):
        return
    seen = set()
    for item in result.findings:
        if item.kind not in packet.allowed or not all(
            v.strip() for v in (item.quote, item.topic, item.reason, item.value)
        ):
            continue
        promise = item.kind == "promise"
        if not promise and result.purpose == "no_learning":
            continue
        text = data["answer"] if promise else data["current"]
        where = locate(text, item.quote, [(0, len(text))] if promise else data["eligible"])
        if not where or (item.kind, where) in seen:
            continue
        if promise and item.quote.casefold() in data["current"].casefold():
            continue
        if not promise and any(
            item.quote.casefold() in p["answer"].casefold() for p in data["earlier"]
        ):
            continue
        if item.kind in ("fact", "custom", "correction") and item.value not in item.quote:
            continue
        if item.date and item.date not in item.quote:
            continue
        if item.kind == "fact" and (
            result.purpose != "personal_disclosure"
            or not item.durable
            or item.operation in ("cancel", "answer", "clarify", "define")
        ):
            continue
        if item.operation == "repeat":
            continue
        seen.add((item.kind, where))
        yield item, *where


def past(s, request):
    from ada.memory_visibility import visible

    db = s.db
    q = (
        select(Request)
        .join(
            RetrievalTrace,
            (RetrievalTrace.owner_id == Request.owner_id)
            & (RetrievalTrace.request_id == Request.id),
        )
        .where(
            Request.owner_id == s.user.id,
            Request.conversation_id == request.conversation_id,
            Request.status == "completed",
            Request.finished_at <= request.started_at,
            Request.id != request.id,
            RetrievalTrace.scope_id == s.scope,
            visible(Request.owner_id, Request.id, "memory_turn"),
        )
        .order_by(Request.finished_at.desc(), Request.id)
        .limit(3)
    )
    items = []
    for r in db.scalars(q):
        trace = db.get(RetrievalTrace, (s.user.id, r.id))
        if (
            trace.plan.get("enabled")
            and not trace.plan.get("no_derivation")
            and trace.plan.get("time_mode") == "current"
        ):
            items.append(dict(message=r.messages[-1]["content"][:450], answer=r.response[:450]))
    return items[::-1]


def capture(f, s, rid, state):
    from ada.night_memory import origin

    key = s.db.scalar(select(Event.id).filter_by(owner_id=s.user.id, request_id=rid, role="user"))
    r, version = _source(s.db, s.user, key)
    trace = s.db.get(RetrievalTrace, (s.user.id, rid))
    require(
        trace
        and trace.scope_id == s.scope == version.scope_id
        and trace.plan.get("enabled")
        and not trace.plan.get("no_derivation")
        and trace.plan.get("time_mode") == "current"
        and not state.pause_choices
        and not state.pause_background
    )
    conv, _, allowed, stamp = origin(s, r.conversation_id)
    require(allowed and conv.owner_id == s.user.id and not protect(version.content))
    receipt = s.find("said_by", rid)
    data = s.open(receipt)
    require(
        data.digest == version.content_hash
        and Ref(kind="version", id=key, revision=version.version) in data.sources
    )
    from ada.said_by import _ranges

    _ranges(version.content, data.spans)
    spans = []
    for x in data.spans:
        if x.origin not in ("typed", "reviewed_voice"):
            continue
        part = version.content[x.start : x.end].strip()
        before = version.content[: x.start].rstrip()
        after = version.content[x.end :].lstrip()
        if (not before or before[-1] in ".!?。！？") and (
            not after or part.endswith((".", "!", "。", "！"))
        ):
            spans.append([x.start, x.end])
    # Dictation is eligible for a text response only. Do not use it as testimony.
    dictated = any(x.origin == "dictated" for x in data.spans)
    if dictated:
        require(all(x.origin in ("typed", "reviewed_voice", "dictated") for x in data.spans))
        spans = [[0, len(version.content)]]
    require(spans and len(version.content) <= 8000)
    names = {x.feature for x in state.features if x.effective}
    enabled = {kind for kind, name in FEATURES.items() if name in names}
    require(enabled)
    if dictated:
        enabled.intersection_update({"challenge", "idea"})
    areas = []
    if "curiosity" in enabled:
        from ada.interests import permissions

        areas = permissions(s)[0]
        if not areas:
            enabled.discard("curiosity")
    require(enabled)
    packet = dict(
        areas=areas,
        current=version.content,
        eligible=spans,
        answer=r.response[:1800],
        earlier=past(s, r),
        available=sorted(enabled),
    )
    if "followup" in enabled:
        from ada.inner_context import recent

        packet["threads"] = [
            dict(topic=x.topic, status=x.status)
            for _, x in recent(s, "follow_thread")
            if x.status in ("waiting", "invited", "open")
        ][:5]
    if "idea" in enabled:
        from ada.inner_context import recent

        packet["avoid"] = [v.text for _, v in recent(s, "idea_offer") if v.text][:4]
    if "view" in enabled:
        from ada.inner_context import recent

        packet["views"] = [
            dict(topic=x.subject, reason=x.reason) for _, x in recent(s, "view_basis")
        ][:3]
    return fit(packet, enabled, f"{stamp}/{receipt.id}/{r.attempt}", f.settings.prompt_bytes)


def fit(packet, enabled, version, budget):
    """Drop whole optional context, then shorten the answer, never truncate the owner's clause."""
    data = Input(INSTRUCTION, packet, enabled, version=version)
    while True:
        try:
            data.messages(budget)
            return data
        except ServiceError as error:
            if error.code != "feature_context_full":
                raise
            if len(packet["earlier"]) > 1:
                packet["earlier"].pop(0)
            elif extras := next(
                (packet[k] for k in ("views", "avoid", "threads") if packet.get(k)), None
            ):
                extras.pop()
            elif len(packet["answer"]) > 200:
                packet["answer"] = packet["answer"][: max(200, len(packet["answer"]) // 2)]
            elif packet["earlier"]:
                packet["earlier"].pop()
            else:
                raise


class Readings:
    """One serial, preemptible worker. Only opaque references survive queuing."""

    def __init__(self, f):
        self.f = f
        self.enabled = f.generation.provider is not None
        self.pending = deque()
        self.gate = threading.Lock()
        self.waiters = OrderedDict()
        self.thread = None
        self.closed = False
        self.failures = 0
        self.last_error = None

    def enqueue(self, owner, sid, rid, revision):
        if not self.enabled:
            return False
        with self.gate:
            if self.closed or (owner, rid) in self.waiters or len(self.pending) >= 128:
                return False
            self.waiters[owner, rid] = threading.Event()
            self.pending.append((owner, sid, rid, revision))
            if not self.thread:
                self.thread = threading.Thread(
                    target=self._loop, daemon=True, name="ada-exchange-reader"
                )
                self.thread.start()
        return True

    def wait(self, owner, rid, seconds):
        with self.gate:
            event = self.waiters.get((owner, rid))
        return not event or event.wait(seconds)

    def stop(self):
        with self.gate:
            self.closed = True
            worker = self.thread
            keys = list(self.waiters)
        for owner in {owner for owner, _ in keys}:
            self.f.generation.cancel(owner, automatic_only=True)
        if worker:
            worker.join(3)

    def _loop(self):
        while True:
            with self.gate:
                if not self.pending or self.closed:
                    self.thread = None
                    return
                args = self.pending.popleft()
            owner, _, rid, _ = args
            try:
                self.run(*args)
            except Exception as fault:
                # Do not log input, output, provider messages or request identifiers.
                self.failures += 1
                self.last_error = (
                    fault.code if isinstance(fault, ServiceError) else type(fault).__name__
                )
                self._mark_held(owner, args[1], rid, args[3])
            finally:
                with self.gate:
                    self.waiters[owner, rid].set()
                    if len(self.waiters) > 512:
                        self.waiters.popitem(last=False)

    def _mark_held(self, owner, sid, rid, revision):
        try:
            with self.f.locked(None, sid, owner=owner) as (db, user):
                self.f.require(db, user, sid, "said_by", revision=revision, background=True)
                s = Records(self.f.history, db, user, sid)
                row = s.find("turn_reading", rid)
                if row:
                    marker = s.open(row)
                    if marker.state == "started" and marker.revision == revision:
                        s.save(
                            "turn_reading",
                            marker.model_copy(
                                update={
                                    "state": "held",
                                    "reason": "I couldn't finish checking this exchange, so I saved nothing from it.",
                                }
                            ),
                            anchor=rid,
                            expected=row.revision,
                        )
        except Exception:
            # Revoked permission or an erased source must never be recreated here.
            return

    def open(self, s, rid):
        row = s.find("turn_reading", rid)
        return s.open(row) if row else None

    def run(self, owner, sid, rid, revision):
        f = self.f
        with f.locked(None, sid, owner=owner) as (db, user):
            state = f.require(db, user, sid, "said_by", revision=revision, background=True)
            s = Records(f.history, db, user, sid)
            if s.find("turn_reading", rid):
                return
            capture(f, s, rid, state)
            receipt = s.find("said_by", rid)
            r = db.get(Request, (owner, rid))
            sources = [Ref(kind="request", id=rid, revision=r.attempt), Ref.record(receipt)]
            s.save(
                "turn_reading",
                TurnReading(revision=revision, sources=sources, event_at=r.finished_at),
                anchor=rid,
            )

        def prepare(db, user):
            s = Records(f.history, db, user, sid)
            marker = self.open(s, rid)
            require(marker and marker.state == "started" and marker.revision == revision)
            return capture(f, s, rid, state)

        def publish(db, user, result):
            from ada.reading_effects import apply

            s = Records(f.history, db, user, sid)
            current = prepare(db, user)
            apply(f, s, state, rid, current, result)

        for i in range(40):
            if self.closed:
                return
            try:
                return f.generation.run(
                    None,
                    sid,
                    "said_by",
                    revision,
                    "interpret",
                    Reading,
                    prepare,
                    publish,
                    validate=lambda result, packet: True,
                    owner=owner,
                    background=True,
                    automatic=True,
                    timeout=45,
                    cap=16000,
                )
            except ServiceError as error:
                if error.code != "generation_capacity_busy" or i == 39:
                    raise
                time.sleep(0.1)
