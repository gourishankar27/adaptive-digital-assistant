"""Content-free, device-bound reviews. Never evaluate a filter twice."""

from collections import OrderedDict
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid5

from fastapi import Depends
from pydantic import Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from ada import chat_contracts as wire
from ada.agent_models import AgentRun
from ada.chat_library import Action, Filter, Strict, digest, found, require, search
from ada.chat_models import ChatOperation, ChatRemoval
from ada.errors import ServiceError
from ada.evidence import content_hash, record_source
from ada.history_models import HistoryRecord
from ada.inventory import content_tables
from ada.models import Claim, Scope, SourceVersion, User, new_id, now_ms
from ada.proposal_models import ClaimSupport, MemoryProposal
from ada.review_integrity import valid_review
from ada.security_models import DeletedRequest

BATCH = 500


class Selection(Action):
    include_tool_history: bool = False
    space_id: UUID | None = None
    document_id: UUID | None = None
    forget: list[UUID] = Field(default_factory=list, max_length=BATCH)
    ids: list[UUID] = Field(default_factory=list, max_length=BATCH)
    filters: Filter | None = None
    exclude: list[UUID] = Field(default_factory=list, max_length=BATCH)
    keep: list[UUID] = Field(default_factory=list, max_length=BATCH)
    affected: list[UUID] = Field(default_factory=list, max_length=BATCH)


class Confirm(Action):
    token: UUID


class Changes(Strict):
    after: int = Field(0, ge=0)


class Ack(Changes):
    pass


def refs(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from refs(v)
    elif isinstance(value, (tuple, list)):
        for v in value:
            yield from refs(v)
    elif isinstance(value, str) and len(value) == 36:
        yield value


def selection(db, owner, body):
    if body.space_id or body.document_id:
        from ada.space_controls import targets

        require(
            not (body.space_id and body.document_id)
            and not (
                body.ids
                or body.filters
                or body.exclude
                or body.forget
                or body.keep
                or body.affected
            ),
            422,
            "single_removal_target",
        )
        return dict(
            **targets(
                db,
                owner,
                str(body.space_id) if body.space_id else None,
                str(body.document_id) if body.document_id else None,
            ),
            forget=[],
            keep=[],
            affected=[],
        )
    if body.filters:
        require(
            not body.ids
            and any(v is not None and str(v).strip() for v in body.filters.model_dump().values()),
            422,
            "filter_required",
        )
        chosen = {x["id"] for x in search(db, owner, body.filters)}
        excluded = set(map(str, body.exclude))
        require(excluded <= chosen)
        chosen -= excluded
    else:
        require(not body.exclude, 422, "filter_required")
        chosen = set(map(str, body.ids))
    require(0 < len(chosen) + len(body.forget) <= BATCH, 422, "select_1_to_500")
    require(not set(body.forget).intersection(body.keep), 422, "conflicting_choices")
    return dict(
        ids=sorted(chosen),
        forget=sorted(set(map(str, body.forget))),
        keep=sorted(set(map(str, body.keep))),
        affected=sorted(set(map(str, body.affected))),
    )


def stamp(data):
    return digest(
        [
            {k: digest(list(v)) if isinstance(v, bytes) else v for k, v in row.items()}
            for row in data
        ]
    )


def retained(db, user):
    # Only evidence preserved by this owner's earlier operation is eligible.
    kept = set()
    excerpts = set()
    for row in db.scalars(
        select(ChatRemoval.decisions).filter_by(owner_id=user.id).order_by(ChatRemoval.sequence)
    ):
        if row["epoch"] == user.data_epoch:
            kept.update(row["keep"])
            kept.difference_update(row["forget"])
            excerpts.update(x["id"] for x in row["excerpts"])
    return kept, excerpts


def inspect_selection(db, user, choice, store):
    from ada.memory_visibility import recovery

    with recovery(db):
        return _inspect_selection(db, user, choice, store)


def _inspect_selection(db, user, choice, store):
    """Audit reference-bearing columns as well as FKs. An unknown link stops execution."""
    owner = user.id
    selected = set(choice["ids"])
    keep = set(choice["keep"])
    # Select only the authenticated owner's graph. Never log it or return raw snapshots.
    rows = {}
    tables = {t.name: t for t in content_tables()}
    skip = {
        "history_keys",
        "history_records",
        "document_search",
        "document_chunks",
        "document_uploads",
        "personalities",
    }
    for name, t in tables.items():
        if name in skip:
            continue
        rows[name] = [
            dict(r)
            for r in db.execute(
                select(t).where(t.c.owner_id == owner).order_by(*t.primary_key.columns)
            ).mappings()
        ]
    chat = {r["id"]: r for r in rows["conversations"]}
    private = {r["id"]: r for r in rows["chat_entries"] if r["mode"] == "private"}
    require(selected <= chat.keys() | private.keys(), 404, "chat_item_not_found")
    blockers = set()
    forget = set(choice["forget"])
    prior, excerpts = retained(db, user)
    # Only the server-side memory review can construct a claim-only choice.
    individual = choice.get("claim_only", False)
    if not individual:
        require(forget <= prior, 404, "chat_item_not_found")
    else:
        require(not selected and len(forget) == 1 and not keep)
    claimed = [(r["id"], r["source_version_id"]) for r in rows["claims"]]
    claimed.extend((r["claim_id"], r["source_version_id"]) for r in rows["claim_support"])
    released = {v for k, v in claimed if k in forget and v in excerpts}
    shared_excerpts = {v for k, v in claimed if k not in forget and v in released}
    requests = {r["id"] for r in rows["requests"] if r["conversation_id"] in selected}
    # Follow citations and frozen prompts to their dependent turns. Later context
    # can contain earlier answers, so require a separate approval for every such turn.
    while True:
        events = {r["id"] for r in rows["events"] if r["request_id"] in requests}
        versions = {
            r["id"]: r
            for r in rows["source_versions"]
            if r["source_id"] in events or r["endorses_id"] in events or r["id"] in released
        }
        supports = [r for r in rows["claim_support"] if r["source_version_id"] in versions]
        related = {r["claim_id"] for r in supports if r["source_version_id"] not in shared_excerpts}
        claims = {
            r["id"]: r
            for r in rows["claims"]
            if r["source_version_id"] in versions.keys() - shared_excerpts
            or r["id"] in related | forget
        }
        linked = events | (versions.keys() - shared_excerpts) | claims.keys()
        dependencies = {
            r["request_id"] for r in rows["retrieval_traces"] if linked.intersection(refs(r))
        }
        cutoff = {}
        for r in rows["requests"]:
            if r["id"] in dependencies and r["conversation_id"] not in selected:
                cid = r["conversation_id"]
                cutoff[cid] = min(cutoff.get(cid, r["created_at"]), r["created_at"])
        more = {
            r["id"]
            for r in rows["requests"]
            if r["conversation_id"] in cutoff and r["created_at"] >= cutoff[r["conversation_id"]]
        }
        if more <= requests:
            break
        requests |= more
    affected = [
        dict(
            id=r["id"],
            conversation_id=r["conversation_id"],
            title=chat[r["conversation_id"]]["title"],
            at=r["created_at"],
        )
        for r in rows["requests"]
        if r["id"] in requests and r["conversation_id"] not in selected
    ]
    if {r["id"] for r in affected} != set(choice["affected"]):
        blockers.add("approve_affected_turns")
    if any(r["id"] in requests and r["status"] == "running" for r in rows["requests"]):
        blockers.add("active_request")
    require(keep <= claims.keys())
    require(forget <= claims.keys(), 404, "chat_item_not_found")
    drop = claims.keys() - keep
    if any(c["superseded_by"] in drop and c["id"] not in drop for c in rows["claims"]):
        blockers.add("preserve_correction_chain")
    passages = []
    memories = []
    for key, c in claims.items():
        item = db.get(Claim, key)
        if not valid_review(db, item):
            blockers.add("unverifiable_review")
        links = [s for s in supports if s["claim_id"] == key] or [c]
        quotes = []
        for s in links:
            v = versions.get(s["source_version_id"])
            if v is None and individual:
                # A separately authored note or chat survives removal of an assertion.
                v = next(
                    (row for row in rows["source_versions"] if row["id"] == s["source_version_id"]),
                    None,
                )
            require(v, 409, "missing_evidence")
            a, b = s["span_start"], s["span_end"]
            if not (
                v["scope_id"] == c["scope_id"]
                and v["content_hash"] == content_hash(v["content"]) == s["evidence_hash"]
                and 0 <= a < b <= len(v["content"])
                and v["content"][a:b] == s["quote"]
            ):
                blockers.add("invalid_evidence")
            if key in keep and v["trust_class"] != "user_explicit":
                blockers.add("unsupported_trust")
            quotes.append(
                dict(
                    quote=s["quote"],
                    at=v["created_at"],
                    speaker=v["trust_class"],
                    whole=a == 0 and b == len(v["content"]),
                    overlap=any(
                        other["claim_id"] != key
                        and other["source_version_id"] == v["id"]
                        and other["span_start"] < b
                        and other["span_end"] > a
                        for other in supports + [dict(x, claim_id=x["id"]) for x in claims.values()]
                    ),
                )
            )
            if key in keep:
                passages.append((s, v))
        memories.append(dict(id=key, value=c["value"], keep=key in keep, quotes=quotes))
    for shared_id in shared_excerpts:
        del versions[shared_id]
    # Reviewed endorsements are separate assertions. Remove one only with its claim.
    endorsements = {
        r["endorsement_source_version_id"] for r in rows["memory_reviews"] if r["claim_id"] in drop
    }
    for r in rows["source_versions"]:
        if r["id"] in endorsements:
            versions[r["id"]] = r
    source_ids = {v["source_id"] for v in versions.values()}
    impacted = linked | requests | selected | source_ids
    tool_rows = {}
    if "tool_runs" in choice:
        runs = [r for r in rows["agent_runs"] if r["conversation_id"] in selected]
        run_ids = {r["id"] for r in runs}
        require(sorted(run_ids) == choice["tool_runs"], 409, "review_changed")
        tool_rows["agent_runs"] = runs
        for name in ("agent_steps", "agent_approvals", "agent_receipts"):
            tool_rows[name] = [r for r in rows[name] if r["run_id"] in run_ids]
        if any(r["status"] == "running" for r in runs) or any(
            step["status"] in ("model", "executing") for step in tool_rows["agent_steps"]
        ):
            blockers.add("active_tool")
        # A pending proposal can be discarded. Never approve or execute it on cleanup.
        impacted = impacted | {r["id"] for records in tool_rows.values() for r in records}
        for name, records in tool_rows.items():
            removing = {r["id"] for r in records}
            if any(r["id"] not in removing and impacted.intersection(refs(r)) for r in rows[name]):
                blockers.add("linked_" + name)
    extractions = {r["id"] for r in rows["memory_extractions"] if impacted.intersection(refs(r))}
    forgotten_proposals = {
        r["proposal_id"] for r in rows["memory_reviews"] if r["claim_id"] in forget
    }
    extractions.update(
        r["extraction_id"] for r in rows["memory_proposals"] if r["id"] in forgotten_proposals
    )
    if any(
        r["state"] == "processing" and r["id"] in extractions for r in rows["memory_extractions"]
    ):
        blockers.add("active_extraction")
    proposals = {r["id"] for r in rows["memory_proposals"] if r["extraction_id"] in extractions}
    retained_proposals = {
        r["proposal_id"]
        for r in rows["memory_reviews"]
        if r["proposal_id"] in proposals and r["claim_id"] and r["claim_id"] not in drop
    }
    remove_proposals = proposals - retained_proposals
    retained_extractions = {
        r["extraction_id"] for r in rows["memory_proposals"] if r["id"] in retained_proposals
    }
    if retained_proposals and any(
        r["id"] in retained_proposals
        and not any(
            c["provenance"] and c["provenance"]["proposal_id"] == r["id"] for c in claims.values()
        )
        for r in rows["memory_proposals"]
    ):
        blockers.add("shared_extraction")
    protected = default_private(db, user, private, selected, versions, store, blockers)
    lookup = {
        "claims": ("id", drop),
        "claim_search": ("claim_id", drop),
        "claim_entity_links": ("claim_id", drop),
        "claim_support": ("claim_id", drop),
        "memory_reviews": ("proposal_id", remove_proposals),
        "memory_proposals": ("id", remove_proposals),
        "memory_extractions": ("id", extractions - retained_extractions),
        "source_versions": ("id", versions.keys()),
        "sources": ("id", source_ids),
        "requests": ("id", requests),
        "events": ("request_id", requests),
        "retrieval_traces": ("request_id", requests),
        "conversations": ("id", selected),
        "chat_entries": ("id", selected),
        **{
            n: ("request_id", requests)
            for n in ("stream_attempts", "stream_events", "voice_inputs", "long_voice_inputs")
        },
        **{
            n: ("conversation_id", selected)
            for n in (
                "conversation_prompt_changes",
                "expression_bindings",
                "expression_sessions",
                "expression_preferences",
            )
        },
    }
    picked = dict(tool_rows)
    # Work fields hold source pins, never cached source text. The owner's saved
    # wording, revision and schedule stay intact when an evidence link disappears.
    linked_work = [r for r in rows["work_items"] if impacted.intersection(refs(r["fields"]))]
    work_ids = {r["id"] for r in linked_work}
    detached = {}
    for n in ("work_items", "work_revisions"):
        detached[n] = [r for r in rows[n] if impacted.intersection(refs(r["fields"]))]
    linked_schedules = [
        r for r in rows["schedules"] if r["id"] in {w["schedule_id"] for w in linked_work}
    ]
    picked["work_briefs"] = [
        r for r in rows["work_briefs"] if (impacted | work_ids).intersection(refs(r["snapshot"]))
    ]
    for n, (field, values) in lookup.items():
        picked[n] = [r for r in rows[n] if r[field] in values]
    for n in ("embedding_entries", "chat_operations", "expression_receipts"):
        picked[n] = [r for r in rows[n] if impacted.intersection(refs(r))]
    for n, data in rows.items():
        if n in picked or n in detached or n in ("scopes", "chat_groups"):
            continue
        if any(impacted.intersection(refs(r)) for r in data):
            blockers.add("linked_" + n)
    # A kept correction must retain its original interval. Never reopen its predecessor.
    for r in rows["claims"]:
        if r["id"] not in claims and r["source_version_id"] in versions:
            blockers.add("shared_evidence")
    for r in rows["expression_sessions"]:
        if r["conversation_id"] not in selected and r["last_request_id"] in requests:
            blockers.add("dependent_session")
    renames = {
        r["id"]
        for r in rows["scopes"]
        if any(
            c["scope_id"] == r["id"] and c["title"] == r["name"] and cid in selected
            for cid, c in chat.items()
        )
    }
    shared = {r["scope_id"] for k, r in (chat | private).items() if k not in selected}
    renames -= shared
    assets = {}
    if "space_id" in choice:
        from ada.space_controls import review_assets

        assets = review_assets(db, owner, choice, rows, tables, picked, protected, blockers, refs)
        renames.discard(choice["space_id"])
    from ada.records import dependent_rows

    roots = {("conversation", key) for key in selected}
    roots.update(("request", key) for key in requests)
    roots.update(("event", key) for key in events)
    roots.update(("claim", key) for key in claims)
    roots.update(("work", key) for key in work_ids)
    roots.update(("version", r["id"]) for r in picked["source_versions"])
    from ada.space_controls import book_removal

    book = book_removal(db, user, choice)
    roots.update(("record", row.id) for row in book)
    derived = dependent_rows(db, user, store, roots, space=choice.get("space_id")) + book
    if any(r.kind == "feature_control" for r in derived):
        if db.scalar(
            select(HistoryRecord.id)
            .where(
                HistoryRecord.owner_id == owner,
                HistoryRecord.kind == "feature_grants",
                HistoryRecord.scope_id != choice["space_id"],
            )
            .limit(1)
        ):
            blockers.add("move_settings_home")
    ident = {n: stamp(v) for n, v in picked.items() if v}
    ident.update(
        work=[stamp(v) for v in detached.values()],
        reminders=stamp(linked_schedules),
        claims=stamp(list(claims.values())),
        supports=stamp(supports),
        private=digest(sorted((r.id, r.revision, content_hash(r.sealed.hex())) for r in protected)),
        renames=sorted(renames),
        epoch=user.data_epoch,
    )
    result = dict(
        **assets,
        ids=choice["ids"],
        conversations=[
            dict(
                id=k,
                title=(chat.get(k) or private[k])["title"],
                mode="normal" if k in chat else "private",
            )
            for k in choice["ids"]
        ],
        work=[
            dict(
                id=w["id"],
                description=w["fields"]["description"],
                reminder=w["schedule_id"] is not None,
            )
            for w in linked_work
        ],
        memories=memories,
        affected=affected,
        blockers=sorted(blockers),
        counts={n: len(data) for n, data in picked.items() if data},
        private_turns=len(protected),
        renamed_spaces=len(renames),
        requests=sorted(requests | {r.id for r in protected}),
    )
    # The old relational signature remains valid for restoring older snapshots.
    # Current previews also bind every sealed dependency, including its version.
    relational = digest([choice, ident, result])
    signature = relational
    if derived:
        result["counts"]["derived_records"] = sum(r.kind != "record_link" for r in derived)
        result["counts"]["dependency_links"] = sum(r.kind == "record_link" for r in derived)
        signature = digest(
            [relational, [(r.id, r.revision, content_hash(r.sealed.hex())) for r in derived]]
        )
    return dict(
        summary=result,
        signature=signature,
        relational=relational,
        derived=derived,
        picked=picked,
        passages=passages,
        protected=protected,
        renames=renames,
        retained_extractions=retained_extractions,
        detached=detached,
        source_ids=versions.keys(),
    )


def default_private(db, user, private, selected, versions, store, blockers):
    rows = []
    for cid, e in private.items():
        turns = db.scalars(
            select(HistoryRecord).filter_by(
                owner_id=user.id, scope_id=e["scope_id"], group_id=cid, kind="private_turn"
            )
        )
        for r, data in store.read_many(db, user, e["scope_id"], turns):
            if cid in selected:
                rows.append(r)
            elif versions.keys() & set(data["sources"]):
                blockers.add("dependent_private_turn")
    return rows


def preserve(db, owner, passages, operation):
    excerpts = {}
    reviewed = set()
    for s, v in passages:
        key = f"{v['id']}/{s['span_start']}/{s['span_end']}"
        if key not in excerpts:
            new = str(uuid5(UUID(operation), key))
            row = record_source(
                db,
                owner=owner,
                scope_id=v["scope_id"],
                content=s["quote"],
                kind="user_note",
                source_id=new,
            )
            from ada.models import Source

            db.get(Source, new).created_at = row.created_at = v["created_at"]
            excerpts[key] = row
        row = excerpts[key]
        if "ordinal" in s:
            item = db.get(ClaimSupport, (owner, s["claim_id"], s["ordinal"]))
            reviewed.add(s["claim_id"])
        else:
            item = db.get(Claim, s["id"])
        item.source_version_id = row.id
        item.span_start, item.span_end, item.evidence_hash = 0, len(row.content), row.content_hash
    db.flush()
    for claim_id in reviewed:
        claim = db.get(Claim, claim_id)
        p = db.get(MemoryProposal, (owner, claim.provenance["proposal_id"]))
        links = []
        for item in db.scalars(
            select(ClaimSupport)
            .filter_by(owner_id=owner, claim_id=claim_id)
            .order_by(ClaimSupport.ordinal)
        ):
            v = db.get(SourceVersion, item.source_version_id)
            from ada.models import Source

            links.append(
                dict(
                    source_id=v.source_id,
                    source_version=v.version,
                    source_origin=db.get(Source, v.source_id).kind,
                    trust_class=v.trust_class,
                    evidence=dict(
                        source_version_id=v.id,
                        span_start=item.span_start,
                        span_end=item.span_end,
                        quote=item.quote,
                        content_hash=item.evidence_hash,
                    ),
                )
            )
        p.support = links
        pins = [
            dict(
                source_version_id=link["evidence"]["source_version_id"],
                version=link["source_version"],
                content_hash=link["evidence"]["content_hash"],
                span_start=link["evidence"]["span_start"],
                span_end=link["evidence"]["span_end"],
            )
            for link in links
        ]
        p.candidate = {**p.candidate, "support": pins}
        p.original_candidate = p.candidate
        p.edits = []
        claim.provenance = {**claim.provenance, "support": links}
        db.flush()
        require(valid_review(db, claim), 409, "invalid_retained_review")
    return [dict(id=r.id, created_at=r.created_at, hash=r.content_hash) for r in excerpts.values()]


def apply(db, user, plan, operation, store, at, restoring=False):
    summary = plan["summary"]
    require(not summary["blockers"], 409, "unresolved_dependencies")
    owner = user.id
    excerpts = preserve(db, owner, plan["passages"], operation)
    if not restoring:
        store.erase(db, user, [*plan["protected"], *plan["derived"]])
    else:
        for row in [*plan["protected"], *plan["derived"]]:
            db.delete(row)
    for sid in plan["renames"]:
        db.get(Scope, sid).name = "Saved space"
    from ada.work_models import WorkItem, WorkRevision

    for name, records in plan["detached"].items():
        for record in records:
            item = (
                db.get(WorkItem, (owner, record["id"]))
                if name == "work_items"
                else db.get(WorkRevision, (owner, record["item_id"], record["revision"]))
            )
            fields = dict(item.fields)
            fields["pins"] = [
                pin
                for pin in fields.get("pins", [])
                if pin["source_version_id"] not in plan["source_ids"]
            ]
            if fields.get("origin_request_id") in summary["requests"]:
                fields["origin_request_id"] = None
            item.fields = fields
    from ada.proposal_models import MemoryExtraction

    for key in plan["retained_extractions"]:
        record = db.get(MemoryExtraction, (owner, key))
        record.sources = []
        record.validation = {}
    db.flush()
    for t in content_tables():
        records = plan["picked"].get(t.name, [])
        if t.name == "chat_operations":
            for old in records:
                db.get(ChatOperation, (owner, old["id"])).result = {"removed_chat": True}
            continue
        if records:
            keys = [c.name for c in t.primary_key.columns]
            from sqlalchemy import tuple_

            for i in range(0, len(records), 100):
                batch = records[i : i + 100]
                db.execute(
                    delete(t).where(
                        t.c.owner_id == owner,
                        tuple_(*(t.c[k] for k in keys)).in_(
                            [tuple(r[k] for k in keys) for r in batch]
                        ),
                    )
                )
    for rid in summary["requests"]:
        if not db.get(DeletedRequest, (owner, rid)):
            db.add(DeletedRequest(owner_id=owner, request_id=rid, job_id=operation, deleted_at=at))
    db.flush()
    return excerpts


def receipt(row):
    return dict(
        spaces=[row.decisions["space_id"]] if row.decisions.get("space_id") else [],
        documents=row.decisions.get("document_ids", []),
        operation_id=row.id,
        sequence=row.sequence,
        ids=row.decisions["ids"],
        requests=row.decisions["requests"],
        state="server_removed",
        pending="device_sync",
    )


def recover_conversations(conn, store, ledger):
    """Replay in the caller's isolated restore transaction. Fail on any evidence drift."""
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session

    from ada.operations import RecoveryError

    try:
        with Session(bind=conn, join_transaction_mode="create_savepoint") as db, db.begin():
            for record in ledger["conversations"]:
                owner, op = record["owner_id"], record["id"]
                user = db.get(User, owner)
                if not user or db.get(ChatRemoval, (owner, op)):
                    continue
                data = record["decisions"]
                if data["epoch"] >= user.data_epoch and "memory_guard" in data:
                    from ada.forget import recover_guard

                    recover_guard(db, user, store, record, ledger)
                elif data["epoch"] >= user.data_epoch:
                    choices = {k: data[k] for k in ("ids", "keep", "affected", "forget")}
                    if "tool_runs" in data:
                        choices["tool_runs"] = data["tool_runs"]
                    if "space_id" in data:
                        choices.update(
                            {
                                k: data[k]
                                for k in ("space_id", "document_id", "document_ids", "upload_ids")
                            }
                        )
                    plan = inspect_selection(db, user, choices, store)
                    covered = {r["id"] for r in ledger.get("history", ()) if r["owner_id"] == owner}
                    if any(r.id not in covered for r in plan["derived"]):
                        raise ValueError
                    if (
                        plan["relational"] != data["version"]
                        or data["requests"] != plan["summary"]["requests"]
                    ):
                        raise ValueError
                    kept = apply(db, user, plan, op, store, record["deleted_at"], restoring=True)
                    if kept != data["excerpts"]:
                        raise ValueError
                db.add(ChatRemoval(**record))
                db.flush()
                db.expire_all()
    except (ServiceError, SQLAlchemyError, ValueError, KeyError, TypeError):
        raise RecoveryError(
            "Conversation evidence changed. A newer verified backup is required"
        ) from None


def install(api, access, locked, settings, app):
    store = app.state.private_history.history
    cache = OrderedDict()
    # The host runs exactly one worker. Serialize marker publication across
    # owners, and never expose a successful receipt before the independent copy.
    publishing = Lock()

    def ledger(*, prepare=False):
        if not settings.conversation_ledger_directory:
            return
        from ada import host_backup
        from ada.host_security import atomic_json

        root = Path(settings.conversation_ledger_directory)
        marker = root / "conversation-ledger.pending"
        try:
            if prepare:
                host_backup.key(root)
                atomic_json(marker, {"state": "pending"})
            elif marker.exists():
                host_backup.refresh_ledger(None, root, settings)
                marker.unlink()
        except Exception:
            # Never disclose the backup path, connection details or key errors.
            raise ServiceError(503, "recovery_record_unavailable") from None

    if getattr(app.state, "features", None):
        app.state.features.forget.publish = publishing
        app.state.features.forget.write_floor = ledger

    @api.get("/retained", response_model=list[wire.RetainedMemory])
    def kept_memories(p=Depends(access)):
        with locked(p) as (db, user):
            keys, excerpts = retained(db, user)
            return [
                dict(
                    id=c.id,
                    value=c.value,
                    at=c.created_at,
                    label="Quote from a deleted conversation",
                )
                for c in db.scalars(
                    select(Claim).filter_by(owner_id=user.id).order_by(Claim.created_at.desc())
                )
                if c.id in keys
            ]

    @api.post("/preview", response_model=wire.ChatReview)
    def preview(body: Selection, p=Depends(access)):
        with locked(p) as (db, user):
            choice = selection(db, p.owner, body)
            if body.include_tool_history and choice["ids"]:
                choice["tool_runs"] = sorted(
                    db.scalars(
                        select(AgentRun.id).where(
                            AgentRun.owner_id == p.owner,
                            AgentRun.conversation_id.in_(choice["ids"]),
                        )
                    )
                )
            plan = inspect_selection(db, user, choice, store)
            token = new_id()
            expires = now_ms() + 300000
            if len(cache) >= 128:
                cache.popitem(last=False)
            cache[token] = (p.digest, str(body.operation_id), expires, choice, plan["signature"])
            return dict(
                **plan["summary"], token=token, operation_id=str(body.operation_id), expires=expires
            )

    @api.post("/confirm", response_model=wire.ChatReceipt)
    def confirm(body: Confirm, p=Depends(access)):
        require(settings.conversation_deletion_enabled, 403, "deletion_disabled")
        # Do not weaken exclusive publication. Stop only reads matched by a genuine,
        # live review from this session. A draining HTTP operation may need a retry.
        reviewed = cache.get(str(body.token))
        if (
            reviewed
            and reviewed[0] == p.digest
            and reviewed[1] == str(body.operation_id)
            and now_ms() < reviewed[2]
        ):
            app.state.features.withdraw_reading(p.owner, reviewed[3])
        app.state.security_gate.exclusive(p.owner)
        with publishing:
            result = commit(p, str(body.operation_id), str(body.token))
            ledger()
            return result

    def commit(p, op, token):
        try:
            with locked(p) as (db, user):
                prior = db.get(ChatRemoval, (p.owner, op))
                if prior:
                    require(prior.digest == digest(token))
                    return receipt(prior)
                principal, operation, expires, choice, version = found(cache.get(token))
                require(principal == p.digest and operation == op, 404, "chat_item_not_found")
                require(now_ms() < expires, 409, "review_expired")
                plan = inspect_selection(db, user, choice, store)
                require(plan["signature"] == version, 409, "review_changed")
                require(not plan["summary"]["blockers"], 409, "unresolved_dependencies")
                ledger(prepare=True)
                instant = now_ms()
                excerpts = apply(db, user, plan, op, store, instant)
                seq = (
                    db.scalar(select(func.max(ChatRemoval.sequence)).filter_by(owner_id=p.owner))
                    or 0
                ) + 1
                decisions = dict(
                    **choice,
                    epoch=user.data_epoch,
                    version=plan["relational"],
                    requests=plan["summary"]["requests"],
                    excerpts=excerpts,
                )
                row = ChatRemoval(
                    owner_id=p.owner,
                    id=op,
                    deleted_at=instant,
                    digest=digest(token),
                    sequence=seq,
                    decisions=decisions,
                )
                db.add(row)
                return receipt(row)
        except IntegrityError:
            raise ServiceError(409, "linked_content_remains") from None

    @api.post("/status", response_model=wire.ChatReceipt)
    def status(body: Action, p=Depends(access)):
        with locked(p) as (db, user):
            result = receipt(found(db.get(ChatRemoval, (p.owner, str(body.operation_id)))))
        with publishing:
            ledger()
        return result

    @api.get("/changes", response_model=wire.ChatChanges)
    def sync(after: int = 0, p=Depends(access)):
        require(after >= 0, 422, "invalid_sequence")
        return changes(Changes(after=after), p)

    @api.post("/changes", response_model=wire.ChatChanges)
    def changes(body: Changes, p=Depends(access)):
        # A crash after commit can leave the marker. Restore stays fenced even
        # if the independent disk is unavailable. Clients still purge locally.
        if settings.conversation_ledger_directory:
            with publishing:
                try:
                    ledger()
                except ServiceError:
                    pass
        with locked(p) as (db, user):
            rows = db.scalars(
                select(ChatRemoval)
                .filter_by(owner_id=p.owner)
                .where(ChatRemoval.sequence > body.after)
                .order_by(ChatRemoval.sequence)
                .limit(100)
            )
            return dict(owner=p.owner, changes=[receipt(row) for row in rows])

    @api.post("/ack", response_model=wire.SyncAck)
    def ack(body: Ack, p=Depends(access)):
        with locked(p) as (db, user):
            key = str(
                uuid5(UUID(p.owner), "chat-sync/" + (p.credential_id or p.session_id or p.digest))
            )
            current = (
                db.scalar(select(func.max(ChatRemoval.sequence)).filter_by(owner_id=p.owner)) or 0
            )
            require(0 <= body.after <= current)
            row = db.get(ChatOperation, (p.owner, key))
            if row:
                require(row.digest == "ack")
                row.result = {"sequence": max(body.after, row.result["sequence"])}
            else:
                row = ChatOperation(
                    owner_id=p.owner, id=key, digest="ack", result={"sequence": body.after}
                )
                db.add(row)
            return row.result
