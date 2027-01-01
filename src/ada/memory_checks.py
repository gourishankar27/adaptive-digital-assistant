"""Bounded deterministic repair scans. A finding is never evidence."""

import re
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import or_, select, tuple_

from ada.features import FeatureWrite, fingerprint, require
from ada.forget import ForgetAction, MemoryImpact, label, material
from ada.history_models import HistoryRecord as Row
from ada.memory_visibility import recovery, visible
from ada.models import Claim, ClaimSearch, SourceVersion
from ada.records import CheckCursor, DailyRepair, MemoryCheck, Records, Ref, Reversal, policy
from ada.retrieval import _valid_evidence
from ada.search import normalize

BATCH = 100
MAX_FINDINGS = 500
SINGLE = {
    "name",
    "full name",
    "birthday",
    "birth date",
    "current employer",
    "home city",
    "current city",
    "preferred language",
    "timezone",
    "time zone",
}
TEXT = {
    "conflict": "Two current values may conflict",
    "identity": "This name has an unlinked and a linked identity",
    "duplicate": "Possible duplicate with separate evidence",
    "fragment": "This looks incomplete",
    "elapsed": "Plan date has passed",
    "invalid_date": "Calendar date does not exist",
    "broken": "Source or search link needs review",
    "assistant": "This may repeat an assistant response",
}


class CheckFact(BaseModel):
    id: UUID
    detail: str
    quote: str
    date: int
    can_hide: bool


class Finding(BaseModel):
    id: UUID
    code: str
    title: str
    facts: list[CheckFact]


class RepairList(BaseModel):
    scope_id: UUID
    checked: int
    total: int
    offset: int
    cursor: UUID | None = None
    items: list[Finding]
    impact: MemoryImpact | None = None


class RepairAction(FeatureWrite):
    action: Literal["scan", "hide", "dismiss"]
    cursor: UUID | None = None
    finding: UUID | None = None
    target: UUID | None = None
    token: UUID | None = None
    expires: int | None = None


def problem(predicate, value, now):
    norm = normalize(value)
    if norm in (
        "",
        "unknown",
        "n a",
        "tbd",
        "undefined",
        "i am",
        "my",
        "the",
        "it is",
        "i prefer",
    ) or value.rstrip().endswith(("…", "...")):
        return "fragment"
    if norm.startswith(
        (
            "as an ai language model",
            "i m an ai assistant",
            "i am an ai assistant",
            "as your assistant i",
        )
    ):
        return "assistant"
    for text in re.findall(r"(?<!\d)\d{4}-\d\d-\d\d(?!\d)", value):
        try:
            day = date.fromisoformat(text)
        except ValueError:
            return "invalid_date"
        if (
            "plan" in normalize(predicate).split()
            and not any(x in norm for x in ("annual", "every year", "recurring", "yearly"))
            and day < datetime.fromtimestamp(now / 1000, UTC).date()
        ):
            return "elapsed"
    return None


def inspect_pair(left, right):
    a, b = left[0], right[0]
    if a.id == b.id or (normalize(a.subject), normalize(a.predicate)) != (
        normalize(b.subject),
        normalize(b.predicate),
    ):
        return
    if a.subject_entity_id != b.subject_entity_id:
        if not a.subject_entity_id or not b.subject_entity_id:
            return "identity"
        return
    if (
        a.value == b.value
        and a.kind == b.kind
        and (a.valid_from, a.valid_to) == (b.valid_from, b.valid_to)
    ):
        return "duplicate"
    if (
        normalize(a.predicate) in SINGLE
        and a.value.strip().casefold() != b.value.strip().casefold()
    ):
        return "conflict"


def query(s):
    return (
        select(Claim, SourceVersion, ClaimSearch)
        .select_from(Claim)
        .outerjoin(
            SourceVersion,
            (Claim.source_version_id == SourceVersion.id)
            & (SourceVersion.owner_id == s.user.id)
            & (SourceVersion.scope_id == s.scope)
            & visible(SourceVersion.owner_id, SourceVersion.id, "memory_source"),
        )
        .outerjoin(
            ClaimSearch,
            (Claim.id == ClaimSearch.claim_id)
            & (ClaimSearch.owner_id == s.user.id)
            & (ClaimSearch.scope_id == s.scope),
        )
        .where(
            Claim.owner_id == s.user.id,
            Claim.scope_id == s.scope,
            Claim.status == "active",
            Claim.valid_from <= s.instant,
            or_(Claim.valid_to.is_(None), Claim.valid_to > s.instant),
        )
    )


def valid(s, x):
    return bool(
        x[1]
        and x[2]
        and x[1].trust_class == "user_explicit"
        and x[1].created_at <= s.instant
        and _valid_evidence(*x, db=s.db)
    )


def code_for(s, rows):
    if len(rows) == 1:
        r = rows[0]
        return problem(r[0].predicate, r[0].value, s.instant) if valid(s, r) else "broken"
    if len(rows) == 2 and all(valid(s, r) for r in rows):
        return inspect_pair(*rows)


def signature(s, code, rows):
    return s.address(
        "memory_check",
        [
            1,
            code,
            sorted(
                (material(c), v.version if v else 0, v.content_hash if v else "")
                for c, v, _ in rows
            ),
        ],
    )


def save(s, code, rows):
    if not code:
        return None
    key = signature(s, code, rows)
    old = s.find("memory_check", key)
    if old:
        if old.quarantined or s.open(old).dismissed:
            return None
        return old
    # Only the initial revision is unresolved. The sole transition is dismissal.
    # Other spaces consume capacity by opaque metadata alone.
    from sqlalchemy import func

    q = (
        select(func.count())
        .select_from(Row)
        .filter_by(owner_id=s.user.id, kind="memory_check", revision=1)
    )
    if s.db.scalar(q) >= MAX_FINDINGS:
        elsewhere = s.db.scalar(q.where(Row.scope_id != s.scope))
        require(elsewhere + sum(1 for _ in entries(s)) < MAX_FINDINGS, 409, "repair_capacity")
    return s.save(
        "memory_check",
        MemoryCheck(
            code=code, signature=key, sources=[Ref(kind="claim", id=x[0].id) for x in rows]
        ),
        anchor=key,
    )


def cursor(s, state):
    row = s.find("check_cursor", s.scope)
    item = s.open(row) if row else None
    if item and item.scanner == 1 and item.grant == state.revision:
        ticket = s.address("check_cursor", [row.id, row.revision]) if item.after else None
        return row, item, ticket
    return row, None, None


def day_key(s):
    # Server UTC imposes a stable daily ceiling even when the owner travels.
    return s.address("daily_repair", [s.instant // 86400000])


def scan(s, state, ticket):
    row, old, current = cursor(s, state)
    require(ticket == current, 409, "scan_changed")
    prior = old if current else None
    cutoff = prior.cutoff if prior else s.instant
    q = query(s).where(Claim.id > (prior.after if prior else ""), Claim.created_at <= cutoff)
    rows = s.db.execute(q.order_by(Claim.id).limit(BATCH + 1)).all()
    part = rows[:BATCH]
    scanned = [x[0].id for x in part if x[2]]
    groups = defaultdict(list)
    if scanned:
        # Semi-join the small page. Expanding 100 composite keys can trigger
        # costly expression compilation under PostgreSQL's generic planner.
        keys = (
            select(ClaimSearch.subject_key, ClaimSearch.predicate_key)
            .where(
                ClaimSearch.owner_id == s.user.id,
                ClaimSearch.scope_id == s.scope,
                ClaimSearch.claim_id.in_(scanned),
            )
            .correlate(None)
        )
        related = query(s).where(
            Claim.created_at <= cutoff,
            tuple_(ClaimSearch.subject_key, ClaimSearch.predicate_key).in_(keys),
        )
        for r in s.db.execute(related.order_by(Claim.id).limit(4 * BATCH)):
            if valid(s, r):
                groups[r[2].subject_key, r[2].predicate_key].append(r)
    today = s.db.scalar(
        select(Row.id)
        .filter_by(owner_id=s.user.id, kind="daily_repair")
        .where(Row.created_at >= s.instant - s.instant % 86400000)
        .limit(1)
    )
    for r in part:
        found = save(s, code_for(s, [r]), [r])
        if valid(s, r):
            for other in groups[r[2].subject_key, r[2].predicate_key]:
                code = inspect_pair(r, other)
                if code:
                    found = save(s, code, [r, other]) or found
                    break
        if found and not today:
            today = s.save(
                "daily_repair",
                DailyRepair(digest=s.address("daily_repair", [found.id])),
                anchor=day_key(s),
            )
    s.save(
        "check_cursor",
        CheckCursor(
            cutoff=cutoff,
            checked=(prior.checked if prior else 0) + len(part),
            after=part[-1][0].id if len(rows) > BATCH else "",
            grant=state.revision,
        ),
        anchor=s.scope,
        expected=row.revision if row else 0,
    )
    return len(part)


def resolve(s, item, rows):
    subset = [rows.get(ref.id) for ref in item.sources]
    if (
        not subset
        or not all(subset)
        or code_for(s, subset) != item.code
        or signature(s, item.code, subset) != item.signature
    ):
        return []
    return subset


def entries(s):
    q = s._rows("memory_check").where(Row.quarantined.is_(False)).order_by(Row.created_at, Row.id)
    pending = []
    for row, raw in s.history.read_many(s.db, s.user, s.scope, s.db.scalars(q)):
        item = policy("memory_check").parse(raw)
        if not item.dismissed:
            pending.append((row, item))
    for n in range(0, len(pending), BATCH):
        group = pending[n : n + BATCH]
        ids = {ref.id for _, v in group for ref in v.sources}
        data = {x[0].id: x for x in s.db.execute(query(s).where(Claim.id.in_(ids)))}
        for row, item in group:
            if current := resolve(s, item, data):
                yield row, item, current


def board(s, state, offset=0, impact=None):
    _, prior, ticket = cursor(s, state)
    items = []
    count = 0
    for row, item, current in entries(s):
        if offset <= count < offset + 25:
            facts = []
            for c, v, _ in current:
                ok = item.code != "broken"
                facts.append(
                    CheckFact(
                        id=c.id,
                        detail=label(c) if ok else "Source unavailable",
                        quote=c.quote if ok else "",
                        date=c.valid_from,
                        can_hide=ok
                        and item.code != "identity"
                        and sum(r[0].source_version_id == c.source_version_id for r in current)
                        == 1,
                    )
                )
            items.append(Finding(id=row.id, title=TEXT[item.code], code=item.code, facts=facts))
        count += 1
    return RepairList(
        scope_id=s.scope,
        checked=prior.checked if prior else 0,
        cursor=ticket,
        offset=offset,
        total=count,
        items=items,
        impact=impact,
    )


def moves(b):
    from ada.moves import Target

    if "memory_checks" not in b.enabled:
        return
    s = b.store
    row = s.find("daily_repair", day_key(s))
    if not row:
        return
    pick = s.open(row)
    for r, item, _ in entries(s):
        if s.address("daily_repair", [r.id]) == pick.digest:
            yield Target(
                "repair",
                r.id,
                r.revision,
                TEXT[item.code],
                suggestion=True,
                parent=Ref.record(r),
                group="today",
            )
            return


def apply(s, state, body, principal, f):
    binding = fingerprint(s.user, s.scope + "/checks", body)
    receipt = s.find("memory_receipt", body.operation_id)
    if receipt:
        require(s.open(receipt).binding == binding)
        return board(
            s, state, impact=MemoryImpact(state="hidden") if body.action == "hide" else None
        )
    impact = None
    if body.action == "scan":
        scan(s, state, str(body.cursor) if body.cursor else None)
    else:
        require(body.finding, 422, "missing_finding")
        row = s.by_id(str(body.finding))
        require(row.kind == "memory_check" and not row.quarantined)
        item = s.open(row)
        rows = {
            x[0].id: x
            for x in s.db.execute(query(s).where(Claim.id.in_([r.id for r in item.sources])))
        }
        current = resolve(s, item, rows)
        require(current and not item.dismissed, 409, "finding_changed")
        if body.action == "dismiss":
            s.save(
                "memory_check",
                item.model_copy(update={"dismissed": True}),
                anchor=row.anchor,
                expected=row.revision,
            )
        else:
            key = str(body.target)
            require(
                key in rows
                and item.code not in ("identity", "broken")
                and len({r[0].source_version_id for r in current}) == len(current),
                409,
                "repair_unavailable",
            )
            args = ForgetAction(
                **body.model_dump(exclude={"action", "cursor", "finding", "target"}),
                action="forget",
            )
            with recovery(s.db):
                impact = f.forget.review(
                    s,
                    key,
                    args,
                    principal=principal,
                    origin_change="check" + row.id,
                    reviewed_peers=[material(r[0]) for r in current if r[0].id != key],
                )
                if body.token:
                    f.changes.claim(
                        s.db, rows[key][0], "repaired", reverses=s.find("memory_hidden", key).id
                    )
            if not body.token:
                return board(s, state, impact=impact)
    s.save("memory_receipt", Reversal(binding=binding), anchor=body.operation_id)
    return board(s, state, impact=impact)


def check_routes(api, f, auth):
    f.move_sources["repair"] = moves

    @api.get("/v1/scopes/{scope_id}/memory/checks", response_model=RepairList)
    def read_checks(scope_id: UUID, offset: int = Query(0, ge=0), principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "memory_checks")
            return board(Records(f.history, db, user, sid), state, offset)

    @api.post("/v1/scopes/{scope_id}/memory/checks", response_model=RepairList)
    def review_checks(scope_id: UUID, body: RepairAction, principal=auth):
        from contextlib import nullcontext

        sid = str(scope_id)
        if body.action == "hide":
            require(f.forget.publish, 503, "ledger_unavailable")
        with f.forget.publish if body.action == "hide" else nullcontext():
            with f.locked(principal, sid) as (db, user):
                state = f.require(db, user, sid, "memory_checks", revision=body.expected_revision)
                require(body.epoch == state.epoch)
                result = apply(Records(f.history, db, user, sid), state, body, principal, f)
            if body.action == "hide" and body.token:
                f.forget.write_floor()
            return result
