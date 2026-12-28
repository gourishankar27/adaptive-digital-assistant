"""Authenticated operations. No filesystem paths, search text or credentials in URLs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.host_security import HostError
from ada.journal_contracts import (
    Change,
    Cleaned,
    Confirm,
    Draft,
    Entry,
    Interrupted,
    Page,
    Receipt,
    Repair,
    Review,
    Search,
)
from ada.private_sources import Access, Consent


def journal_router(service, current_user, errors):
    router = APIRouter(
        tags=["personal-journal"],
        prefix="/v1/scopes/{scope_id}/journal",
        responses=errors(401, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        def invoke(method, *args):
            try:
                return method(owner, str(scope_id), request.scope["ada.principal"], *args)
            except (SQLAlchemyError, OSError, HostError):
                raise ServiceError(503, "journal_storage_unavailable") from None

        return invoke

    run = Annotated[object, Depends(context)]

    @router.get("/access", response_model=Access)
    def journal_access(call: run):
        return call(service.access, "journal")

    @router.put("/access", response_model=Access)
    def journal_consent(body: Consent, call: run):
        return call(service.access, "journal", body)

    @router.post("/draft", response_model=Cleaned)
    def draft_journal(body: Draft, call: run):
        return call(service.read, "draft", body)

    @router.post("/search", response_model=Page)
    def search_journal(body: Search, call: run):
        return call(service.read, "search", body)

    @router.get("/entries/{entry_id}", response_model=Entry)
    def journal_entry(entry_id: UUID, call: run):
        return call(service.read, "entry", entry_id)

    @router.post("/preview", response_model=Review)
    def preview_journal(body: Change, call: run):
        return call(service.read, "preview", body)

    @router.post("/confirm", response_model=Receipt)
    def confirm_journal(body: Confirm, call: run):
        return call(service.confirm, body)

    @router.get("/receipts/{operation_id}", response_model=Receipt)
    def journal_receipt(operation_id: UUID, call: run):
        return call(service.receipt, str(operation_id))

    @router.get("/pending", response_model=list[Interrupted])
    def pending_journal(call: run):
        return call(service.pending)

    @router.post("/recover", response_model=Receipt)
    def recover_journal(body: Repair, call: run):
        return call(service.recover, body)

    return router
