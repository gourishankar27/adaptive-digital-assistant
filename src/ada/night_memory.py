"""One selected source at a time. Quiet hours do not grant authority."""

from contextlib import nullcontext
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, or_, select

from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.forget import ForgetAction, get_claim, material
from ada.history_models import HistoryRecord as Row
from ada.idle_work import Unit, Window
from ada.memory import ClaimInput, MemoryService
from ada.memory_changes import verified
from ada.memory_visibility import recovery
from ada.models import Conversation, Event, Request, SourceVersion, now_ms
from ada.night_evidence import (
    NightExtraction,
    Span,
    blocked,
    other_values,
    parse_sentence,
    request,
    review_reason,
    segments,
    supported,
)
from ada.records import (
    DAY,
    DecisionReceipt,
    NightFact,
    NightIdea,
    NightRun,
    NightSource,
    ReadCursor,
    Records,
    Ref,
    Reversal,
    policy,
    protected_value,
)

QUIET = 30 * 60000
MAX_IDEAS = 200
MAX_AUTO = 50


class NightAction(FeatureWrite):
    action: Literal["allow", "exclude", "run", "accept", "dismiss", "undo", "retry"]
    conversation_id: UUID | None = None
    stamp: UUID | None = None
    night: UUID | None = None
    target: UUID | None = None
    token: UUID | None = None
    expires: int | None = None


class NightItem(BaseModel):
    id: UUID
    night: UUID
    date: int
    predicate: str
    value: str
    quote: str
    reason: str
    claim: UUID | None = None
    stamp: UUID | None = None


class NightSummary(BaseModel):
    scope_id: UUID
    allowed: bool = False
    automatic: bool
    stamp: UUID | None = None
    result: str = ""
    ideas: list[NightItem] = []
    saved: list[NightItem] = []
    reviewed: int = 0
    quarantined: int = 0
    affected: int = 0
    protected: int = 0
    token: UUID | None = None
    expires: int | None = None
    nights: list[UUID] = []
    dates: dict[str, int] = {}


def active(state, key):
    return any(x.feature == key and x.effective for x in state.features)


def night(s):
    return s.address("night_run", [s.instant // DAY])


def origin(s, cid):
    conv = s.db.scalar(select(Conversation).filter_by(owner_id=s.user.id, scope_id=s.scope, id=cid))
    require(conv, 404, "not_ordinary_chat")
    row = s.find("night_source", cid)
    # A grant belongs to the chat over time. Its historical revision is still
    # an erasure dependency. Eligibility of each source is checked separately.
    live = bool(
        not row or (not row.quarantined and protected_value(s.history, s.db, s.user, row).enabled)
    )
    stamp = s.address("night_source", [conv.id, conv.revision, row.revision if row else 0])
    return conv, row, live, stamp


def eligible_chats(s):
    # Private chats have their own store. Never read those or incognito sessions here.
    allowed = dict.fromkeys(
        s.db.scalars(select(Conversation.id).filter_by(owner_id=s.user.id, scope_id=s.scope)), 0
    )
    rows = list(s.db.scalars(s._rows("night_source")))
    for row in rows:
        if row.quarantined:
            allowed.pop(row.anchor, None)
    for row, raw in s.history.read_many(
        s.db,
        s.user,
        s.scope,
        [row for row in rows if not row.quarantined],
    ):
        if row.anchor in allowed and policy("night_source").parse(raw).enabled:
            allowed[row.anchor] = row.revision
        else:
            allowed.pop(row.anchor, None)
    return allowed


def by_kind(s, kind, days):
    q = s._rows(kind).where(
        Row.quarantined.is_(False),
        Row.created_at > s.instant - days * DAY,
        Row.created_at <= s.instant,
    )
    for row, raw in s.history.read_many(
        s.db, s.user, s.scope, s.db.scalars(q.order_by(Row.created_at.desc(), Row.id))
    ):
        yield row, policy(kind).parse(raw)


def saved_claim(s, item):
    k = next(x.id for x in item.sources if x.kind == "claim")
    c = get_claim(s.db, s.user.id, s.scope, k)
    if (
        c
        and c.status == "active"
        and c.valid_from <= s.instant
        and (c.valid_to is None or s.instant < c.valid_to)
        and material(c) == item.stamp
        and verified(s, c)
    ):
        return c


def pending(s, row, item):
    if item.state != "waiting":
        return
    v = next(r for r in item.sources if r.kind == "version")
    source = s.db.scalar(
        select(SourceVersion).filter_by(id=v.id, owner_id=s.user.id, scope_id=s.scope)
    )
    if (
        not source
        or source.version != v.revision
        or source.trust_class != "user_explicit"
        or source.created_at > s.instant
    ):
        return
    from ada.evidence import content_hash

    if content_hash(source.content) != source.content_hash:
        return
    text = source.content[item.start : item.end]
    from ada.night_evidence import Supported

    fact = (
        Supported(item.predicate, item.value, False)
        if item.value and item.value in text
        else parse_sentence(text)
    )
    if not fact or fact.predicate != item.predicate or blocked(s, fact):
        return
    prior = other_values(s, fact)
    stamp = s.address(
        "memory_idea",
        [row.id, row.revision, source.content_hash, sorted(material(p) for p in prior)],
    )
    return source, Span(item.start, item.end, text, fact), stamp


def overview(s, state, cid=None, result="", only=None):
    out = NightSummary(scope_id=s.scope, result=result, automatic=active(state, "auto_memory"))
    if cid:
        _, _, out.allowed, stamp = origin(s, cid)
        out.stamp = UUID(stamp)
    allowed = eligible_chats(s)
    for row, item in by_kind(s, "memory_idea", 60):
        if row.group_id not in allowed or (only and item.night != only):
            continue
        current = pending(s, row, item)
        if not current:
            continue
        source, span, stamp = current
        out.ideas.append(
            NightItem(
                id=row.id,
                night=item.night,
                date=source.created_at,
                predicate=item.predicate,
                value=span.support.value,
                quote=span.text,
                reason=item.reason,
                stamp=stamp,
            )
        )
    for row, item in by_kind(s, "night_run", 90):
        if item.night not in map(str, out.nights):
            out.nights.append(UUID(item.night))
            out.dates[item.night] = row.created_at
        if not only or only == item.night:
            out.reviewed += item.count + item.suggestions
    selected = only or (str(out.nights[0]) if out.nights else None)
    for row, item in by_kind(s, "night_fact", 90):
        if item.night != selected:
            continue
        c = saved_claim(s, item)
        if c:
            out.saved.append(
                NightItem(
                    id=row.id,
                    night=item.night,
                    date=c.valid_from,
                    predicate=c.predicate,
                    value=c.value,
                    quote=c.quote,
                    reason="automatically saved" if item.automatic else "you accepted",
                    claim=c.id,
                )
            )
        else:
            out.protected += 1
    for row, raw in s.history.read_many(
        s.db,
        s.user,
        s.scope,
        s.db.scalars(s._rows("read_cursor").where(Row.quarantined.is_(False))),
    ):
        if policy("read_cursor").parse(raw).outcome == "held":
            out.quarantined += 1
    return out


@dataclass(frozen=True)
class Batch:
    version: str
    cid: str
    spans: list[Span]
    refs: list[Ref]
    cursor: ReadCursor
    revision: int
    checkpoint: str
    more: bool
    zone: str | None


def read_batch(f, s, cid, source, enrollment):
    old = s.find("read_cursor", source.id)
    if old and old.quarantined:
        return
    prior = s.open(old) if old else ReadCursor()
    if prior.outcome in ("done", "held") or prior.due > s.instant:
        return
    refs = [Ref(kind="version", id=source.id, revision=source.version)]
    event = s.db.get(Event, source.id)
    annotation = s.find("said_by", event.request_id)
    if not annotation or s.find("turn_reading", event.request_id):
        return
    refs.append(Ref.record(annotation))
    zone = f.patterns.selected_zone(s, annotation)
    if f.readings.enabled:
        # Backfill genuinely unread exchanges with the very same reader. A live
        # reading and a night worker cannot both publish this exchange.
        from ada.turn_reading import capture

        try:
            capture(f, s, event.request_id, f.snapshot(s.db, s.user, s.scope))
        except ServiceError as error:
            if error.status >= 500:
                raise
            return
        return Batch(
            source.id,
            cid,
            [],
            refs,
            prior,
            old.revision if old else 0,
            s.address("read_cursor", [source.id, annotation.id, enrollment, night(s)]),
            False,
            zone,
        )
    all_spans = segments(f, s, source, allow_patterns=bool(zone))
    if not all_spans:
        return
    checkpoint = s.address(
        "read_cursor",
        [
            source.id,
            source.content_hash,
            annotation.id,
            enrollment,
            old.revision if old else 0,
            night(s),
        ],
    )
    items = []
    available = [x for x in all_spans if x.start >= prior.offset]
    for x in available[:24]:
        trial = [*items, x]
        if sum(len(m.text.encode()) for m in trial) > min(6000, prior.cap):
            break
        try:
            request(trial, checkpoint).messages(f.settings.prompt_bytes)
        except ServiceError:
            break
        items.append(x)
    if items:
        return Batch(
            source.id,
            cid,
            items,
            refs,
            prior,
            old.revision if old else 0,
            checkpoint,
            len(items) < len(available),
            zone,
        )


def select_batch(f, s):
    if s.db.scalar(
        select(Request.id)
        .filter_by(owner_id=s.user.id)
        .where(or_(Request.status == "running", Request.finished_at > s.instant - QUIET))
        .limit(1)
    ):
        return "quiet", None
    enabled = eligible_chats(s)
    if not enabled:
        return "empty", None
    q = (
        select(SourceVersion, Event.conversation_id)
        .select_from(SourceVersion)
        .join(Event, (Event.id == SourceVersion.id) & (Event.owner_id == s.user.id))
        .join(
            Conversation,
            (Conversation.id == Event.conversation_id)
            & (Conversation.owner_id == s.user.id)
            & (Conversation.scope_id == s.scope),
        )
        .where(
            Event.conversation_id.in_(enabled),
            Event.role == "user",
            SourceVersion.owner_id == s.user.id,
            SourceVersion.scope_id == s.scope,
            SourceVersion.trust_class == "user_explicit",
            SourceVersion.created_at <= s.instant - QUIET,
        )
        .order_by(SourceVersion.created_at, SourceVersion.id)
    )
    # A cursor and its sources can otherwise each decrypt the entire space's
    # link index. Share it only for this locked scan. Preparation and publication
    # each run a fresh scan and revalidate the selected source before writing.
    with s.read_index():
        for source, cid in s.db.execute(q.execution_options(yield_per=64)):
            batch = read_batch(f, s, cid, source, enabled[cid])
            if batch:
                return "ready", batch
    return "empty", None


def save_claim(s, source, span, day, automatic):
    item = span.support
    require(not blocked(s, item), 409, "memory_excluded")
    claim_id = s.address("night_fact", [source, span.start, span.end, item.predicate])
    body = ClaimInput(
        claim_id=claim_id,
        subject="user",
        predicate=item.predicate,
        value=item.value,
        kind="preference"
        if item.predicate
        in {"preference", "likes", "favorite_color", "favorite_food", "preferred_language"}
        else "fact",
        source_version_id=source,
        span_start=span.start,
        span_end=span.end,
    )
    c, new = MemoryService.add_in(
        s.db,
        s.user.id,
        s.scope,
        body,
        cause="automatic" if automatic else "approved",
        actor="automatic" if automatic else "owner",
    )
    require(new, 409, "already_saved")
    s.save(
        "night_fact",
        NightFact(
            night=day,
            stamp=material(c),
            automatic=automatic,
            sources=[
                Ref(kind="claim", id=c.id),
                Ref(kind="version", id=source, revision=s.db.get(SourceVersion, source).version),
            ],
        ),
        anchor=c.id,
    )
    return c


def auto_count(s):
    q = (
        select(func.count())
        .select_from(Row)
        .filter_by(owner_id=s.user.id, kind="night_count")
        .where(Row.created_at >= s.instant - s.instant % DAY)
    )
    return s.db.scalar(q)


def publish(f, s, state, batch, extraction, *, findings=None):
    auto = (
        active(state, "auto_memory")
        and f.settings.conversation_deletion_enabled
        and bool(f.forget.publish)
    )
    total = auto_count(s)
    count = ideas = 0
    day = night(s)
    more = batch.more
    next_start = batch.spans[-1].end
    brake = False
    confirmed = sorted(
        findings if findings is not None else supported(extraction, batch.spans),
        key=lambda x: x.start,
    )
    observed = f.patterns.record(s, batch, confirmed) if batch.zone else False
    for part in confirmed:
        if part.support.predicate in ("aim", "routine"):
            continue
        reason = review_reason(s, part, auto, attributed=findings is not None)
        if reason == "duplicate" or blocked(s, part.support):
            continue
        if reason == "automatic":
            if total >= MAX_AUTO:
                brake = True
                more = True
                next_start = part.start
                break
            c = save_claim(s, batch.version, part, day, True)
            s.save(
                "night_count", DecisionReceipt(binding=s.address("night_count", [c.id]), revision=1)
            )
            total += 1
            count += 1
        else:
            anchor = s.address("memory_idea", [batch.version, part.start, part.end])
            if s.find("memory_idea", anchor):
                continue
            n = s.db.scalar(
                select(func.count())
                .select_from(Row)
                .filter_by(owner_id=s.user.id, kind="memory_idea", revision=1)
                .where(Row.created_at > s.instant - 60 * DAY)
            )
            require(n < MAX_IDEAS, 409, "memory_queue_full")
            s.save(
                "memory_idea",
                NightIdea(
                    night=day,
                    start=part.start,
                    end=part.end,
                    predicate=part.support.predicate,
                    value=part.support.value if part.support.value in part.text else None,
                    reason=reason,
                    sources=batch.refs,
                ),
                group=batch.cid,
                anchor=anchor,
            )
            ideas += 1
    retry = findings is None and not (
        count or ideas or observed or more or batch.cursor.tries or batch.cursor.offset
    )
    cursor = ReadCursor(
        offset=0 if retry else next_start,
        tries=batch.cursor.tries + 1,
        outcome="more" if more else "retry" if retry else "done",
        sources=batch.refs,
        due=s.instant + 20 * 3600000
        if retry
        else s.instant - s.instant % DAY + DAY
        if brake
        else 0,
    )
    s.save("read_cursor", cursor, anchor=batch.version, expected=batch.revision)
    s.save(
        "night_run",
        NightRun(
            night=day,
            count=count,
            suggestions=ideas,
            engine=f.settings.provider,
            checkpoint=batch.checkpoint,
            sources=batch.refs,
        ),
        anchor=batch.checkpoint,
    )
    return "limit" if brake else "reviewed"


class NightWork:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms

    def store(self, db, user, sid):
        return Records(self.f.history, db, user, sid, instant=self.clock())

    def run(self, principal, sid, body=None, *, owner=None, window=None):
        f = self.f
        owner = principal.owner if principal else owner
        with f.locked(principal, sid, owner=owner) as (db, user):
            state = f.require(
                db,
                user,
                sid,
                "night_memory",
                revision=body.expected_revision if body else None,
                background=True,
            )
            s = self.store(db, user, sid)
            if body:
                require(body.epoch == state.epoch)
                old = s.find("memory_receipt", body.operation_id)
                binding = fingerprint(user, sid + "/night", body)
                if old:
                    require(s.open(old).binding == binding)
                    return "reviewed"
            status, batch = select_batch(f, s)
            if not batch:
                return status
            tick = f.idle.clock()
            window = window or Window(
                s.address("idle_run", ["manual", night(s)]), tick, tick + 60000, 100
            )
            unit = Unit(
                "memory", "night_memory", batch.checkpoint, tick, window.end, state.revision
            )
        from ada.turn_reading import Reading, capture

        shared = f.readings.enabled
        lease = f.idle.claim(owner, sid, unit, window)

        def prepare(db, user):
            current = select_batch(f, self.store(db, user, sid))[1]
            require(current == batch, 409, "feature_changed")
            if shared:
                return capture(
                    f, self.store(db, user, sid), db.get(Event, batch.version).request_id, state
                )
            return request(batch.spans, batch.checkpoint)

        def accept(db, user, result):
            def commit(db, user):
                store = self.store(db, user, sid)
                if shared:
                    from ada.reading_effects import apply
                    from ada.records import TurnReading

                    rid = db.get(Event, batch.version).request_id
                    packet = capture(f, store, rid, state)
                    r = db.get(Request, (user.id, rid))
                    store.save(
                        "turn_reading",
                        TurnReading(
                            revision=state.revision,
                            event_at=r.finished_at,
                            sources=[
                                Ref(kind="request", id=rid, revision=r.attempt),
                                Ref.record(store.find("said_by", rid)),
                            ],
                        ),
                        anchor=rid,
                    )
                    apply(f, store, state, rid, packet, result)
                    response = "reviewed"
                else:
                    response = publish(f, store, state, batch, result)
                if body:
                    store.save(
                        "memory_receipt", Reversal(binding=binding), anchor=body.operation_id
                    )
                return response

            return f.idle.finish_in(db, user, lease, commit)

        try:
            return f.generation.run(
                principal,
                sid,
                "night_memory",
                state.revision,
                "night",
                Reading if shared else NightExtraction,
                prepare,
                accept,
                validate=lambda result, captured: (
                    shared
                    or (
                        len({i.key for i in result.facts}) == len(result.facts)
                        and all(i.key in captured.evidence for i in result.facts)
                    )
                ),
                owner=owner,
                background=True,
                automatic=True,
                cancel=lease.cancel,
            )
        except Exception as exc:
            malformed = isinstance(exc, ServiceError) and exc.code == "invalid_feature_output"
            try:
                if malformed and not lease.cancel.is_set():
                    with f.locked(principal, sid, owner=owner) as (db, user):
                        f.require(
                            db, user, sid, "night_memory", revision=state.revision, background=True
                        )
                        f.idle._current(db, user, lease)
                        prepare(db, user)
                        cursor = batch.cursor
                        failed = cursor.failures + 1
                        self.store(db, user, sid).save(
                            "read_cursor",
                            cursor.model_copy(
                                update=dict(
                                    outcome="held" if failed >= 3 else "more",
                                    failures=failed,
                                    cap=max(1024, cursor.cap // 2),
                                    sources=batch.refs,
                                )
                            ),
                            anchor=batch.version,
                            expected=batch.revision,
                        )
            finally:
                try:
                    f.idle.abandon(
                        lease,
                        "cancelled"
                        if lease.cancel.is_set()
                        else "failed"
                        if malformed
                        else "stale",
                    )
                except ServiceError:
                    pass
            raise
        finally:
            f.idle._remove(lease)


def night_review(f, principal, s, state, body):
    require(body.night, 422, "night_required")
    day = str(body.night)
    expires = body.expires if body.token else s.instant + 300000
    require(expires and s.instant < expires <= s.instant + 300000, 409, "review_expired")
    plans = []
    items = []
    for row, item in by_kind(s, "night_fact", 90):
        if item.night != day or (body.target and row.id != str(body.target)):
            continue
        if not item.automatic and not body.target:
            continue
        c = saved_claim(s, item)
        if not c:
            continue
        op = s.address("night_fact", [str(body.operation_id), row.id])
        arg = ForgetAction(
            action="forget",
            epoch=body.epoch,
            expected_revision=body.expected_revision,
            operation_id=op,
        )
        with recovery(s.db):
            review = f.forget.review(s, c.id, arg, principal=principal, preview_expires=expires)
        require(not review.blockers, 409, "review_conflicts")
        plans.append((c.id, arg.model_copy(update={"token": review.token, "expires": expires})))
        items.append((row.id, material(c), str(review.token)))
    require(plans, 409, "no_eligible_additions")
    token = s.address("night_run", [day, items, expires, str(body.operation_id), principal.digest])
    if not body.token:
        out = overview(s, state, only=day)
        out.token = UUID(token)
        out.expires = expires
        out.affected = len(plans)
        out.saved = [v for v in out.saved if str(v.claim) in {k for k, _ in plans}]
        return out
    require(token == str(body.token), 409, "review_changed")
    for k, arg in reversed(plans):
        with recovery(s.db):
            f.forget.review(s, k, arg, principal=principal)
    return None


def verify_suggestion(f, s, state, source, part):
    """Recheck the exact evidence under the owner lock, without asking the model again."""
    event = s.db.get(Event, source.id)
    require(event and event.owner_id == s.user.id)
    reading = f.readings.open(s, event.request_id)
    if reading is not None:
        from ada.turn_reading import capture, locate

        require(reading.state == "complete" and "fact" in reading.kinds)
        packet = capture(f, s, event.request_id, state)
        evidence = packet.evidence
        require(
            "fact" in packet.allowed
            and evidence["current"] == source.content
            and part.support.value == part.text
            and locate(source.content, part.text, evidence["eligible"]) == (part.start, part.end)
        )
        return
    # An earlier reader can extract just the value. Recompute those spans from
    # the source. Whether it was safe to save automatically is not evidence.
    require(
        any(
            x.start == part.start
            and x.end == part.end
            and x.text == part.text
            and x.support.predicate == part.support.predicate
            and x.support.value == part.support.value
            for x in segments(f, s, source)
        )
    )


def decisions(f, s, state, body, principal):
    cid = str(body.conversation_id) if body.conversation_id else None
    binding = fingerprint(s.user, s.scope + "/night", body)
    old = s.find("memory_receipt", body.operation_id)
    if old:
        require(s.open(old).binding == binding)
        return overview(s, state, cid, "saved")
    if body.action in ("allow", "exclude"):
        require(cid, 422, "missing_conversation")
        conv, prior, allowed, stamp = origin(s, cid)
        require(stamp == str(body.stamp) and (not prior or allowed != (body.action == "allow")))
        s.save(
            "night_source",
            NightSource(
                enabled=body.action == "allow",
                sources=[Ref(kind="conversation", id=cid, revision=conv.revision)],
            ),
            anchor=cid,
            expected=prior.revision if prior else 0,
        )
        if allowed:
            f.idle.activity(s.user.id)
    elif body.action == "undo":
        preview = night_review(f, principal, s, state, body)
        if preview:
            return preview
    elif body.action == "retry":
        held = next(
            (
                r
                for r in s.db.scalars(s._rows("read_cursor"))
                if not r.quarantined
                and protected_value(s.history, s.db, s.user, r).outcome == "held"
            ),
            None,
        )
        require(held, 409, "nothing_held")
        cursor = s.open(held)
        s.save(
            "read_cursor",
            cursor.model_copy(update={"failures": 0, "outcome": "more"}),
            anchor=held.anchor,
            expected=held.revision,
        )
    else:
        require(body.target, 422, "missing_idea")
        row = s.by_id(str(body.target))
        require(row.kind == "memory_idea" and row.group_id in eligible_chats(s))
        item = s.open(row)
        data = pending(s, row, item)
        require(data and data[2] == str(body.stamp))
        source, part, _ = data
        if body.action == "accept":
            verify_suggestion(f, s, state, source, part)
            require(review_reason(s, part, False) != "duplicate")
            save_claim(s, source.id, part, item.night, False)
        s.save(
            "memory_idea",
            item.model_copy(
                update={"state": "accepted" if body.action == "accept" else "dismissed"}
            ),
            anchor=row.anchor,
            expected=row.revision,
        )
    s.save("memory_receipt", Reversal(binding=binding), anchor=body.operation_id)
    return overview(s, state, cid, "saved", str(body.night) if body.night else None)


def night_routes(api, f, auth):
    f.nights = NightWork(f)

    def snapshot(principal, sid, cid=None, day=None, result=""):
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "night_memory")
            return overview(
                f.nights.store(db, user, sid),
                state,
                str(cid) if cid else None,
                result,
                str(day) if day else None,
            )

    @api.get("/v1/me/nights", response_model=NightSummary)
    def recent_nights(scope_id: UUID, night: UUID | None = None, principal=auth):
        return snapshot(principal, str(scope_id), day=night)

    @api.get("/v1/scopes/{scope_id}/memory/ideas", response_model=NightSummary)
    def source_ideas(scope_id: UUID, conversation_id: UUID | None = None, principal=auth):
        return snapshot(principal, str(scope_id), conversation_id)

    @api.post("/v1/scopes/{scope_id}/memory/ideas", response_model=NightSummary)
    def decide_memory(scope_id: UUID, body: NightAction, principal=auth):
        sid = str(scope_id)
        if body.action == "run":
            status = f.nights.run(principal, sid, body)
            return snapshot(principal, sid, result=status)
        undo = body.action == "undo"
        if undo:
            require(f.forget.publish, 503, "ledger_unavailable")
        with f.forget.publish if undo else nullcontext():
            with f.locked(principal, sid) as (db, user):
                state = f.require(db, user, sid, "night_memory", revision=body.expected_revision)
                require(state.epoch == body.epoch)
                result = decisions(f, f.nights.store(db, user, sid), state, body, principal)
            if undo and body.token:
                f.forget.write_floor()
            return result
