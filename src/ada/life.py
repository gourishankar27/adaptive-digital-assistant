"""Scoped private views. No scheduling, notification or playback authority.

Only a written recap uses a model, after the owner's own tap on an open recap.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.private_history import LabelChoice, ObjectLookup, Observation
from ada.private_sources import Access, Consent, ReviewedSources
from ada.work_contracts import WorkInput


class Meeting(ObjectLookup):
    person_id: UUID | None = None


class MeetingCard(WorkInput):
    choices: list[LabelChoice] = []
    profile: Observation | None = None
    conversation: Observation | None = None
    commitments: list[Observation] = []
    notes_enabled: bool = False


class Life(ReviewedSources):
    version = "ada-life-v1"
    writer = capacity = None  # Set where a model may write a recap.
    warning = "Private reviews use only the sources you select. Turn off to stop viewing. Erasure is separate."

    def available(self, source):
        return self.settings.life_enabled and self.settings.private_history_enabled

    def enabled(self, db, u, scope, source):
        return self.notes.available(source) and self.notes.grant(db, u, scope, source)[2].enabled

    def meeting(self, owner, scope, p, q):
        with self.locked(owner, scope, p, "life") as (db, u, _):
            if not self.enabled(db, u, scope, "people"):
                raise ServiceError(409, "source_disabled")
            term = q.query.strip().casefold()
            choices = {
                x.record_id: x
                for x in self.notes.records(db, u, scope, "people", 256)
                if any(term in v.casefold() for v in [x.title, *x.aliases])
            }
            if q.person_id is None:
                return MeetingCard(
                    choices=[
                        LabelChoice(record_id=x.record_id, title=x.title, observed_at=x.observed_at)
                        for x in sorted(
                            choices.values(), key=lambda x: (x.title, x.observed_at, x.record_id)
                        )
                    ]
                )
            if q.person_id not in choices:
                raise ServiceError(404, "history_not_found")
            card = MeetingCard(
                profile=choices[q.person_id], notes_enabled=self.enabled(db, u, scope, "notes")
            )
            if card.notes_enabled:
                notes = sorted(
                    (
                        x
                        for x in self.notes.records(db, u, scope, "notes", 512)
                        if x.subject_ids == [q.person_id] and x.meeting_event
                    ),
                    key=lambda x: (x.observed_at, x.record_id),
                    reverse=True,
                )
                done = {key for x in notes if x.meeting_event == "resolved" for key in x.parent_ids}
                card.conversation = next(
                    (x for x in notes if x.meeting_event == "conversation"), None
                )
                card.commitments = [
                    x for x in notes if x.meeting_event == "open" and x.record_id not in done
                ]
                if len(card.commitments) > 24:
                    raise ServiceError(409, "history_limit")
            return card


def life_router(service, current_user, errors):
    router = APIRouter(
        tags=["life"],
        prefix="/v1/scopes/{scope_id}/life",
        responses=errors(401, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        def invoke(method, *args):
            try:
                return method(owner, str(scope_id), request.scope["ada.principal"], *args)
            except (SQLAlchemyError, OSError):
                raise ServiceError(503, "history_unavailable") from None

        return invoke

    run = Annotated[object, Depends(context)]

    @router.get("/access", response_model=Access)
    def life_access(call: run):
        return call(service.access, "life")

    @router.put("/access", response_model=Access)
    def life_consent(body: Consent, call: run):
        if body.retention_days is not None:
            raise ServiceError(422, "life_invalid")
        return call(service.access, "life", body)

    @router.post("/meeting", response_model=MeetingCard)
    def meeting(body: Meeting, call: run):
        return call(service.meeting, body)

    from ada.life_search import LifePage, LifeQuery, search

    @router.post("/search", response_model=LifePage)
    def life_search(body: LifeQuery, call: run):
        return call(search, service, body)

    from ada.recap import (
        Change,
        Export,
        Report,
        Save,
        Saved,
        Selection,
        Tap,
        export,
        recap,
        reports,
    )

    @router.post("/recap", response_model=Report)
    def draft_report(body: Selection, call: run):
        return call(recap, service, body)

    from ada.recap_writer import WriteRecap, WrittenRecap, write

    @router.post("/recap/write", response_model=WrittenRecap)
    def write_recap(body: WriteRecap, call: run):
        return call(write, service, body)

    @router.post("/reports", response_model=Report)
    def save_report(body: Save, call: run):
        return call(reports, service, body)

    @router.get("/reports", response_model=Saved)
    def list_reports(call: run):
        return call(reports, service)

    @router.get("/reports/{record_id}", response_model=Report)
    def get_report(record_id: UUID, call: run):
        return call(reports, service, record_id)

    @router.post("/export-preview", response_model=Export)
    def preview_life_export(body: Change, call: run):
        return call(export, service, body)

    @router.post("/export", response_model=Export)
    def confirm_life_export(body: Tap, call: run):
        return call(export, service, body)

    from ada.trials import Comparison, Pattern, Trial, Trials, TrialWrite, compare, trials

    @router.post("/pattern", response_model=Pattern)
    def life_pattern(body: Comparison, call: run):
        return call(compare, service, body)

    @router.get("/trials", response_model=Trials)
    def life_trials(call: run):
        return call(trials, service)

    @router.post("/trials", response_model=Trial)
    def life_trial(body: TrialWrite, call: run):
        return call(trials, service, body)

    return router
