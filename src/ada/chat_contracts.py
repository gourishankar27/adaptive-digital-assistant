"""Native clients must recognise the capability before opening a protected thread."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class LibraryOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class GroupInfo(LibraryOutput):
    id: UUID
    name: str
    revision: int
    shared: bool
    scope_id: UUID | None


class RemovedGroup(LibraryOutput):
    id: UUID
    removed: Literal[True]


class FiledChat(LibraryOutput):
    id: UUID
    scope_id: UUID
    revision: int


class NewChat(FiledChat):
    mode: Literal["normal", "private"]


class LibraryChat(NewChat):
    title: str
    space: str
    group_id: UUID | None
    activity: int


class LibraryFeatures(LibraryOutput):
    groups: bool
    private: bool
    incognito: bool
    selection: bool
    preview: bool
    confirm: bool
    sync: bool


class LibraryPage(LibraryOutput):
    protocol: Literal[1]
    provider: str
    groups: list[GroupInfo]
    items: list[LibraryChat]
    total: int
    cursor: int | None
    capabilities: LibraryFeatures


class PrivatePair(LibraryOutput):
    user: str
    assistant: str


class PrivateTranscript(LibraryOutput):
    id: UUID
    revision: int
    history: list[PrivatePair]


class TemporaryReply(LibraryOutput):
    answer: str


class PrivateReply(TemporaryReply):
    revision: int


class PreservedQuote(LibraryOutput):
    quote: str
    at: int
    speaker: str
    whole: bool
    overlap: bool


class MemoryChoice(LibraryOutput):
    id: UUID
    value: str
    keep: bool
    quotes: list[PreservedQuote]


class RetainedMemory(LibraryOutput):
    id: UUID
    value: str
    at: int
    label: str


class LinkedReply(LibraryOutput):
    id: UUID
    conversation_id: UUID
    title: str
    at: int


class ChatLabel(LibraryOutput):
    id: UUID
    title: str
    mode: str


class DetachedWork(LibraryOutput):
    id: UUID
    description: str
    reminder: bool


class ReviewedSpace(LibraryOutput):
    id: UUID
    name: str
    kind: str


class ReviewedDocument(LibraryOutput):
    source_id: UUID
    filename: str
    version: int


class ChatReview(LibraryOutput):
    space: ReviewedSpace | None = None
    document_versions: list[ReviewedDocument] = []
    operation_id: UUID
    token: UUID
    expires: int
    ids: list[UUID]
    conversations: list[ChatLabel]
    work: list[DetachedWork]
    memories: list[MemoryChoice]
    affected: list[LinkedReply]
    blockers: list[str]
    counts: dict[str, int]
    private_turns: int
    renamed_spaces: int
    requests: list[UUID]


class SyncAck(LibraryOutput):
    sequence: int


class ChatReceipt(SyncAck):
    spaces: list[UUID] = []
    documents: list[UUID] = []
    operation_id: UUID
    ids: list[UUID]
    requests: list[UUID]
    state: Literal["server_removed"]
    pending: Literal["device_sync"]


class ChatChanges(LibraryOutput):
    owner: UUID
    changes: list[ChatReceipt]
