"""Optional, manually directed recall. A model mention cannot increase a fact's standing."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select

from ada.errors import ServiceError
from ada.feature_generation import ContextLine
from ada.features import FeatureWrite, fingerprint, require
from ada.forget import material
from ada.history_models import HistoryRecord as Row
from ada.ideas import words
from ada.models import Claim, Request, RetrievalTrace, User
from ada.records import DAY, RecallRule, RecallUse, Records, Ref, Reversal
from ada.retrieval import _base_query, _valid_evidence, response_citations
from ada.said_by import typed_turn
from ada.sureness import SourceAge, detail


class RuleCommand(FeatureWrite):
    action: Literal["pin", "unpin", "sleep", "wake"]
    stamp: UUID


class RecallDetail(BaseModel):
    id: UUID
    scope_id: UUID
    pinned: bool
    sleeping: bool
    count: int
    size: int
    stamp: UUID
    uses: int
    can_pin: bool


class Connection(BaseModel):
    fact: SourceAge | None = None


def exploratory(text):
    return bool(
        8 < len(text) <= 600
        and re.search(
            r"\b(?:brainstorm|explore|imagine|possibilities|inspiration|new angles|creative ways)\b",
            text,
            re.I,
        )
        and not re.search(
            r"[?？؟\n]|\d{4}|\b(?:exact|quote|when|where|who|which|remember|as of|yesterday|last week|deadline|urgent|sensitive)\b",
            text,
            re.I,
        )
    )


def reference(text, value):
    if (
        len(text) > 800
        or len(value) < 3
        or re.search(
            r"[?？؟\n]|\b(?:not|don.t|never|might|perhaps|if|used to|wish|want|said|imagine|test|quiz|example|pretend|joke|no longer|instead|stop|dislike|hate)\b",
            text,
            re.I,
        )
    ):
        return False
    return bool(
        re.fullmatch(
            r"\s*(?:i (?:prefer|use|like|work at|live in|study|am)|my [\w -]{1,40} is) "
            + re.escape(value.strip())
            + r"[.!]?\s*",
            text,
            re.I,
        )
    )


def enabled(state, key):
    return any(v.feature == key and v.effective for v in state.features)


def preference(s, c):
    row = s.find("recall_rule", c.id)
    if row:
        value = s.open(row)
        if value.stamp == material(c):
            return row, value.action, value.event_at
    return row, None, None


def uses(s, k):
    rows = s.db.scalars(
        s._rows("recall_use")
        .where(
            Row.group_id == k,
            Row.created_at > s.instant - 180 * DAY,
            Row.created_at <= s.instant,
            Row.quarantined.is_(False),
        )
        .order_by(Row.created_at.desc())
        .limit(100)
    )
    count = last = 0
    for row in rows:
        try:
            s.open(row)
        except ServiceError:
            continue
        count += 1
        last = max(last, row.created_at)
    return count, last


def sleeping(s, c):
    _, action, at = preference(s, c)
    return action == "sleep" and uses(s, c.id)[1] <= at


def line(c):
    return f"{c.subject} · {c.predicate} · {c.value}"


def pins(s):
    q = s._rows("recall_rule").where(Row.quarantined.is_(False))
    pinned = {}
    for c, source, proj in s.db.execute(
        _base_query(s.user.id, s.scope, s.instant).where(
            Claim.id.in_(q.with_only_columns(Row.anchor)), Claim.status == "active"
        )
    ):
        if source.created_at > s.instant or not _valid_evidence(c, source, proj, db=s.db):
            continue
        row, action, _ = preference(s, c)
        if action == "pin":
            pinned[c.id] = (row.revision, line(c))
    return pinned


def pin_note(f, db, user, sid, selected):
    s = Records(f.history, db, user, sid)
    active = pins(s)
    keep = [
        (x["label"], x["claim_id"], active[x["claim_id"]][0])
        for x in selected
        if x["claim_id"] in active
        and not x.get("conflict")
        and detail(s, x["claim_id"], citation=x).label in ("said", "confirmed")
    ]
    if keep:
        value = "Owner pins among the current evidence: " + ", ".join(x[0] for x in keep)
        if len(value.encode()) <= 400:
            yield ContextLine("grounding", value, "pins/" + s.address("recall_rule", keep))


def current_pins(f, db, user, conv, request, pairs, state):
    trace = db.get(RetrievalTrace, (user.id, request.id))
    if not trace or trace.scope_id != conv.scope_id or not enabled(state, "recall"):
        return False
    now = {
        (line.source, line.value) for line in pin_note(f, db, user, conv.scope_id, trace.selected)
    }
    return all((p["source"], p["value"]) in now for p in pairs)


def view(s, state, k):
    source = detail(s, k)
    c = s.db.get(Claim, k)
    current = pins(s)
    count = len(current)
    size = sum(len(value.encode()) for _, value in current.values())
    row, action, at = preference(s, c)
    hits, last = uses(s, k) if enabled(state, "recall_sleep") else (0, 0)
    stamp = s.address(
        "recall_rule",
        [str(source.stamp), row.revision if row else 0, last, sorted(current.items())],
    )
    return RecallDetail(
        id=k,
        scope_id=s.scope,
        stamp=stamp,
        pinned=k in current,
        count=count,
        size=size,
        uses=hits,
        sleeping=enabled(state, "recall_sleep") and action == "sleep" and last <= at,
        can_pin=source.label in ("said", "confirmed"),
    )


def update(s, state, k, body):
    binding = fingerprint(s.user, s.scope + "/recall/" + k, body)
    data = view(s, state, k)
    old = s.find("memory_receipt", body.operation_id)
    if old:
        require(s.open(old).binding == binding)
        return data
    require(str(data.stamp) == str(body.stamp))
    c = s.db.get(Claim, k)
    row = s.find("recall_rule", k)
    if body.action == "pin":
        require(not data.pinned and not data.sleeping and data.can_pin)
        require(data.size + len(line(c).encode()) <= 400 and data.count < 12, 409, "pin_limit")
    elif body.action == "unpin":
        require(data.pinned)
    else:
        require(
            enabled(state, "recall_sleep")
            and not data.pinned
            and (body.action == "wake") == data.sleeping
        )
    s.save(
        "recall_rule",
        RecallRule(
            sources=[Ref(kind="claim", id=k)],
            stamp=material(c),
            action=body.action,
            event_at=s.instant,
        ),
        anchor=k,
        expected=row.revision if row else 0,
    )
    s.save("memory_receipt", Reversal(binding=binding), anchor=body.operation_id)
    return view(s, state, k)


def recognize(f, s, request):
    trace = s.db.get(RetrievalTrace, (s.user.id, request.id))
    if (
        not trace
        or not trace.plan.get("enabled")
        or trace.scope_id != s.scope
        or trace.plan.get("no_derivation")
        or trace.plan["time_mode"] != "current"
        or not typed_turn(f, s.db, s.user, request)
    ):
        return
    text = request.messages[-1]["content"]
    cited = {x["claim_id"] for x in response_citations(request.response, trace)[0]}
    for item in trace.selected:
        k = item["claim_id"]
        if item["conflict"] or not reference(text, item["value"]):
            continue
        try:
            detail(s, k, citation=item)
        except ServiceError:
            continue
        s.save(
            "recall_use",
            RecallUse(
                route="citation" if k in cited else "direct",
                sources=[
                    Ref(kind="claim", id=k),
                    Ref(kind="request", id=request.id, revision=request.attempt),
                ],
            ),
            group=k,
            anchor=s.address("recall_use", [k, request.id]),
        )


def ordering(f, db, conv, text):
    if not exploratory(text):
        return None
    user = db.get(User, conv.owner_id)
    try:
        state = f.require(db, user, conv.scope_id, "recall")
    except ServiceError:
        return None

    def order(baseline, rows):
        # Only owner-directed choices. No learned score or expansion of the eligible set.
        try:
            s = Records(f.history, db, user, conv.scope_id)
            modifiers = {}
            for k in baseline:
                c, v, p = rows[k]
                if v.created_at > s.instant or not _valid_evidence(c, v, p, db=db):
                    continue
                _, pref, _ = preference(s, c)
                if pref == "pin" and detail(s, k).label in ("said", "confirmed"):
                    modifiers[k] = -1
                elif pref == "sleep" and enabled(state, "recall_sleep") and sleeping(s, c):
                    modifiers[k] = 1
            return sorted(baseline, key=lambda key: modifiers.get(key, 0))
        except ServiceError:
            return baseline

    return order


def connection(f, s, request, operation, state):
    guard = f.initiative
    if not guard._eligible(s.db, s.user, request, s.scope, s.instant):
        return Connection()
    text = request.messages[-1]["content"]
    if not exploratory(text) or not typed_turn(f, s.db, s.user, request):
        return Connection()
    trace = s.db.get(RetrievalTrace, (s.user.id, request.id))
    cited = {x["claim_id"] for x in response_citations(request.response, trace)[0]}
    candidates = (
        _base_query(s.user.id, s.scope, s.instant)
        .where(Claim.status == "active")
        .order_by(Claim.valid_from.desc(), Claim.id)
        .limit(80)
    )
    best = None
    for c, v, p in s.db.execute(candidates):
        if c.id in cited or v.created_at > s.instant or not _valid_evidence(c, v, p, db=s.db):
            continue
        related = words(line(c)) & words(text)
        if (
            not related
            or not words(c.value) - words(text + " " + request.response)
            or (enabled(state, "recall_sleep") and sleeping(s, c))
        ):
            continue
        evidence = detail(s, c.id)
        if evidence.label not in ("confirmed", "said") or len(evidence.quote) > 250:
            continue
        if not best or len(related) > best[0]:
            best = (len(related), c.id, evidence)
    if best:
        _, k, age = best
        token = guard.reserve(
            s.db,
            s.user,
            request,
            s.scope,
            "association",
            k,
            operation,
            related=[Ref(kind="claim", id=k)],
        )
        if token and guard.authorize(
            s.db, s.user, request, s.scope, "association", token, operation
        ):
            return Connection(fact=age)
    return Connection()


def recall_routes(api, f, auth):
    @api.get("/v1/scopes/{scope_id}/memory/{identity}/recall", response_model=RecallDetail)
    def recall_detail(scope_id: UUID, identity: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "recall")
            return view(Records(f.history, db, user, sid), state, str(identity))

    @api.post("/v1/scopes/{scope_id}/memory/{identity}/recall", response_model=RecallDetail)
    def recall_update(scope_id: UUID, identity: UUID, body: RuleCommand, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "recall", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            return update(Records(f.history, db, user, sid), state, str(identity), body)

    @api.post("/v1/scopes/{scope_id}/recall/{request_id}/connection", response_model=Connection)
    def related(scope_id: UUID, request_id: UUID, body: FeatureWrite, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "recall_link", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            r = db.get(Request, (user.id, str(request_id)))
            require(
                r
                and db.scalar(
                    select(RetrievalTrace.request_id).filter_by(
                        owner_id=user.id, request_id=r.id, scope_id=sid
                    )
                ),
                404,
                "request_unavailable",
            )
            return connection(
                f, Records(f.history, db, user, sid), r, str(body.operation_id), state
            )
