"""Non-mutating activity probes and recorded causes. No reconstructed explanations."""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import require
from ada.history_models import HistoryRecord
from ada.models import Conversation, Request
from ada.records import Outcome, Records, protected_value


class Activity(BaseModel):
    epoch: int
    revision: int
    kind: str | None
    remaining_ms: int


class Reason(BaseModel):
    id: UUID
    state: Outcome
    checks: list[str]
    assessment: str | None


CAUSES = {
    "completed_turn": "The answer had finished and the turn passed the eligibility checks.",
    "policy_change": "The source or permission changed before delivery.",
    "owner_feedback": "A response to the offer was recorded.",
    "model": "The generation step returned or reached its limit.",
    "quiet_window": "A background window was available.",
}
STATES = {
    "eligible": "The turn was eligible. Display had not been approved.",
    "skipped": "A rule excluded this option.",
    "authorized": "A single display was authorized. This does not prove that it appeared.",
    "rendered": "A visible view acknowledged presentation.",
    "abstained": "The model declined to add anything.",
    "invalid": "The result did not pass validation.",
    "timeout": "The time budget ran out.",
    "invalidated": "The pending option was discarded.",
    "acknowledged": "A response was received.",
    "corrected": "The interpretation was challenged.",
    "revoked": "Permission was withdrawn.",
}


def activity_routes(api, f, auth):
    @api.get("/v1/me/activity", response_model=Activity)
    def activity(scope_id: UUID, principal=auth):
        scope = str(scope_id)
        with f.locked(principal, scope) as (db, user):
            state = f.require(db, user, scope, "status")
            try:
                current = f.idle.live(db, user, scope, state)
            except ServiceError:
                current = None
            kind, remaining = current or (None, 0)
            return Activity(
                epoch=state.epoch, revision=state.revision, kind=kind, remaining_ms=remaining
            )

    def reason(principal, scope, key, turn):
        with f.locked(principal, scope) as (db, user):
            f.require(db, user, scope, "status")
            require(f.initiative.enabled(db, user, scope), 404, "decision_unavailable")
            records = Records(f.history, db, user, scope)
            if turn:
                request = db.scalar(
                    select(Request)
                    .join(Conversation, Conversation.id == Request.conversation_id)
                    .where(
                        Request.owner_id == user.id,
                        Request.id == key,
                        Request.status == "completed",
                        Conversation.owner_id == user.id,
                        Conversation.scope_id == scope,
                    )
                )
                require(request, 404, "decision_unavailable")
                ids = []
                for link in db.scalars(
                    records._rows("record_link").filter_by(group_id=key).limit(256)
                ):
                    if not link.quarantined:
                        edge = protected_value(f.history, db, user, link)
                        if edge.source.kind == "request" and edge.source.id == key:
                            ids.append(edge.child)
                row = db.scalar(
                    records._rows("decision")
                    .where(HistoryRecord.id.in_(ids))
                    .order_by(HistoryRecord.created_at.desc(), HistoryRecord.id.desc())
                    .limit(1)
                )
            else:
                row = records.by_id(key)
            require(row and row.kind == "decision", 404, "decision_unavailable")
            try:
                value = records.open(row)
            except ServiceError:
                raise ServiceError(404, "decision_unavailable") from None
            cause = (
                "The server had already authorized one display."
                if value.outcome == "rendered"
                else CAUSES[value.cause]
            )
            return Reason(
                id=row.id,
                state=value.outcome,
                checks=[cause, STATES[value.outcome]],
                assessment=value.explanation,
            )

    @api.get("/v1/requests/{request_id}/why-now", response_model=Reason)
    def why_now(request_id: UUID, scope_id: UUID, principal=auth):
        return reason(principal, str(scope_id), str(request_id), True)

    @api.get("/v1/me/offers/{offer_id}/why", response_model=Reason)
    def why(offer_id: UUID, scope_id: UUID, principal=auth):
        return reason(principal, str(scope_id), str(offer_id), False)
