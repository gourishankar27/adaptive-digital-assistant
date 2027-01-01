"""Reduce an explicit recording description to literal search facets. No device access."""

import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ada.feature_generation import Input
from ada.features import FeatureWrite, require


class Description(FeatureWrite):
    request: str = Field(min_length=1, max_length=240, pattern=r"^[^\r\n]+$")


Facet = Annotated[str, Field(max_length=120)]


class RecordingChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: Facet
    artist: Facet
    album: Facet
    kind: Literal["recording", "playlist", "album", "any"]
    version: Facet
    mood: Facet
    shuffle: bool


def faithful(choice, data):
    text = data.evidence["request"].casefold()
    for value in (choice.title, choice.artist, choice.album, choice.version, choice.mood):
        term = value.casefold().strip()
        if value and (
            not term
            or not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text)
            or re.search(r"\bby$", term)
            or any(c in term for c in ":/\\\n")
        ):
            return False
    return (not choice.shuffle or "shuffle" in text) and (
        choice.kind in ("any", "recording") or choice.kind in text
    )


def music_routes(api, f, auth):
    @api.post("/v1/scopes/{scope_id}/recording-choice", response_model=RecordingChoice)
    def recording_choice(scope_id: UUID, body: Description, principal=auth):
        sid = str(scope_id)

        def prepare(db, u):
            require(u.data_epoch == body.epoch)
            return Input(
                "Parse only the recording description. Copy literal consecutive words into each field or leave it empty. Keep artist, title, edition, mood and album separate. No URLs. Only set shuffle when requested.",
                {"request": body.request},
                version="recording/v1",
            )

        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, "music", revision=body.expected_revision)
            prepare(db, user)

        return f.generation.run(
            principal,
            sid,
            "music",
            body.expected_revision,
            "recording-parse",
            RecordingChoice,
            prepare,
            lambda db, u, result: result,
            validate=faithful,
            timeout=6,
        )
