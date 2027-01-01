"""Host-owned resource leases. Only the server can rest its one Breeze subprocess."""

import base64
import hashlib
import secrets
import threading
import time
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import FeatureWrite, require
from ada.history import canonical
from ada.history_models import HistoryRecord as Row
from ada.host_security import HostError, _crypt
from ada.models import now_ms
from ada.records import Records, Reversal, VoicePolicy
from ada.schedule_time import zone

PURPOSE = b"ADA Windows resource lease v1"


class Pressure:
    """Accessed under LaptopVoice's state lock. No network, sensor or database work here."""

    def __init__(self):
        self.clock = time.monotonic
        self.enabled = False
        self.measured = None
        self.hint_until = 0
        self.until = 0
        self.last_use = self.clock()
        self.manual = False
        self.samples = 0
        self.stable = 0
        self.reason = None
        self.read_at = None
        self.headroom = False
        self.releases = []

    def held(self):
        return self.enabled and bool(self.manual or self.reason or self.clock() < self.until)

    def can_load(self):
        if not self.enabled:
            return True
        return (
            self.read_at is not None
            and 0 <= self.clock() - self.read_at < 45
            and self.headroom
            and not self.held()
        )

    def observe(self, m, sampled=True):
        now = self.clock()
        if self.read_at is None or not 0 <= now - self.read_at < 45:
            self.stable = self.samples = 0
        distinct = sampled and (self.read_at is None or now - self.read_at >= 12)
        if distinct:
            self.read_at = now
        if not self.enabled:
            self.reason = None
            self.stable = self.samples = 0
            self.hint_until = 0
            return
        ram = m.get("memory_available_bytes")
        total = m.get("gpu_memory_total_mib")
        used = m.get("gpu_memory_used_mib")
        free = (
            total - used if total is not None and used is not None and 0 <= used <= total else None
        )
        low = (ram is not None and 0 <= ram < 1024**3) or (free is not None and free < 700)
        self.headroom = bool(
            ram is not None
            and ram >= 1024**3
            and free is not None
            and free >= (self.measured or 2253) + 1024
            and m.get("ac_power") is True
        )
        if distinct:
            self.samples = self.samples + 1 if low else 0
        reason = (
            "manual"
            if self.manual
            else "full_screen"
            if self.hint_until > now
            else "memory_pressure"
            if self.samples >= 2
            else "battery_idle"
            if m.get("ac_power") is False and now - self.last_use >= 1800
            else None
        )
        if reason:
            self.reason = reason
            self.stable = 0
        else:
            # A hint or a manual hold can lapse without a worker ever being evicted.
            # Actual releases still require a full, measured cooldown.
            if self.reason in ("manual", "full_screen") and not self.until:
                self.reason = None
            if not distinct:
                return
            self.stable = self.stable + 1 if self.headroom else 0
            if self.stable >= 3 and now >= self.until:
                self.reason = None
                self.until = 0

    def released(self):
        now = self.clock()
        self.releases = [r for r in self.releases if r > now - 86400][-20:]
        self.until = now + min(7200, 300 * 2 ** len(self.releases))
        self.releases.append(now)
        self.stable = 0


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope_id: UUID


class Box(BaseModel):
    challenge: UUID
    box: str


class Instruction(FeatureWrite):
    scope_id: UUID
    challenge: UUID
    proof: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["check", "hour", "tonight", "hold", "release"]
    policy_revision: int = Field(ge=0, strict=True)
    full_screen: StrictBool = False
    other_gpu: int | None = Field(default=None, ge=0, le=100, strict=True)


class Report(BaseModel):
    scope_id: UUID
    policy_revision: int
    manual: str
    expires: int | None
    reason: str
    active: bool
    state: str
    cooldown_seconds: int
    resident_mib: int | None
    generation: int


class Resources:
    def __init__(self, f, voice):
        self.f, self.voice = f, voice
        self.proofs = OrderedDict()
        self.lock = threading.Lock()
        self.sync = threading.Lock()
        self.latest = {}
        self.hints = {}

    def link(self, principal, sid):
        with self.f.locked(principal, sid) as (db, user):
            state = self.f.require(db, user, sid, "step_aside")
        challenge = str(uuid4())
        secret = secrets.token_bytes(32)
        try:
            box = _crypt(secret, purpose=PURPOSE)
        except (OSError, HostError):
            raise ServiceError(503, "laptop_proof_unavailable") from None
        with self.lock:
            while len(self.proofs) >= 128:
                self.proofs.popitem(last=False)
            self.proofs[challenge] = (
                principal,
                sid,
                time.monotonic() + 45,
                hashlib.sha256(secret).hexdigest(),
                state.revision,
            )
        return Box(challenge=challenge, box=base64.b64encode(box).decode())

    def process(self, principal, body, *, sample=False):
        if sample:
            require(body.action == "check", 422, "invalid_sample")
        sid = str(body.scope_id)
        with self.f.locked(principal, sid) as (db, user):
            state = self.f.require(db, user, sid, "step_aside", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            with self.lock:
                token = self.proofs.pop(str(body.challenge), None)
            require(
                token
                and token[0] == principal
                and token[1] == sid
                and time.monotonic() < token[2]
                and secrets.compare_digest(token[3], body.proof)
                and token[4] == state.revision,
                403,
                "device_required",
            )
            s = Records(self.f.history, db, user, sid)
            row = s.find("voice_policy", sid)
            item = s.open(row) if row else VoicePolicy()
            revision = row.revision if row else 0
            if body.action != "check":
                binding = hashlib.sha256(
                    canonical(
                        [
                            "step_aside",
                            user.id,
                            sid,
                            body.epoch,
                            body.expected_revision,
                            body.policy_revision,
                            body.action,
                        ]
                    )
                ).hexdigest()
                prior = s.find("memory_receipt", body.operation_id)
                if prior:
                    require(s.open(prior).binding == binding, 409, "operation_reused")
                else:
                    require(body.policy_revision == revision)
                    end = None
                    if body.action == "hour":
                        end = s.instant + 3600000
                    elif body.action == "tonight":
                        self.f.require(db, user, sid, "time_sense")
                        _, _, clock = self.f.time.get(db, user, str(state.home_id))
                        require(clock and clock.zone, 409, "local_zone_needed")
                        local = datetime.fromtimestamp(s.instant / 1000, UTC).astimezone(
                            zone(clock.zone)
                        )
                        tonight = local.replace(hour=18, minute=0, second=0, microsecond=0)
                        end = int(
                            (tonight + timedelta(days=int(tonight <= local))).timestamp() * 1000
                        )
                    item = VoicePolicy(
                        choice="none" if body.action == "release" else body.action, end=end
                    )
                    revision = s.save("voice_policy", item, anchor=sid, expected=revision).revision
                    s.save("memory_receipt", Reversal(binding=binding), anchor=body.operation_id)
            if sample:
                with self.lock:
                    self.hints[user.id, sid] = (
                        state.revision,
                        time.monotonic() + 40
                        if body.full_screen and body.other_gpu is not None and body.other_gpu > 50
                        else 0,
                    )
        self.refresh()
        if body.action not in ("check", "release"):
            self.f.idle.activity(principal.owner)
        choice = item.choice if item.end is None or item.end > now_ms() else "none"
        return Report(
            scope_id=sid,
            policy_revision=revision,
            manual=choice,
            expires=item.end if choice != "none" else None,
            **self.voice.resource_report(),
        )

    def refresh(self, metrics=None):
        if "step_aside" not in self.f.names:
            return
        # Only one host worker and only protected, non-quarantined grants.
        with self.sync:
            if metrics is not None:
                self.latest = dict(metrics)
            enabled = manual = False
            hint = 0
            with self.f.sessions() as db:
                scopes = db.execute(
                    select(Row.owner_id, Row.scope_id).where(
                        Row.kind == "feature_grants", Row.quarantined.is_(False)
                    )
                ).all()
            for owner, sid in scopes:
                try:
                    with self.f.locked(None, sid, owner=owner) as (db, user):
                        state = self.f.require(db, user, sid, "step_aside")
                        store = Records(self.f.history, db, user, sid)
                        row = store.find("voice_policy", sid)
                        item = store.open(row) if row else VoicePolicy()
                        enabled = True
                        manual |= item.choice != "none" and (
                            item.end is None or item.end > store.instant
                        )
                        with self.lock:
                            rev, until = self.hints.get((owner, sid), (0, 0))
                        if state.revision == rev:
                            hint = max(hint, until)
                except ServiceError as exc:
                    if exc.status >= 500:
                        raise
            self.voice.observe(
                self.latest, enabled=enabled, manual=manual, hint=hint, sampled=metrics is not None
            )


def routes(api, f, auth):
    @api.post("/v1/laptop-voice/local-proof", response_model=Box)
    def proof(body: Link, principal=auth):
        return f.resources.link(principal, str(body.scope_id))

    @api.put("/v1/laptop-voice/resources", response_model=Report)
    def voice_resources(body: Instruction, principal=auth):
        return f.resources.process(principal, body)

    @api.post("/v1/laptop-voice/resources/sample", response_model=Report)
    def pressure_sample(body: Instruction, principal=auth):
        return f.resources.process(principal, body, sample=True)


def attach(f, voice):
    f.resources = Resources(f, voice)
    f.background.observe_voice = f.resources.refresh
    f.background.pressure_hold = lambda: voice.pressure.held()
