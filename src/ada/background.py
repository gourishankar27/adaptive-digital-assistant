"""One observed resource window, one leased job at a time on the existing worker."""

import math
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_OID, UUID, uuid5

from pydantic import BaseModel, StrictBool
from sqlalchemy import func, select

from ada.errors import ServiceError
from ada.features import FeatureChoice, FeatureReceipt, FeatureWrite, require
from ada.history_models import HistoryRecord as Row
from ada.idle_work import Unit, Window, ordered
from ada.models import Scope, now_ms
from ada.records import DAY, Records
from ada.schedule_time import zone

MIN = 60_000
# Only identified routine probes. The matched route is supplied by the router.
PROBES = {
    "GET": frozenset(
        (
            "/v1/me/clock",
            "/v1/conversations/{conversation_id}/feature-prompt",
            "/v1/scopes/{scope_id}/words",
            "/v1/scopes/{scope_id}/dictionary",
            "/v1/work/{item_id}/coaching",
            "/v1/me/features",
            "/v1/me/activity",
            "/v1/me/moves",
            "/v1/me/background",
            "/v1/me/checkup",
            "/v1/scheduling/policy",
            "/v1/scheduling/inbox",
            "/v1/chat-library/changes",
            "/v1/scopes/{scope_id}/outreach/mode",
            "/v1/scopes/{scope_id}/decisions",
            "/v1/reflection/policy",
            "/v1/me",
            "/v1/security/status",
        )
    ),
    "POST": frozenset(
        (
            "/v1/chat-library/changes",
            "/v1/me/search",
            "/v1/chat-library/ack",
            "/v1/chat-library/status",
            "/v1/laptop-voice/local-proof",
            "/v1/laptop-voice/resources/sample",
        )
    ),
}


def interactive(request):
    path = getattr(request.scope.get("route"), "path", "")
    return path not in PROBES.get(request.method, ()) and not path.startswith("/v1/admin/")


class Pause(FeatureWrite):
    scope_id: UUID
    paused: StrictBool


class State(BaseModel):
    scope_id: UUID
    epoch: int
    revision: int
    paused: bool
    reason: str
    observation_age_ms: int | None
    kind: str | None
    lease_ms: int | None
    next_window: int | None
    last: str | None


@dataclass(frozen=True)
class Task:
    lane: str
    feature: str
    key: str
    perform: object
    model: bool = True


def pressure(values):
    if values.get("ac_power") is not True:
        return "battery" if values.get("ac_power") is False else "power_unknown"
    for key, threshold, name in (
        ("memory_available_percent", 10, "memory"),
        ("disk_free_bytes", 1024**3, "disk"),
    ):
        v = values.get(key)
        if type(v) not in (int, float) or not math.isfinite(v) or (name == "memory" and v > 100):
            return name + "_unknown"
        if v < threshold:
            return name + "_pressure"
    heat = values.get("thermal_c")
    if heat is not None:
        if type(heat) not in (int, float) or not math.isfinite(heat) or heat < 0:
            return "thermal_unknown"
        if heat >= 85:
            return "thermal_pressure"


class Background:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms
        self.last = self.clock()
        self.observed = None
        self.quiet = 20 * MIN
        self.admit = lambda: True
        self.stopping = threading.Event()
        self.gate = threading.Lock()
        self.next_check = 0
        self.offset = 0
        self.scan_day = None
        self.results = {}
        self.cleaned = {}
        self.cooling = {}
        self.providers = {}
        self.running = None
        self.thread = None
        self.pressure_hold = lambda: False
        self.observe_voice = None

    def activity(self, owner):
        self.last = self.clock()
        # Capacity is global, so activity in a second account also yields the worker.
        if self.running and self.running[0] != owner:
            self.f.idle.activity(self.running[0])
        self.f.idle.activity(owner)
        self.f.chat.reflection.activity(owner)

    def sample(self, values, *, at=None):
        now = self.clock() if at is None else at
        if self.observed and not 0 <= now - self.observed[0] <= 90_000:
            self.last = now
            if self.running:
                self.activity(self.running[0])
        if self.observed and now - self.observed[0] > 90_000:
            self.f.chat.reflection.activity(None)
        self.observed = (now, dict(values))
        if pressure(values) and self.running:
            self.f.idle.activity(self.running[0])

    def start(self, root, read=None):
        from ada.host_health import resources

        if self.thread:
            return
        read = read or resources

        def run():
            while not self.stopping.is_set():
                start = self.clock()
                try:
                    data = read(root)
                except Exception:
                    data = {}
                self.sample(data, at=start)
                if "step_aside" in self.f.names and self.observe_voice:
                    try:
                        self.observe_voice(data)
                    except Exception:
                        pass
                    self.stopping.wait(15)
                else:
                    self.stopping.wait(30)

        self.thread = threading.Thread(target=run, name="ada-resource-observer", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.running:
            self.f.idle.activity(self.running[0])
        if self.thread:
            self.thread.join(4)

    def current(self):
        obs = self.observed
        return dict(obs[1]) if obs and 0 <= self.clock() - obs[0] <= 90_000 else {}

    def available(self, model=False):
        now = self.clock()
        if self.stopping.is_set() or not (
            self.f.settings.scheduler_enabled and self.f.settings.consolidation_worker_enabled
        ):
            return "scheduler_off"
        if now < self.last or self.observed and now < self.observed[0]:
            return "clock_rollback"
        metrics = self.current()
        if not metrics:
            return "observation_stale"
        if reason := pressure(metrics):
            return reason
        if model and self.f.settings.provider == "ollama" and metrics.get("thermal_c") is None:
            return "thermal_unknown"
        if now - self.last < self.quiet:
            return "foreground"
        if self.pressure_hold():
            return "busy"
        if not self.admit():
            return "host_hold"
        return None

    def bounds(self, db, user, state):
        now = self.clock()
        _, _, clock = self.f.time.get(db, user, str(state.home_id))
        if not clock or not clock.zone:
            return None, None
        local = datetime.fromtimestamp(now / 1000, UTC).astimezone(zone(clock.zone))
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
        start = midnight + timedelta(hours=1, days=int(local.hour >= 6))
        # The per-owner key is stable over a DST fold and across spaces.
        key = str(uuid5(NAMESPACE_OID, f"background/{user.id}/{start.date()}"))
        return Window(
            key,
            int(start.timestamp() * 1000),
            int((start + timedelta(hours=5)).timestamp() * 1000),
            10,
        ), local

    def state(self, db, user, sid):
        f = self.f
        state = f.require(db, user, sid, "background")
        window, _ = self.bounds(db, user, state)
        now = self.clock()
        reason = (
            "paused"
            if state.pause_background
            else "choices_paused"
            if state.pause_choices
            else self.available()
        )
        if not reason:
            reason = (
                "zone_required"
                if not window
                else "outside_window"
                if not window.start <= now < window.end
                else "ready"
            )
        current = f.idle.live(db, user, sid, state) if reason == "ready" else None
        result = self.results.get((user.id, sid))
        recent = result[1] if result and result[0] in (state.revision, None) else None
        return State(
            scope_id=sid,
            epoch=state.epoch,
            revision=state.revision,
            paused=state.pause_background,
            reason="working" if current else reason,
            kind=current[0] if current else None,
            lease_ms=current[1] if current else None,
            last=recent,
            observation_age_ms=max(0, now - self.observed[0]) if self.observed else None,
            next_window=window.start if window else None,
        )

    def status_for(self, owner, sid):
        with self.f.locked(None, sid, owner=owner) as (db, user):
            return self.state(db, user, sid)

    def scheduled(self):
        if "background" not in self.f.names or time.monotonic() < self.next_check:
            return False
        self.next_check = time.monotonic() + 30
        return self.tick()

    def tick(self):
        if self.available() or "background" not in self.f.names or not self.gate.acquire(False):
            return False
        try:
            with self.f.sessions() as db:
                # Start at a different space even after a nightly restart. On each
                # successful unit resume at its successor, including across pages.
                total = db.scalar(select(func.count()).select_from(Scope))
                if not total:
                    return False
                day = self.clock() // DAY
                if self.scan_day != day:
                    self.offset, self.scan_day = day % total, day
                base = self.offset % total
                scan = select(Scope.owner_id, Scope.id).order_by(Scope.owner_id, Scope.id)
                rows = db.execute(scan.offset(base).limit(16)).all()
                if len(rows) < min(16, total):
                    rows.extend(db.execute(scan.limit(min(16, total) - len(rows))).all())
            self.offset = (base + len(rows)) % total
            for pos, (owner, sid) in enumerate(rows):
                try:
                    if self.attempt(owner, sid):
                        self.offset = (base + pos + 1) % total
                        return True
                except ServiceError:
                    continue
                except Exception:
                    # Don't include provider output, SQL or account identifiers in diagnostics.
                    self.results[owner, sid] = (None, "failed")
                    continue
            return False
        finally:
            self.running = None
            self.gate.release()

    def attempt(self, owner, sid):
        f = self.f
        with f.locked(None, sid, owner=owner) as (db, user):
            st = f.require(db, user, sid, "background", background=True)
            window, local = self.bounds(db, user, st)
            now = self.clock()
            if (
                not window
                or not window.start <= now < window.end
                or st.pause_choices
                or self.available()
            ):
                return False
            cleanup = self.cleaned.get((owner, sid)) != window.key
            enabled = {x.feature for x in st.features if x.effective}
            s = Records(f.history, db, user, sid, instant=now)
            tasks = {}
            hold = "nothing_due"
            for name, producer in self.providers.items():
                if name not in enabled:
                    continue
                try:
                    job = producer(s, st)
                    if not job:
                        continue
                    if why := self.available(job.model):
                        hold = why
                        continue
                    if self.cooling.get((owner, sid, name), 0) > now:
                        hold = "backoff"
                        continue
                    tasks[job.key] = job
                except (ValueError, ServiceError):
                    hold = "source_changed"
            if cleanup:
                from ada.idle_retention import compact_runs, retained

                compact_runs(db, owner, now)
                retained(db, owner, sid, now)
                self.cleaned[owner, sid] = window.key
            if not tasks:
                if hold != "nothing_due" or (owner, sid) not in self.results:
                    self.results[owner, sid] = (st.revision, hold)
                return False
            options = [
                Unit(t.lane, t.feature, t.key, now, window.end, st.revision) for t in tasks.values()
            ]
            recent = db.scalars(
                s._rows("idle_run").where(Row.created_at >= window.start).limit(100)
            ).all()
            rotation = local.date().toordinal() + len(recent)
            # Share a lane between ready producers without permanently favoring registration order.
            groups = {}
            for option in options:
                groups.setdefault(option.kind, []).append(option)
            options = [group[rotation % len(group)] for group in groups.values()]
            chosen = ordered(options, now, rotation=rotation, remaining=1)[0]
            job = tasks[chosen.checkpoint]

        def check():
            require(not self.available(job.model), 409, "idle_interrupted")

        from dataclasses import replace

        window = replace(window, guard=check, automatic=True)
        self.running = (owner, sid)
        try:
            check()
            job.perform(window)
            self.results[owner, sid] = (st.revision, "completed")
            return True
        except Exception as exc:
            reason = exc.code if isinstance(exc, ServiceError) else "failed"
            safe = {
                "idle_budget",
                "lease_in_use",
                "idle_interrupted",
                "idle_backoff",
                "already_completed",
                "generation_capacity_busy",
                "feature_unavailable",
                "background_paused",
                "retention_review",
            }
            self.results[owner, sid] = (st.revision, reason if reason in safe else "failed")
            self.cooling[owner, sid, job.feature] = now + MIN
            return False
        finally:
            self.running = None


def background_routes(api, f, auth):
    from ada.background_jobs import register

    b = f.background
    register(b)

    @api.get("/v1/me/background", response_model=State)
    def status(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            return b.state(db, user, sid)

    @api.put("/v1/me/background", response_model=FeatureReceipt)
    def pause(body: Pause, principal=auth):
        with f.locked(principal, str(body.scope_id)) as (db, user):
            state = f.require(db, user, str(body.scope_id), "background")
        choice = FeatureChoice(
            epoch=body.epoch,
            expected_revision=body.expected_revision,
            operation_id=body.operation_id,
            feature="pause_background",
            enabled=body.paused,
            home_id=state.home_id,
        )
        result = f.change(principal, choice)
        if body.paused:
            f.idle.activity(principal.owner)
        return result
