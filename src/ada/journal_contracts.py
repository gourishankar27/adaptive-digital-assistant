"""No paths from clients. File identifiers and operations have separate identities."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, SecretStr, StrictBool, model_validator

from ada.evidence import validate_text
from ada.private_sources import SourceWrite
from ada.work_contracts import WorkInput

VERSION = "ada-journal-v1"
Label = Literal["typed", "reviewed_dictation", "edited"]
Action = Literal["create", "edit", "delete", "export"]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Text = Annotated[str, Field(min_length=1, max_length=16000), AfterValidator(validate_text)]


class Draft(WorkInput):
    day: date
    text: Text


class Cleaned(Draft):
    diff: str


class Search(WorkInput):
    query: str = Field(default="", max_length=160)
    start: date | None = None
    end: date | None = None
    offset: int = Field(default=0, ge=0, strict=True)


class EntryHeader(WorkInput):
    entry_id: UUID
    filename: str
    day: date
    revision: Digest
    label: Label
    reviewed: bool


class Entry(EntryHeader):
    text: Text


class Page(WorkInput):
    items: list[EntryHeader]
    invalid: int
    more: bool


class Change(SourceWrite):
    action: Action
    entry_id: UUID | None = None
    expected_hash: Digest | None = None
    day: date | None = None
    text: Text | None = None
    label: Label = "typed"
    selection: list[UUID] = Field(default_factory=list, max_length=64)
    protected: StrictBool = False

    @model_validator(mode="after")
    def shape(self):
        writing = self.action in ("create", "edit")
        export = self.action == "export"
        if (
            writing != (self.day is not None)
            or writing != (self.text is not None)
            or (writing and not self.text.strip())
            or (self.action in ("edit", "delete")) != (self.expected_hash is not None)
            or export != (self.entry_id is None)
            or export != bool(self.selection)
            or len(set(self.selection)) != len(self.selection)
            or self.entry_id == self.operation_id
            or self.protected
            and not export
        ):
            raise ValueError("Invalid journal action")
        return self


class Review(WorkInput):
    operation_id: UUID
    destination: str
    content: str
    files: list[EntryHeader]
    overwrite: bool
    warning: str
    conflict: bool
    diff: str
    issued_at: int
    preview_hash: Digest


class Confirm(WorkInput):
    change: Change
    issued_at: int = Field(ge=0, strict=True)
    preview_hash: Digest
    review: Literal["confirm"]
    passphrase: SecretStr | None = Field(default=None, min_length=16, max_length=256, repr=False)

    @model_validator(mode="after")
    def check_package(self):
        if self.change.protected != (self.passphrase is not None):
            raise ValueError("Check transport protection")
        return self


class Receipt(WorkInput):
    operation_id: UUID
    action: Action
    entry_id: UUID | None = None
    state: Literal["pending", "completed", "cancelled"]
    filename: str
    revision: Digest | None = None


class Interrupted(WorkInput):
    operation_id: UUID
    filename: str
    destination: str
    action: Action
    description: str
    issued_at: int
    preview_hash: Digest
    blocked: bool = False


class Repair(WorkInput):
    operation_id: UUID
    issued_at: int = Field(ge=0, strict=True)
    preview_hash: Digest
    review: Literal["confirm"]
