"""Explicit coaching preferences. No work writes and no owner or role in input."""

from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from ada.evidence import validate_text
from ada.memory import Timestamp
from ada.schedule_time import zone
from ada.work_contracts import WorkInput

VERSION = "goal_coaching_v1"
Tactic = Literal["step", "question", "timing", "rehearse", "encourage"]
CLOCK = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class Boundaries(WorkInput):
    tactics: list[Tactic] = Field(min_length=1, max_length=5)
    timezone: str = Field(min_length=1, max_length=80)
    start: str = Field(pattern=CLOCK)
    end: str = Field(pattern=CLOCK)
    avoid: list[str] = Field(default_factory=list, max_length=12)
    tone: Literal["supportive", "direct"] = "supportive"
    direct_consent: StrictBool = False

    @model_validator(mode="after")
    def agreed(self):
        zone(self.timezone)
        if (
            len(set(self.tactics)) != len(self.tactics)
            or self.start >= self.end
            or (self.tone == "direct") != self.direct_consent
        ):
            raise ValueError("Check hours, tactics and direct tone permission")
        for topic in self.avoid:
            validate_text(topic)
            if not 1 <= len(topic.strip()) <= 80 or topic != topic.strip():
                raise ValueError("Invalid excluded topic")
        return self


class BoundOperation(WorkInput):
    operation_id: UUID
    scope_id: UUID
    expected_epoch: int = Field(ge=0, strict=True)
    expected_sequence: int = Field(ge=0, strict=True)
    expected_revision: int = Field(ge=0, strict=True)
    expected_work_revision: int = Field(ge=1, strict=True)


class Agreement(BoundOperation):
    action: Literal["enroll", "update", "pause", "not_today", "stop", "resume"]
    review: Literal["confirm"]
    non_sensitive: StrictBool = False
    settings: Boundaries | None = None

    @model_validator(mode="after")
    def explicit(self):
        review = self.action in {"update", "enroll"}
        if review != (self.settings is not None) or (review and not self.non_sensitive):
            raise ValueError("Review non-sensitive goal and boundaries")
        return self


class Detail(WorkInput):
    version: Literal["goal_coaching_v1"] = VERSION
    item_id: UUID
    scope_id: UUID
    epoch: Timestamp
    sequence: Timestamp
    work_revision: int
    revision: int
    state: Literal["off", "active", "paused", "held"]
    settings: Boundaries | None
    hold_until: Timestamp | None
    reason: str
    last_operation: UUID | None = None
    last_tactic: Tactic | None = None
    feedback: str | None = None
    feedback_id: UUID | None = None
    counts: dict[str, int] = Field(default_factory=dict)
