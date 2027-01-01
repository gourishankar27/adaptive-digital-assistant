"""Dated support, explicit confirmations and attributed citations without inferred probabilities."""

import re
from uuid import UUID

from pydantic import BaseModel

from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.forget import material
from ada.models import Claim, Conversation, Request, RetrievalTrace
from ada.records import DAY, MemoryNote, Records, Ref, Reversal
from ada.retrieval import (
    DocumentChunk,
    _base_query,
    _document_base_query,
    _valid_document,
    _valid_evidence,
    response_citations,
    response_document_citations,
)


def lifetime(predicate, kind):
    key = re.sub(r"[^a-z0-9]+", " ", predicate.lower()).strip()
    if key in {
        "name",
        "full name",
        "date of birth",
        "birthday",
        "birth date",
        "birthplace",
        "pronouns",
    }:
        return None
    words = set(key.split())
    if words & {"plan", "plans", "today", "temporary", "mood", "feeling", "feelings", "tomorrow"}:
        return 14
    if words & {
        "project",
        "projects",
        "work",
        "workplace",
        "job",
        "city",
        "location",
        "place",
        "employer",
        "address",
    }:
        return 90
    if kind == "preference" or words & {
        "prefer",
        "preferred",
        "preference",
        "favorite",
        "favourite",
    }:
        return 365
    return 180


def age_label(predicate, kind, elapsed, confirmed=False):
    days = lifetime(predicate, kind)
    if days and elapsed >= days * DAY:
        return "may be outdated"
    return "confirmed" if confirmed else "said"


class SourceAge(BaseModel):
    id: UUID
    scope_id: UUID
    label: str
    effective: int
    recorded: int
    confirmed: int | None = None
    quote: str
    citation: str = ""
    historical: bool = False
    stamp: UUID | None = None
    can_confirm: bool = False


class Attribution(BaseModel):
    request_id: UUID
    conversation_id: UUID
    items: list[SourceAge]


class StillTrue(FeatureWrite):
    stamp: UUID


def detail(s, k, *, citation=None, at=None):
    historical = at is not None
    cutoff = at if historical else s.instant
    require(0 <= cutoff <= s.instant, 404, "source_unavailable")
    query = _base_query(s.user.id, s.scope, cutoff)
    row = s.db.execute(query.where(Claim.id == k)).first()
    require(row and _valid_evidence(*row, db=s.db), 404, "source_unavailable")
    c, v, _ = row
    require(
        v.created_at <= s.instant and (historical or c.status == "active"),
        404,
        "source_unavailable",
    )
    if citation:
        e = citation["evidence"]
        require(
            citation["scope_id"] == s.scope
            and v.id == e["source_version_id"]
            and v.content_hash == e["content_hash"]
            and e["quote"] == c.quote
            and e["span_start"] == c.span_start
            and e["span_end"] == c.span_end,
            404,
            "source_unavailable",
        )
    conflict = query.where(
        Claim.id != k,
        Claim.subject_entity_id == c.subject_entity_id,
        Claim.predicate == c.predicate,
        Claim.value != c.value,
    )
    if not c.subject_entity_id:
        conflict = conflict.where(Claim.subject == c.subject)
    disputed = bool(citation and citation.get("conflict"))
    for other in s.db.execute(conflict.limit(21)):
        if other[1].created_at <= s.instant and _valid_evidence(*other, db=s.db):
            disputed = True
            break
    stamp = material(c)
    confirmed = None
    prior = None if historical else s.find("memory_note", k)
    if prior:
        note = s.open(prior)
        if note.stamp == stamp and note.confirmed <= cutoff:
            confirmed = note.confirmed
    state = (
        "disputed"
        if disputed
        else age_label(
            c.predicate, c.kind, cutoff - (confirmed or c.valid_from), confirmed is not None
        )
    )
    return SourceAge(
        id=c.id,
        scope_id=s.scope,
        label=state,
        effective=c.valid_from,
        recorded=v.created_at,
        confirmed=confirmed,
        quote=c.quote,
        citation=citation["label"] if citation else "",
        historical=historical,
        stamp=s.address("memory_note", [stamp, state, prior.revision if prior else 0])
        if not historical
        else None,
        can_confirm=not historical and not disputed,
    )


def guidance(f, db, user, sid, selected):
    from ada.feature_generation import ContextLine

    s = Records(f.history, db, user, sid)
    for item in selected[:12]:
        try:
            data = detail(s, item["claim_id"], citation=item)
        except ServiceError:
            continue
        if data.label not in ("may be outdated", "disputed"):
            continue
        yield ContextLine(
            "grounding",
            f"{data.citation} {data.label}. Qualify the answer and ask before assuming it still applies.",
            "age/" + str(data.stamp),
        )


def still_valid(f, db, user, conv, request, advice, state):
    if not any(x.feature == "sureness" and x.effective for x in state.features):
        return False
    trace = db.get(RetrievalTrace, (user.id, request.id))
    if not trace or trace.scope_id != conv.scope_id:
        return False
    live = {(x.source, x.value) for x in guidance(f, db, user, conv.scope_id, trace.selected)}
    return all((r["source"], r["value"]) in live for r in advice)


def explain(s, cid, rid):
    request = s.db.get(Request, (s.user.id, rid))
    trace = s.db.get(RetrievalTrace, (s.user.id, rid))
    conv = s.db.get(Conversation, cid)
    require(
        conv
        and conv.owner_id == s.user.id
        and conv.scope_id == s.scope
        and request
        and request.conversation_id == cid
        and request.status == "completed"
        and trace
        and trace.scope_id == s.scope
        and not trace.plan.get("no_derivation"),
        404,
        "answer_unavailable",
    )
    items = []
    at = trace.plan.get("as_of") if trace.plan.get("time_mode") == "as_of" else None
    for item in response_citations(request.response, trace)[0]:
        try:
            items.append(detail(s, item["claim_id"], citation=item, at=at))
        except ServiceError:
            continue
    for item in response_document_citations(request.response, trace)[0]:
        found = s.db.execute(
            _document_base_query(s.user.id, s.scope, s.instant).where(
                DocumentChunk.id == item["chunk_id"]
            )
        ).first()
        if (
            found
            and item.get("scope_id") == s.scope
            and found[1].id == item["source_version_id"]
            and found[0].quote == item["evidence"]["quote"]
            and _valid_document(*found)
        ):
            items.append(
                SourceAge(
                    id=found[0].id,
                    scope_id=s.scope,
                    label="imported document",
                    citation=item["label"],
                    effective=found[2].available_from,
                    recorded=found[1].created_at,
                    quote=found[0].quote,
                    historical=at is not None,
                )
            )
    return Attribution(request_id=rid, conversation_id=cid, items=items)


def sureness_routes(api, f, auth):
    @api.get("/v1/requests/{request_id}/sureness", response_model=Attribution)
    def attribution(request_id: UUID, scope_id: UUID, conversation_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, "sureness")
            return explain(Records(f.history, db, user, sid), str(conversation_id), str(request_id))

    @api.get("/v1/scopes/{scope_id}/memory/{identity}/sureness", response_model=SourceAge)
    def supporting(scope_id: UUID, identity: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, "sureness")
            return detail(Records(f.history, db, user, sid), str(identity))

    @api.post("/v1/scopes/{scope_id}/memory/{identity}/confirm-current", response_model=SourceAge)
    def confirm(scope_id: UUID, identity: UUID, body: StillTrue, principal=auth):
        sid, k = str(scope_id), str(identity)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "sureness", revision=body.expected_revision)
            require(body.epoch == state.epoch)
            s = Records(f.history, db, user, sid)
            current = detail(s, k)
            binding = fingerprint(user, sid + "/still/" + k, body)
            done = s.find("memory_receipt", body.operation_id)
            if done:
                require(s.open(done).binding == binding)
                return current
            require(current.can_confirm and current.stamp == body.stamp)
            old = s.find("memory_note", k)
            s.save(
                "memory_note",
                MemoryNote(
                    stamp=material(db.get(Claim, k)),
                    confirmed=s.instant,
                    sources=[Ref(kind="claim", id=k)],
                ),
                anchor=k,
                expected=old.revision if old else 0,
            )
            s.save("memory_receipt", Reversal(binding=binding), anchor=body.operation_id)
            return detail(s, k)
