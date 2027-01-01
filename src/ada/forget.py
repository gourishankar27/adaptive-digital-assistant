"""Explicit, reversible hiding and dependency-reviewed permanent memory removal."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import delete, func, select

from ada.chat_models import ChatRemoval
from ada.chat_removal import apply, digest, inspect_selection, refs
from ada.embedding_models import EmbeddingEntry
from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryRecord as Row
from ada.memory_visibility import address, recovery
from ada.models import (
    Claim,
    ClaimSearch,
    Event,
    Request,
    RetrievalTrace,
    SourceVersion,
    new_id,
    now_ms,
)
from ada.proposal_models import ClaimSupport, MemoryProposal
from ada.records import DAY, Exclusion, MemoryHold, Records, dependent_rows, protected_value
from ada.search import index_claim, normalize


class ForgetAction(FeatureWrite):
    action: Literal["forget", "restore", "erase", "release"]
    token: UUID | None = None
    expires: int | None = None


class ForgottenRow(BaseModel):
    id: UUID
    label: str
    until: int
    expired: bool


class RelearningBlock(BaseModel):
    id: UUID
    created: int


class ForgottenList(BaseModel):
    scope_id: UUID
    revision: int
    epoch: int
    items: list[ForgottenRow]
    blocks: list[RelearningBlock]


class MemoryImpact(BaseModel):
    state: str
    token: UUID | None = None
    expires: int | None = None
    label: str = ""
    related: int = 0
    blockers: list[str] = []
    affected: list[str] = []
    counts: dict[str, int] = {}


def dependency_stamp(db, user, store, rows):
    # History entries describe this operation and cannot add new dependencies to erase.
    notes = {r.id for r in rows if r.kind == "memory_change"}
    return digest(
        sorted(
            (r.id, r.revision)
            for r in rows
            if r.id not in notes
            and (r.kind != "record_link" or protected_value(store, db, user, r).child not in notes)
        )
    )


def get_claim(db, owner, sid, k):
    return db.scalar(select(Claim).filter_by(owner_id=owner, scope_id=sid, id=k))


def material(item):
    return digest(
        [
            item.id,
            item.scope_id,
            item.status,
            item.valid_from,
            item.valid_to,
            item.superseded_by,
            item.write_hash,
            item.source_version_id,
            item.evidence_hash,
            item.subject_entity_id,
        ]
    )


def label(item):
    return f"{item.subject} · {item.predicate} · {item.value}"


def exclusions(s, item):
    """Remember only addresses and revision metadata. Original chats remain separately owned."""
    owner, sid, db = s.user.id, s.scope, s.db
    versions = {
        item.source_version_id,
        *db.scalars(
            select(ClaimSupport.source_version_id).filter_by(owner_id=owner, claim_id=item.id)
        ),
    }
    requests = set(
        db.scalars(
            select(Event.request_id)
            .filter_by(owner_id=owner)
            .where(
                Event.id.in_(
                    select(SourceVersion.source_id)
                    .filter_by(owner_id=owner, scope_id=sid)
                    .where(SourceVersion.id.in_(versions))
                )
            )
        )
    )
    ids = versions | {item.id}
    for trace in db.scalars(select(RetrievalTrace).filter_by(owner_id=owner, scope_id=sid)):
        if ids.intersection(refs([trace.selected, trace.candidates])):
            requests.add(trace.request_id)
    # Suppress context copied through previous answers, even if an old prompt had no direct citation.
    if requests:
        chats = {}
        turns = list(
            db.execute(
                select(Request.id, Request.conversation_id, Request.base_revision).where(
                    Request.owner_id == owner, Request.id.in_(requests)
                )
            )
        )
        for rid, cid, rev in turns:
            chats[cid] = min(chats.get(cid, rev), rev)
        for cid, rev in chats.items():
            requests.update(
                db.scalars(
                    select(Request.id)
                    .filter_by(owner_id=owner, conversation_id=cid)
                    .where(Request.base_revision >= rev)
                )
            )
    proposals = {
        p.id
        for p in db.scalars(select(MemoryProposal).filter_by(owner_id=owner, scope_id=sid))
        if versions.intersection(refs([p.support, p.candidate, p.original_candidate]))
    }
    if item.provenance and item.provenance.get("proposal_id"):
        proposals.add(item.provenance["proposal_id"])
    return {
        "memory_source": sorted(versions),
        "memory_proposal": sorted(proposals),
        "memory_turn": sorted(requests),
    }


def drop_index(db, owner, k):
    for model in (ClaimSearch, EmbeddingEntry):
        db.execute(delete(model).filter_by(owner_id=owner, claim_id=k))


def install_guards(db, user, store, sid, k, entries, at):
    for guard in entries:
        store.add(
            db,
            user,
            sid,
            guard["id"],
            guard["kind"],
            guard["data"],
            anchor=guard["anchor"],
            group=guard["group"],
            at=at,
        )
    drop_index(db, user.id, k)


def guards(db, owner, sid, k):
    rows = list(
        db.scalars(
            select(Row)
            .filter_by(owner_id=owner, scope_id=sid)
            .where(
                Row.kind.in_(
                    [
                        "memory_hidden",
                        "memory_source",
                        "memory_proposal",
                        "memory_turn",
                        "memory_block",
                    ]
                )
            )
        )
    )
    return rows


def impact(db, user, store, k, affected=None):
    choice = dict(ids=[], keep=[], affected=affected or [], forget=[k], claim_only=True)
    plan = inspect_selection(db, user, choice, store)
    turns = sorted(r["id"] for r in plan["summary"]["affected"])
    if affected is None and turns:
        return impact(db, user, store, k, turns)
    return choice, plan


def recover_guard(db, user, store, record, ledger):
    """Replay a content-free fence before the general erasure floor. Any drift fails closed."""
    data = record["decisions"]
    g = data["memory_guard"]
    sid, k = g["scope"], g["claim"]
    item = get_claim(db, user.id, sid, k)
    if g["action"] != "release" and (not item or material(item) != g["fingerprint"]):
        raise ValueError
    if g["action"] == "forget":
        install_guards(db, user, store, sid, k, g["entries"], record["deleted_at"])
    if g["action"] == "erase":
        _, plan = impact(db, user, store, k, data["affected"])
        erased = {r["id"] for r in ledger["history"] if r["owner_id"] == user.id}
        if plan["relational"] != data["version"] or any(
            r.id not in erased for r in plan["derived"]
        ):
            raise ValueError
        apply(db, user, plan, record["id"], store, record["deleted_at"], restoring=True)
    for row_id in g["removed"]:
        row = db.get(Row, (user.id, row_id))
        if row:
            if row.scope_id != sid or not row.kind.startswith("memory_"):
                raise ValueError
            db.delete(row)
    if g["action"] == "restore":
        index_claim(db, item)
    db.flush()


class Forget:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms
        self.publish = self.write_floor = None

    def listing(self, s, state):
        items = []
        blocks = []
        with recovery(s.db):
            for r in s.db.scalars(s._rows("memory_hidden")):
                info = protected_value(s.history, s.db, s.user, r)
                c = get_claim(s.db, s.user.id, s.scope, r.anchor)
                if c:
                    expired = info.until <= s.instant
                    items.append(
                        ForgottenRow(
                            id=c.id,
                            label="Expired · cleanup pending" if expired else label(c),
                            until=info.until,
                            expired=expired,
                        )
                    )
            for r in s.db.scalars(s._rows("memory_block")):
                if not get_claim(s.db, s.user.id, s.scope, r.group_id):
                    blocks.append(RelearningBlock(id=r.id, created=r.created_at))
        return ForgottenList(
            scope_id=s.scope, epoch=state.epoch, revision=state.revision, items=items, blocks=blocks
        )

    def review(
        self,
        s,
        k,
        body,
        *,
        automatic=False,
        principal=None,
        origin_change=None,
        reviewed_peers=(),
        preview_expires=None,
    ):
        db, user, sid, store = s.db, s.user, s.scope, s.history
        action = body.action
        now = s.instant
        require(self.f.settings.conversation_deletion_enabled, 403, "deletion_disabled")
        state = self.f.require(db, user, sid, "forget", revision=body.expected_revision)
        require(state.epoch == body.epoch)
        op = str(body.operation_id)
        previous = db.get(ChatRemoval, (user.id, op))
        binding = fingerprint(user, sid + "/" + k + (origin_change or ""), body)
        if previous:
            require(previous.digest == binding and "memory_guard" in previous.decisions)
            return MemoryImpact(state=previous.decisions["memory_guard"]["result"])
        if action == "release":
            block = s.by_id(k)
            require(block.kind == "memory_block", 404, "unknown_block")
            k = block.group_id
        hidden = s.find("memory_hidden", k)
        row = get_claim(db, user.id, sid, k)
        require((not row) if action == "release" else row, 404, "memory_not_found")
        if action == "forget":
            require(not hidden, 409, "already_hidden")
        if action in ("restore", "erase"):
            require(hidden, 409, "not_hidden")
        meta = protected_value(store, db, user, hidden) if hidden else None
        signature = material(row) if row else ""
        if meta and row:
            require(meta.fingerprint == signature, 409, "memory_changed")
        blockers = []
        affected = []
        review = {}
        targets = []
        plan = None
        seen = exclusions(s, row) if action == "forget" else {}
        if action == "restore":
            require(now < meta.until, 410, "forget_expired")
            if row.status == "active":
                for other in db.scalars(
                    select(Claim).filter_by(owner_id=user.id, scope_id=sid, status="active")
                ):
                    if other.id == k or s.find("memory_hidden", other.id):
                        continue
                    if (
                        (normalize(other.subject), normalize(other.predicate))
                        == (normalize(row.subject), normalize(row.predicate))
                        and (other.valid_to is None or other.valid_to > row.valid_from)
                        and (row.valid_to is None or row.valid_to > other.valid_from)
                    ):
                        if material(other) in meta.reviewed_peers:
                            continue
                        blockers.append("review_newer_fact")
                        break
        if action in ("restore", "release"):
            for guard in guards(db, user.id, sid, k):
                if guard.kind == "memory_hidden":
                    matches = guard.anchor == k
                else:
                    matches = protected_value(store, db, user, guard).original == k
                if matches:
                    targets.append(guard)
        if action == "erase":
            review, plan = impact(db, user, store, k)
            blockers = plan["summary"]["blockers"]
            affected = [
                f"{x['title']} · {x['at']} · {x['id']}" for x in plan["summary"]["affected"]
            ]
            if set(review["forget"]) != {r["id"] for r in plan["picked"]["claims"]}:
                blockers.append("other_claim")
            if automatic:
                require(
                    meta.agreed == 1
                    and meta.until <= now
                    and not affected
                    and not blockers
                    and meta.at_hide == dependency_stamp(db, user, store, plan["derived"]),
                    409,
                    "cleanup_needs_review",
                )
            targets = [hidden]
        derived = dependent_rows(db, user, store, {("claim", k)}) if row else []
        expires = body.expires if body.token else preview_expires or now + 300000
        require(expires and now < expires <= now + 300000, 409, "review_expired")
        token = s.address(
            "memory_hidden",
            [
                action,
                origin_change,
                list(reviewed_peers),
                op,
                k,
                state.epoch,
                state.revision,
                signature,
                expires,
                principal.digest if principal else "expiry",
                hidden.id if hidden else None,
                seen,
                blockers,
                sorted((r.id, r.revision) for r in targets + derived),
                plan["signature"] if plan else None,
            ],
        )
        if not automatic and not body.token:
            return MemoryImpact(
                state="preview",
                token=token,
                expires=expires,
                blockers=blockers,
                label=label(row) if row and (not meta or meta.until > now) else "Recovery block",
                affected=affected,
                related=len(derived) + len(seen.get("memory_turn", [])),
                counts=plan["summary"]["counts"] if plan else {},
            )
        require(automatic or str(body.token) == token)
        require(not blockers, 409, "review_conflicts")
        self.write_floor(prepare=True)
        entries = []
        choices = dict(
            ids=[],
            keep=[],
            affected=[],
            forget=[],
            requests=[],
            excerpts=[],
            epoch=user.data_epoch,
            version=signature,
        )
        if action == "forget":

            def add(kind, anchor, group, value):
                entries.append(
                    dict(
                        kind=kind,
                        anchor=anchor,
                        group=group,
                        id=new_id(),
                        data=value.model_dump(mode="json"),
                    )
                )

            add(
                "memory_hidden",
                k,
                k,
                MemoryHold(
                    until=now + 30 * DAY,
                    fingerprint=signature,
                    at_hide=dependency_stamp(db, user, store, derived),
                    reviewed_peers=list(reviewed_peers),
                ),
            )
            proof = Exclusion(original=k)
            mark = address(s, row.subject, row.predicate, row.value)
            require(not s.find("memory_block", mark), 409, "already_excluded")
            add("memory_block", mark, k, proof)
            for kind, keys in seen.items():
                for code in keys:
                    add(kind, s.address(kind, [k, code]), code, proof)
            install_guards(db, user, store, sid, k, entries, now)
            self.f.generation.cancel(user.id)
        elif action == "erase":
            choices.update(
                affected=review["affected"],
                forget=[k],
                version=plan["relational"],
                requests=plan["summary"]["requests"],
            )
            apply(db, user, plan, op, store, now)
        elif action == "restore":
            index_claim(db, row)
        if targets:
            store.erase(db, user, targets)
        result = dict(forget="hidden", restore="restored", erase="erased", release="released")[
            action
        ]
        if (
            action in ("forget", "restore")
            and not origin_change
            and (audit := db.info.get("changes"))
        ):
            audit.claim(db, row, result)
        choices["memory_guard"] = dict(
            action=action,
            claim=k,
            scope=sid,
            fingerprint=signature,
            result=result,
            entries=entries,
            removed=[r.id for r in targets],
        )
        seq = (
            db.scalar(select(func.max(ChatRemoval.sequence)).filter_by(owner_id=user.id)) or 0
        ) + 1
        db.add(
            ChatRemoval(
                id=op,
                owner_id=user.id,
                sequence=seq,
                decisions=choices,
                digest=binding,
                deleted_at=now,
            )
        )
        db.flush()
        return MemoryImpact(state=result)

    def expire(self, owner, sid):
        if not self.publish:
            return 0
        with self.f.locked(None, sid, owner=owner) as (db, user):
            s = Records(self.f.history, db, user, sid, instant=self.clock())
            keys = [
                r.anchor
                for r in db.scalars(s._rows("memory_hidden"))
                if not r.quarantined and s.open(r).until <= s.instant
            ]
        done = 0
        for k in keys[:10]:
            try:
                with self.publish:
                    with self.f.locked(None, sid, owner=owner) as (db, user), recovery(db):
                        state = self.f.require(db, user, sid, "forget", background=True)
                        op = ForgetAction(
                            operation_id=new_id(),
                            epoch=state.epoch,
                            expected_revision=state.revision,
                            action="erase",
                        )
                        self.review(
                            Records(self.f.history, db, user, sid, instant=self.clock()),
                            k,
                            op,
                            automatic=True,
                        )
                    self.write_floor()
                    done += 1
            except ServiceError:
                continue
        return done


def forget_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/memory"
    service = f.forget

    @api.get(path + "/forgotten", response_model=ForgottenList)
    def recently_forgotten(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "forget")
            return service.listing(
                Records(f.history, db, user, sid, instant=service.clock()), state
            )

    @api.post(path + "/{claim_id}/review", response_model=MemoryImpact)
    def review_memory(scope_id: UUID, claim_id: UUID, body: ForgetAction, principal=auth):
        sid = str(scope_id)
        require(service.publish and service.write_floor, 503, "ledger_unavailable")
        with service.publish:
            with f.locked(principal, sid) as (db, user), recovery(db):
                result = service.review(
                    Records(f.history, db, user, sid, instant=service.clock()),
                    str(claim_id),
                    body,
                    principal=principal,
                )
            if body.token:
                service.write_floor()
            return result
