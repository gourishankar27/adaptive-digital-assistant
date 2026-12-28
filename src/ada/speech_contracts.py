"""Versioned memory-only audio exchange. No approval travels on this protocol."""

import base64
import hashlib
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from ada.evidence import validate_text
from ada.work_contracts import WorkInput

Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]


class Binding(WorkInput):
    version: Literal["ada-speech-v1"]
    device_id: UUID
    stream_id: UUID
    epoch: int = Field(strict=True, ge=0)


class OpenAudio(Binding):
    format: Literal["s16le"]
    rate: Literal[16000]
    channels: Literal[1]
    language: Literal["en-US"]

    @field_validator("rate", "channels", mode="before")
    @classmethod
    def integers(cls, v):
        if type(v) is not int:
            raise ValueError("integer required")
        return v


class AudioChunk(Binding):
    sequence: int = Field(ge=0, lt=1200, strict=True)
    pcm: str = Field(min_length=44, max_length=10668, repr=False)
    sha256: Digest = Field(repr=False)

    def decoded(self):
        return bytearray(base64.b64decode(self.pcm, validate=True))

    @model_validator(mode="after")
    def valid(self):
        data = self.decoded()
        try:
            if not (
                32 <= len(data) <= 8000
                and len(data) % 32 == 0
                and base64.b64encode(data).decode() == self.pcm
                and hashlib.sha256(data).hexdigest() == self.sha256
            ):
                raise ValueError("invalid audio")
        finally:
            data[:] = bytes(len(data))
        return self


class AudioEnd(Binding):
    count: int = Field(ge=1, le=1200, strict=True)


class AudioAck(Binding):
    next_sequence: int = Field(ge=0, le=1200, strict=True)
    state: Literal["open", "cancelled"]


class Interpretation(Binding):
    transcript_id: UUID
    engine: Literal["faster-whisper", "whisper-onnx"]
    artifact_sha256: Digest
    language: Literal["en-US"]
    origin: Literal["laptop_asr"]
    start_ms: Literal[0]
    end_ms: int = Field(ge=1, le=300000, strict=True)
    text: str = Field(min_length=1, max_length=4000, repr=False)
    trust: Literal["generated_interpretation"]
    review: Literal["required"]

    @field_validator("text")
    @classmethod
    def meaningful(cls, v):
        validate_text(v)
        if not v.strip():
            raise ValueError("no speech")
        return v
