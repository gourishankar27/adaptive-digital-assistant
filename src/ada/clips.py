"""Deliberately recorded short audio. Never conversation capture, training or transcription."""

import base64
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4, uuid5

from pydantic import Field, StrictBool
from sqlalchemy import select

from ada.history_models import HistoryRecord
from ada.personal import Reviewed, changed, invalid
from ada.private_sources import check_revision
from ada.work_contracts import WorkInput

DAY = 86400000


class ClipAction(Reviewed):
    action: Literal["save", "play", "erase"]
    foreground: StrictBool
    unlocked: StrictBool
    alone: StrictBool
    safe_route: StrictBool
    os_checked: StrictBool
    due_at: int | None = Field(None, strict=True, ge=0)
    pcm: str | None = Field(None, max_length=85336, repr=False)
    digest: str | None = Field(None, pattern="^[0-9a-f]{64}$", repr=False)


class ClipInfo(WorkInput):
    record_id: UUID
    revision: int
    created_at: int
    due_at: int
    duration_ms: int = 2000
    quarantined: bool


class ClipPage(WorkInput):
    items: list[ClipInfo]
    pcm: str | None = Field(None, repr=False)
    digest: str | None = Field(None, repr=False)
    playing: UUID | None = None


def validate(pcm, digest):
    if not pcm or not digest:
        invalid()
    try:
        raw = base64.b64decode(pcm, validate=True)
    except ValueError:
        invalid()
    if (
        len(raw) != 64000
        or base64.b64encode(raw).decode() != pcm
        or sha256(raw).hexdigest() != digest
    ):
        invalid()
    active = 0
    for i in range(0, len(raw), 2):
        val = abs(int.from_bytes(raw[i : i + 2], "little", signed=True))
        if val >= 32000:
            invalid()
        active += val > 350
    if active < 4000:
        invalid()


def records(service, db, user, scope, now):
    rows = db.scalars(
        select(HistoryRecord)
        .filter_by(owner_id=user.id, scope_id=scope, epoch=user.data_epoch, kind="future_clip")
        .where(HistoryRecord.created_at <= now)
        .order_by(HistoryRecord.created_at.desc())
        .limit(33)
    )
    return list(service.history.read_many(db, user, scope, rows))


def reminders(service, db, user, scope, now):
    if not service.available("clips") or not service.grant(db, user, scope, "clips")[2].enabled:
        return {}
    return {
        r.id: d["due"]
        for r, d in records(service, db, user, scope, now)
        if not r.quarantined and now - DAY < d["due"] <= now
    }


def clips(owner, scope, p, s, b=None):
    o = s.outreach
    with o.lock, s.locked(owner, scope, p, "clips") as (db, user, a):
        now = s.clock()
        entries = records(s, db, user, scope, now)
        output = ClipPage(items=[])
        if b:
            check_revision(a, b)
            if not (b.foreground and b.unlocked and b.alone and b.os_checked):
                invalid()
            if b.action == "save":
                if (
                    b.record_id
                    or b.revision
                    or not b.due_at
                    or not now < b.due_at <= now + 366 * DAY
                ):
                    invalid()
                if len(entries) >= 32:
                    changed()
                validate(b.pcm, b.digest)
                rid = str(uuid4())
                s.receipt(db, user, scope, b, "clips", rid)
                data = dict(pcm=b.pcm, digest=b.digest, due=b.due_at, format="pcm16/16000/mono")
                row = s.history.add(db, user, scope, rid, "future_clip", data, at=now)
                entries.insert(0, (row, data))
            else:
                if any(x is not None for x in (b.pcm, b.digest, b.due_at)):
                    invalid()
                pair = next((e for e in entries if e[0].id == str(b.record_id)), None)
                if not pair or pair[0].revision != b.revision:
                    changed()
                row, data = pair
                s.receipt(db, user, scope, b, "clips", row.id)
                if b.action == "erase":
                    key = str(uuid5(UUID(scope), f"outreach:{user.data_epoch}:future:{row.id}"))
                    invitation = db.get(HistoryRecord, (owner, key))
                    if invitation and (
                        invitation.kind != "outreach_item" or invitation.scope_id != scope
                    ):
                        changed()
                    s.remove(db, user, [row] + ([invitation] if invitation else []))
                    entries.remove(pair)
                else:
                    if not b.safe_route:
                        invalid()
                    if (
                        row.quarantined
                        or s.settings.speaker_check
                        or any(
                            key[0] == owner and at <= now < at + 15000 and not presence.private
                            for key, (at, presence) in o.live.items()
                        )
                    ):
                        changed()
                    validate(data["pcm"], data["digest"])
                    output.pcm = data["pcm"]
                    output.digest = data["digest"]
                    output.playing = UUID(row.id)
        output.items = [
            ClipInfo(
                record_id=r.id,
                revision=r.revision,
                created_at=r.created_at,
                due_at=d["due"],
                quarantined=r.quarantined,
            )
            for r, d in entries
        ]
        return output
