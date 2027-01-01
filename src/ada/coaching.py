"""Coaching is a separate opt-in. The authoritative work row is never edited here."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select

from ada.coach_feedback import describe, feedback
from ada.coach_steps import SuggestedSteps, SuggestSteps, suggest
from ada.coaching_contracts import (
    VERSION,
    Agreement,
    BoundOperation,
    Companion,
    CompanionInput,
    ConfirmPurge,
    Detail,
    Feedback,
    PurgePlan,
)
from ada.companion import companion
from ada.errors import ServiceError
from ada.history import History
from ada.history_models import HistoryErasure, HistoryRecord
from ada.models import now_ms
from ada.proposals import fingerprint
from ada.schedule_time import zone
from ada.work_api import invoke


def local(instant, tz):
    return datetime.fromtimestamp(instant / 1000, UTC).astimezone(zone(tz))


def tomorrow(instant, tz):
    here = local(instant, tz)
    midnight = datetime.combine(here.date() + timedelta(days=1), datetime.min.time(), here.tzinfo)
    # A skipped midnight or a repeated midnight must not shorten the hold.
    return int(max(midnight.replace(fold=f).timestamp() for f in (0, 1)) * 1000)


class Coach:
    def __init__(self, work, settings):
        self.work, self.settings, self.history, self.clock = work, settings, History(), now_ms
        self.sessions = work.sessions
        self.writer = self.capacity = None
        self.initiative = None

    def _owner(self, db, owner, principal):
        user = self.work.scheduler._owner(db, owner, principal)
        if not self.settings.coaching_enabled:
            raise ServiceError(409, "coaching_unavailable")
        return user

    @staticmethod
    def sequence(db, user):
        return (
            db.scalar(
                select(func.max(HistoryErasure.sequence)).where(HistoryErasure.owner_id == user.id)
            )
            or 0
        )

    def _agreement(self, db, user, item):
        record = db.scalar(
            select(HistoryRecord)
            .where(
                HistoryRecord.owner_id == user.id,
                HistoryRecord.scope_id == item.scope_id,
                HistoryRecord.kind == "coach_policy",
                HistoryRecord.anchor == item.id,
            )
            .with_for_update()
        )
        return record, self.history.read(db, user, item.scope_id, record) if record else None

    @staticmethod
    def eligible_item(item):
        return (
            item.kind == "goal"
            and item.status == "planned"
            and item.provenance == "owner_created"
            and not item.fields.get("origin_request_id")
            and not item.fields.get("pins")
        )

    def _reason(self, item, row, data, at):
        if not row:
            return "off", "not_enrolled"
        if row.quarantined:
            return "paused", "restored_review"
        if data["work_revision"] != item.revision:
            return "paused", "goal_changed"
        if not self.eligible_item(item):
            return "paused", "goal_inactive"
        if data["state"] != "active":
            return data["state"], data["state"]
        if (data["hold_until"] or 0) > at:
            return "held", "not_today"
        settings = data["settings"]
        wall = local(at, settings["timezone"]).strftime("%H:%M")
        if not settings["start"] <= wall < settings["end"]:
            return "active", "outside_hours"
        return "active", "waiting_for_opening"

    def _detail(self, db, user, item, row, data):
        state, reason = self._reason(item, row, data, self.clock())
        detail = Detail(
            item_id=item.id,
            scope_id=item.scope_id,
            epoch=user.data_epoch,
            sequence=self.sequence(db, user),
            work_revision=item.revision,
            revision=row.revision if row else 0,
            state=state,
            reason=reason,
            last_operation=data.get("last_operation") if row else None,
            settings=data["settings"] if row else None,
            hold_until=data["hold_until"] if state == "held" else None,
        )

        return describe(self, db, user, row, item, detail)

    def get(self, owner, key, principal):
        with self.sessions.begin() as db:
            user = self._owner(db, owner, principal)
            item = self.work._item(db, owner, key)
            row, data = self._agreement(db, user, item)
            return self._detail(db, user, item, row, data)

    def _check(self, db, user, item, body):
        if str(body.scope_id) != item.scope_id:
            raise ServiceError(404, "work_item_not_found")
        if body.expected_epoch != user.data_epoch:
            raise ServiceError(410, "work_item_epoch_changed")
        if body.expected_work_revision != item.revision:
            raise ServiceError(409, "work_revision_changed")
        if body.expected_sequence != self.sequence(db, user):
            raise ServiceError(409, "coaching_revision_changed")

    def purge(self, owner, key, body, principal):
        confirm = isinstance(body, ConfirmPurge)
        op = body.preview.operation if confirm else body
        with self.sessions.begin() as db:
            user = self._owner(db, owner, principal)
            item = self.work._item(db, owner, key)
            self._check(db, user, item, op)
            row, _ = self._agreement(db, user, item)
            if not row:
                raise ServiceError(404, "coaching_not_found")
            if row.revision != op.expected_revision:
                raise ServiceError(409, "coaching_revision_changed")
            marker = owner, str(op.operation_id)
            if db.get(HistoryRecord, marker) or db.get(HistoryErasure, marker):
                raise ServiceError(409, "coaching_operation_reused")
            records = list(
                db.scalars(
                    select(HistoryRecord)
                    .where(HistoryRecord.owner_id == owner, HistoryRecord.group_id == row.id)
                    .order_by(HistoryRecord.id)
                    .with_for_update()
                )
            )
            inventory = []
            for record in records:
                if record.kind not in {
                    "coach_policy",
                    "coach_offer",
                    "coach_receipt",
                    "coach_present",
                    "coach_feedback",
                }:
                    raise ServiceError(409, "coaching_preview_changed")
                self.history.read(db, user, item.scope_id, record)
                inventory.append((record.id, record.revision, sha256(record.sealed).hexdigest()))
            now = self.clock()
            issued = body.preview.issued_at if confirm else now
            digest = fingerprint(
                {
                    "purpose": "coach_purge_v1",
                    "owner": owner,
                    "item": key,
                    "issued": issued,
                    "operation": op.model_dump(mode="json"),
                    "inventory": inventory,
                }
            )
            plan = PurgePlan(
                item_id=key,
                operation=op,
                affected=len(records),
                issued_at=issued,
                preview_hash=digest,
            )
            if not confirm:
                return plan
            if body.preview != plan or not 0 <= now - issued <= 120000:
                raise ServiceError(409, "coaching_preview_changed")
            self.history.erase(db, user, records)
            db.add(
                HistoryErasure(
                    owner_id=owner,
                    id=marker[1],
                    sequence=op.expected_sequence + len(records) + 1,
                    deleted_at=now,
                )
            )
            db.flush()
            return self._detail(db, user, item, None, None)

    def _old(self, db, user, item, body):
        key = str(body.operation_id)
        binding = fingerprint(
            {"protocol": VERSION, "item": item.id, "body": body.model_dump(mode="json")}
        )
        record = db.get(HistoryRecord, (user.id, key))
        if record:
            if record.kind != "coach_receipt" or record.scope_id != item.scope_id:
                raise ServiceError(409, "coaching_operation_reused")
            previous = self.history.read(db, user, item.scope_id, record)
            if record.quarantined or previous["binding"] != binding:
                raise ServiceError(409, "coaching_operation_reused")
            return binding, previous
        return binding, None

    def _receipt(self, db, user, item, body, row, binding):
        self.history.add(
            db,
            user,
            item.scope_id,
            str(body.operation_id),
            "coach_receipt",
            {"binding": binding, "revision": row.revision},
            group=row.group_id,
            at=self.clock(),
        )

    def put(self, owner, key, body, principal):
        with self.sessions.begin() as db:
            user = self._owner(db, owner, principal)
            item = self.work._item(db, owner, key)
            self._check(db, user, item, body)
            row, data = self._agreement(db, user, item)
            binding, old = self._old(db, user, item, body)
            if old:
                if not row or row.revision != old["revision"]:
                    raise ServiceError(409, "coaching_revision_changed")
                return self._detail(db, user, item, row, data)
            if body.expected_revision != (row.revision if row else 0):
                raise ServiceError(409, "coaching_revision_changed")
            if (body.action == "enroll") != (row is None):
                raise ServiceError(409, "coaching_revision_changed")
            at = self.clock()
            if body.settings or body.action == "resume":
                # The owner lock serializes enrollment and resume across devices.
                others = db.scalars(
                    select(HistoryRecord).where(
                        HistoryRecord.owner_id == user.id,
                        HistoryRecord.scope_id == item.scope_id,
                        HistoryRecord.kind == "coach_policy",
                        HistoryRecord.anchor != item.id,
                        HistoryRecord.quarantined.is_(False),
                    )
                )
                for other in others:
                    if self.history.read(db, user, item.scope_id, other)["state"] == "active":
                        raise ServiceError(409, "coaching_unavailable")
            if body.settings:
                if not self.eligible_item(item):
                    raise ServiceError(409, "coaching_unavailable")
                data = {
                    "work_revision": item.revision,
                    "settings": body.settings.model_dump(mode="json"),
                    "state": "active",
                    "last_operation": str(body.operation_id),
                    "hold_until": data.get("hold_until") if data else None,
                    "agreed_at": at,
                }
                if row:
                    self.history.replace(db, user, item.scope_id, row, data, reconfirm=True)
                else:
                    row = self.history.add(
                        db,
                        user,
                        item.scope_id,
                        str(uuid4()),
                        "coach_policy",
                        data,
                        anchor=item.id,
                        at=at,
                    )
            else:
                data["last_operation"] = str(body.operation_id)
                if body.action == "resume":
                    if data["work_revision"] != item.revision or not self.eligible_item(item):
                        raise ServiceError(409, "work_revision_changed")
                    data.update(state="active", hold_until=None, agreed_at=at)
                elif body.action == "not_today":
                    data["hold_until"] = max(
                        data["hold_until"] or 0, tomorrow(at, data["settings"]["timezone"])
                    )
                else:
                    data["state"] = "paused" if body.action == "pause" else "off"
                self.history.replace(db, user, item.scope_id, row, data)
            self._receipt(db, user, item, body, row, binding)
            return self._detail(db, user, item, row, data)


def coaching_router(service, current_user, errors):
    router = APIRouter(tags=["goal-coaching"])
    principal = Annotated[str, Depends(current_user)]
    failures = errors(401, 404, 409, 410, 413, 422, 503)
    path = "/v1/work/{item_id}/coaching"

    @router.get(path, response_model=Detail, responses=failures)
    def detail(item_id: UUID, request: Request, owner: principal):
        return invoke(service.get, owner, str(item_id), request.scope["ada.principal"])

    @router.put(path, response_model=Detail, responses=failures)
    def agreement(item_id: UUID, body: Agreement, request: Request, owner: principal):
        return invoke(service.put, owner, str(item_id), body, request.scope["ada.principal"])

    @router.post("/v1/requests/{request_id}/coaching", response_model=Companion, responses=failures)
    def closing_line(request_id: UUID, body: CompanionInput, request: Request, owner: principal):
        return invoke(
            companion, service, owner, str(request_id), body, request.scope["ada.principal"]
        )

    @router.post(path + "/events", response_model=Detail, responses=failures)
    def report(item_id: UUID, body: Feedback, request: Request, owner: principal):
        return invoke(feedback, service, owner, str(item_id), body, request.scope["ada.principal"])

    @router.post(path + "/steps", response_model=SuggestedSteps, responses=failures)
    def first_steps(item_id: UUID, body: SuggestSteps, request: Request, owner: principal):
        return invoke(suggest, service, owner, str(item_id), body, request.scope["ada.principal"])

    @router.post(path + "/purge-preview", response_model=PurgePlan, responses=failures)
    def purge_preview(item_id: UUID, body: BoundOperation, request: Request, owner: principal):
        return invoke(service.purge, owner, str(item_id), body, request.scope["ada.principal"])

    @router.post(path + "/purge", response_model=Detail, responses=failures)
    def purge_goal_coaching(item_id: UUID, body: ConfirmPurge, request: Request, owner: principal):
        return invoke(service.purge, owner, str(item_id), body, request.scope["ada.principal"])

    return router
