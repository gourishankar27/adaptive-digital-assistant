"""Reconcile a day with authoritative evidence. No history entry stores a second quotation."""

from datetime import date
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.forget import ForgetAction, get_claim, label, material
from ada.history_models import HistoryRecord as Row
from ada.memory_visibility import recovery
from ada.models import Conversation, Event, Request, User
from ada.records import DAY, MemoryChange, Records, Ref, Reversal, dependent_rows, protected_value
from ada.schedule_time import zone
from ada.time_sense import local


class MutationRow(BaseModel):
    id: UUID
    at: int
    cause: str
    actor: str
    target_kind: str
    target: UUID
    chat: UUID | None
    available: bool
    reversible: bool
    detail: str
    previous: int | None
    following: int | None


class MutationPage(BaseModel):
    day: date
    zone: str
    total: int
    items: list[MutationRow]
    offset: int
    revision: int
    scope_id: UUID
    epoch: int


class ReverseAction(FeatureWrite):
    token: UUID | None = None
    expires: int | None = None


class ReversePlan(BaseModel):
    token: UUID | None = None
    expires: int | None = None
    state: str
    reason: str
    affects: dict[str, int] = {}


def for_chat(s, sources):
    for ref in sources:
        if ref.kind in ("event", "version"):
            cid = s.db.scalar(
                select(Event.conversation_id).filter_by(owner_id=s.user.id, id=ref.id)
            )
        elif ref.kind == "request":
            cid = s.db.scalar(
                select(Request.conversation_id).filter_by(owner_id=s.user.id, id=ref.id)
            )
        else:
            continue
        if cid and s.db.scalar(
            select(Conversation.id).filter_by(owner_id=s.user.id, id=cid, scope_id=s.scope)
        ):
            return cid
    return None


def verified(s, target):
    from ada.evidence import content_hash
    from ada.models import SourceVersion
    from ada.review_integrity import valid_review

    v = s.db.scalar(
        select(SourceVersion).filter_by(
            owner_id=s.user.id, scope_id=s.scope, id=target.source_version_id
        )
    )
    return bool(
        v
        and v.created_at <= s.instant
        and v.trust_class == "user_explicit"
        and valid_review(s.db, target)
        and target.evidence_hash == v.content_hash == content_hash(v.content)
        and v.content[target.span_start : target.span_end] == target.quote
    )


def action_value(row, item):
    return str(row.revision)


class Changes:
    def __init__(self, f):
        self.f = f
        self.kinds = {
            "word_fix": "word_fixes",
            "meaning_rule": "corrections",
            "project_term": "dictionary",
            "owner_term": "global_dictionary",
            "kept_idea": "ideas",
            "memory_note": "sureness",
            "recall_rule": "recall",
            "style_trial": "style",
            "opinion_change": "opinions",
            "style_vote": "style",
            "style_choice": "style",
        }
        self.handlers = {}
        self.handlers["memory_note"] = lambda value, old: ("confirmed", "owner")
        self.handlers["recall_rule"] = lambda value, old: (value.action, "owner")
        self.handlers["style_trial"] = lambda value, old: ("proposed", "automatic")
        self.handlers["opinion_change"] = lambda value, old: ("proposed", "automatic")
        self.handlers["style_vote"] = lambda value, old: (value.signal, "owner")
        self.handlers["style_choice"] = lambda value, old: (value.decision, "owner")

    def on(self, db, user, sid):
        if "memory_changes" not in self.f.names:
            return False
        state = self.f.snapshot(db, user, sid)
        return any(x.feature == "memory_changes" and x.effective for x in state.features)

    def claim(self, db, item, cause, actor="owner", *, reverses=None):
        if "memory_changes" not in self.f.names:
            return
        user = db.get(User, item.owner_id)
        if not self.on(db, user, item.scope_id):
            return
        s = Records(self.f.history, db, user, item.scope_id)
        refs = [Ref(kind="claim", id=item.id)]
        if (
            item.valid_from > s.instant
            or item.valid_to is not None
            and item.valid_to <= s.instant
            or item.status != "active"
        ):
            refs = []
        v = Ref(kind="version", id=item.source_version_id)
        chat = for_chat(s, [v])
        if not refs:
            from ada.models import SourceVersion

            version = db.get(SourceVersion, v.id)
            if version and version.created_at <= s.instant:
                refs = [v.model_copy(update={"revision": version.version})]
        self.remember(
            s, "claim", item.id, material(item), cause, actor, refs, chat, None, 1, reverses
        )

    def remember(
        self, s, kind, target, stamp, cause, actor, refs, chat, previous, following, reverses=None
    ):
        return s.save(
            "memory_change",
            MemoryChange(
                target_kind=kind,
                target=target,
                stamp=stamp,
                cause=cause,
                actor=actor,
                sources=refs,
                chat=chat,
                previous=previous,
                following=following,
                reverses=reverses,
                event_at=s.instant,
            ),
        )

    def record(self, s, row, value, expected):
        if row.kind not in self.kinds or not self.on(s.db, s.user, s.scope):
            return
        cause = "updated" if expected else "added"
        actor = "owner"
        if row.kind == "meaning_rule":
            cause = value.state
            if value.origin == "auto" or value.state in ("sample", "proposed"):
                actor = "automatic"
        if row.kind == "word_fix" and not value.active:
            cause = "declined"
        if row.kind in self.handlers:
            cause, actor = self.handlers[row.kind](value, expected)
        self.remember(
            s,
            row.kind,
            row.id,
            action_value(row, value),
            cause,
            actor,
            [Ref.record(row)],
            for_chat(s, value.sources),
            expected or None,
            row.revision,
        )

    def describe(self, s, row, event):
        available = undo = False
        detail = "Evidence unavailable or changed."
        consent = self.kinds.get(event.target_kind)
        if event.target_kind == "claim":
            target = get_claim(s.db, s.user.id, s.scope, event.target)
            if (
                target
                and material(target) == event.stamp
                and verified(s, target)
                and target.status == "active"
                and target.valid_from <= s.instant
                and (target.valid_to is None or target.valid_to > s.instant)
            ):
                available = True
                detail = label(target)
                undo = event.cause in ("added", "approved", "automatic", "saved")
        elif consent:
            target = s.db.get(Row, (s.user.id, event.target))
            if (
                target
                and target.scope_id == s.scope
                and target.kind == event.target_kind
                and str(target.revision) == event.stamp
                and not target.quarantined
            ):
                try:
                    self.f.require(s.db, s.user, s.scope, consent)
                    value = s.open(target)
                    detail = getattr(
                        value,
                        "term",
                        getattr(
                            value,
                            "intended",
                            getattr(value, "text", event.target_kind.replace("_", " ")),
                        ),
                    )
                    available = True
                    undo = event.previous is None and event.cause not in (
                        "sample",
                        "proposed",
                        "declined",
                    )
                except ServiceError:
                    pass
        if event.cause == "repaired" and event.target_kind == "claim":
            hidden = s.find("memory_hidden", event.target)
            if hidden and not hidden.quarantined and hidden.id == event.reverses:
                info = s.open(hidden)
                if info.until > s.instant and info.fingerprint == event.stamp:
                    undo = True
                    detail = "A repair hid this fact. Review restoring it before recovery ends."
        if event.cause == "reversed" or event.target_kind.startswith("style_"):
            undo = False
        return MutationRow(
            id=row.id,
            at=row.created_at,
            cause=event.cause,
            actor=event.actor,
            target_kind=event.target_kind,
            target=event.target,
            chat=event.chat,
            available=available,
            reversible=undo,
            detail=detail,
            previous=event.previous,
            following=event.following,
        )

    def page(self, s, state, day=None, cid=None, offset=0):
        if cid:
            require(
                s.db.scalar(
                    select(Conversation.id).filter_by(id=cid, owner_id=s.user.id, scope_id=s.scope)
                ),
                404,
                "chat_not_found",
            )
        name = "UTC"
        if any(o.feature == "time_sense" and o.effective for o in state.features):
            clock = self.f.time.get(s.db, s.user, state.home_id)[2]
            if clock and clock.zone:
                name = clock.zone
        tz = zone(name)
        day = day or local(s.instant, tz).date()
        minimum = max(0, s.instant - 365 * DAY)
        q = s._rows("memory_change").where(
            Row.created_at.between(minimum, s.instant), Row.quarantined.is_(False)
        )
        if not cid:
            from datetime import datetime, time, timedelta

            require(1970 <= day.year <= 9998, 422, "day_range")
            start = datetime.combine(day, time.min, tzinfo=tz)
            q = q.where(
                Row.created_at >= int(start.timestamp() * 1000),
                Row.created_at < int((start + timedelta(days=1)).timestamp() * 1000),
            )
        q = q.order_by(Row.created_at.desc(), Row.id)
        data = []
        total = 0
        for row in s.db.scalars(q.execution_options(yield_per=256)):
            event = None
            if cid:
                event = protected_value(s.history, s.db, s.user, row)
                if event.chat != cid:
                    continue
            if offset <= total < offset + 40:
                data.append(
                    self.describe(s, row, event or protected_value(s.history, s.db, s.user, row))
                )
            total += 1
        return MutationPage(
            scope_id=s.scope,
            epoch=state.epoch,
            revision=state.revision,
            day=day,
            zone=name,
            offset=offset,
            items=data,
            total=total,
        )

    def reverse(self, s, state, identity, body, principal):
        binding = fingerprint(s.user, s.scope + "/change/" + identity, body)
        done = s.find("reversal", body.operation_id)
        if done:
            require(s.open(done).binding == binding)
            return ReversePlan(state="reversed", reason="Reversal already saved.")
        row = s.by_id(identity)
        require(
            row.kind == "memory_change"
            and not row.quarantined
            and 0 <= s.instant - row.created_at < 365 * DAY,
            404,
            "change_not_found",
        )
        event = protected_value(s.history, s.db, s.user, row)
        item = self.describe(s, row, event)
        require(item.reversible, 409, "change_no_longer_current")
        root = (("claim" if event.target_kind == "claim" else "record"), event.target)
        graph = dependent_rows(s.db, s.user, s.history, {root})
        counts = {}
        for child in graph:
            if child.kind != "record_link":
                counts[child.kind] = counts.get(child.kind, 0) + 1
        if event.target_kind == "claim":
            restoring = event.cause == "repaired"
            action = ForgetAction(**body.model_dump(), action="restore" if restoring else "forget")
            with recovery(s.db):
                reviewed = self.f.forget.review(
                    s, event.target, action, principal=principal, origin_change=identity
                )
            if not body.token:
                require(not reviewed.blockers, 409, "review_conflicts")
                return ReversePlan(
                    token=reviewed.token,
                    expires=reviewed.expires,
                    state="preview",
                    affects=counts,
                    reason=(
                        "Restore the following memory and its matching source. Earlier conflicting statements may both become visible again. "
                        + reviewed.label
                    )
                    if restoring
                    else "Hide this addition now and erase after 30 days if safe. The original conversation stays. A matching block prevents relearning. Restore in Recently forgotten.",
                )
            with recovery(s.db):
                target = get_claim(s.db, s.user.id, s.scope, event.target)
                self.claim(s.db, target, "reversed", reverses=row.id)
        else:
            target = s.by_id(event.target)
            value = s.open(target)
            expires = body.expires if body.token else s.instant + 300000
            require(expires and s.instant < expires <= s.instant + 300000)
            token = s.address(
                "reversal",
                [
                    identity,
                    body.expected_revision,
                    str(body.operation_id),
                    principal.digest,
                    expires,
                    target.id,
                    target.revision,
                    [(r.id, r.revision) for r in graph],
                ],
            )
            # Later explicit choices are a conflict, not permission to delete them.
            require(
                not any(r.kind not in ("memory_change", "record_link") for r in graph),
                409,
                "dependent_edit",
            )
            if not body.token:
                return ReversePlan(
                    token=token,
                    expires=expires,
                    state="preview",
                    affects=counts,
                    reason="Remove this unchanged addition from future use. Its original source and completed answers stay intact.",
                )
            require(str(body.token) == token)
            s.history.erase(s.db, s.user, [target, *graph])
            self.remember(
                s,
                event.target_kind,
                target.id,
                "removed",
                "reversed",
                "owner",
                value.sources,
                event.chat,
                target.revision,
                None,
                row.id,
            )
        s.save("reversal", Reversal(binding=binding), anchor=body.operation_id)
        return ReversePlan(state="reversed", reason="Undo saved.")


def change_routes(api, f, auth):
    @api.get("/v1/me/memory-changes", response_model=MutationPage)
    def changes(
        scope_id: UUID,
        day: date | None = None,
        conversation_id: UUID | None = None,
        offset: int = Query(0, ge=0),
        principal=auth,
    ):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "memory_changes")
            return f.changes.page(
                Records(f.history, db, user, sid),
                state,
                day,
                str(conversation_id) if conversation_id else None,
                offset,
            )

    @api.get("/v1/scopes/{scope_id}/changes/{identity}", response_model=MutationRow)
    def detail_change(scope_id: UUID, identity: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, "memory_changes")
            store = Records(f.history, db, user, sid)
            row = store.by_id(identity)
            require(
                row.kind == "memory_change"
                and not row.quarantined
                and 0 <= store.instant - row.created_at < 365 * DAY,
                404,
                "change_not_found",
            )
            return f.changes.describe(store, row, protected_value(f.history, db, user, row))

    @api.post("/v1/scopes/{scope_id}/changes/{identity}/reverse", response_model=ReversePlan)
    def reverse_change(scope_id: UUID, identity: UUID, body: ReverseAction, principal=auth):
        sid = str(scope_id)
        require(f.forget.publish, 503, "ledger_unavailable")
        with f.forget.publish:
            with f.locked(principal, sid) as (db, user):
                state = f.require(db, user, sid, "memory_changes", revision=body.expected_revision)
                require(body.epoch == state.epoch)
                response = f.changes.reverse(
                    Records(f.history, db, user, sid), state, str(identity), body, principal
                )
            if body.token:
                f.forget.write_floor()
            return response
