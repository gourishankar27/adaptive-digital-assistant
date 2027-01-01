"""Small, idempotent server jobs. No clock, observer or scheduler starts on import."""

import threading
from dataclasses import dataclass, field
from uuid import uuid4

from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import require
from ada.history_models import HistoryRecord as Row
from ada.models import now_ms
from ada.records import (
    DAY,
    POLICIES,
    IdleRun,
    Records,
    dependent_rows,
    expired,
    protected_value,
    uid,
)

ROTATION = ("memory", "creative", "tests", "diary", "study")
URGENT = ("backup", "repair")


@dataclass(frozen=True)
class Window:
    key: str
    start: int
    end: int
    limit: int
    guard: object = None
    automatic: bool = False


@dataclass(frozen=True)
class Unit:
    kind: str
    feature: str
    checkpoint: str  # opaque source or idempotency identity
    due: int
    deadline: int
    revision: int


@dataclass(frozen=True)
class Lease:
    owner: str
    scope: str
    epoch: int
    id: str
    token: str
    unit: Unit
    window: Window | None = None
    cancel: threading.Event = field(default_factory=threading.Event, compare=False)


def ordered(options, now, *, rotation, remaining):
    """At most one attempt per lane in a pass. Let costly failures cool off."""
    due = {}
    for unit in sorted(options, key=lambda u: u.due):
        if unit.due <= now < unit.deadline:
            due.setdefault(unit.kind, unit)
    first = [due[k] for k in URGENT if k in due]
    # A permanent creative reservation consumed every one-slot window.
    # Rotate over ready kinds only. Missing kinds no longer skew the split.
    ready = [due[k] for k in ROTATION if k in due]
    n = rotation % max(1, len(ready))
    return (first + ready[n:] + ready[:n])[: max(0, remaining)]


class IdleWork:
    def __init__(self, features):
        self.features = features
        self.clock = now_ms
        self._active = {}
        self._lock = threading.Lock()

    def activity(self, owner):
        with self._lock:
            lease = self._active.get(owner)
            if lease:
                lease.cancel.set()
        return self.features.generation.cancel(owner, background_only=True) or bool(lease)

    def _remove(self, lease):
        with self._lock:
            if self._active.get(lease.owner) == lease:
                self._active.pop(lease.owner, None)

    def live(self, db, user, scope, state):
        """A durable unfinished row alone cannot prove a process is still working."""
        with self._lock:
            lease = self._active.get(user.id)
        if not lease or lease.scope != scope or lease.cancel.is_set() or state.pause_background:
            return None
        records, _, item = self._current(db, user, lease)
        if (
            item.policy_revision == state.revision
            and item.until > records.instant
            and any(f.feature == item.feature and f.effective for f in state.features)
            and not lease.cancel.is_set()
        ):
            return item.kind, min(item.until - records.instant, 60000)
        return None

    def status(self, owner, scope):
        with self.features.locked(None, scope, owner=owner) as (db, user):
            records = Records(self.features.history, db, user, scope, instant=self.clock())
            result = []
            for row in db.scalars(
                records._rows("idle_run").order_by(Row.created_at.desc(), Row.id).limit(100)
            ):
                if row.quarantined or row.created_at + 90 * DAY <= records.instant:
                    continue
                item = records.open(row)
                state = (
                    "interrupted"
                    if item.status == "running" and item.until <= records.instant
                    else item.status
                )
                result.append((item.kind, state))
            return sorted(result)

    def claim(self, owner, scope, unit, window):
        uid(unit.checkpoint)
        uid(window.key)
        require(unit.kind in ROTATION + URGENT, 422, "unknown_idle_unit")
        with self.features.locked(None, scope, owner=owner) as (db, user):
            now = self.clock()
            state = self.features.require(
                db, user, scope, unit.feature, revision=unit.revision, background=True
            )
            require(
                unit.due <= now < unit.deadline and window.start <= now < window.end,
                409,
                "outside_window",
            )
            require(0 < window.limit <= 1000, 409, "idle_budget")
            if window.automatic:
                self.features.require(
                    db, user, scope, "background", revision=unit.revision, background=True
                )
                require(not state.pause_choices)
                window.guard()
            records = Records(self.features.history, db, user, scope, instant=now)
            anchor = records.address("idle_run", [unit.kind, unit.feature, unit.checkpoint])
            row = records.find("idle_run", anchor)
            prev = records.open(row) if row else None
            if prev:
                require(prev.status != "completed", 409, "already_completed")
                require(prev.status != "running" or prev.until <= now, 409, "lease_in_use")
                require(prev.status != "failed" or prev.until <= now, 409, "idle_backoff")
            # Charge once per unique checkpoint in this window over all enrolled spaces.
            query = (
                select(Row)
                .filter_by(owner_id=owner, kind="idle_run")
                .where(Row.created_at + 90 * DAY > now)
            )
            used = 0
            for item in db.scalars(query):
                if item.quarantined:
                    continue
                run = protected_value(self.features.history, db, user, item)
                require(run.status != "running" or run.until <= now, 409, "lease_in_use")
                used += int(run.window == window.key and item != row)
            require(used < window.limit, 409, "idle_budget")
            token = str(uuid4())
            value = IdleRun(
                kind=unit.kind,
                feature=unit.feature,
                checkpoint=unit.checkpoint,
                window=window.key,
                due=unit.due,
                deadline=min(window.end, unit.deadline),
                until=min(window.end, unit.deadline, now + 60_000),
                token=token,
                policy_revision=state.revision,
                status="running",
                attempts=(prev.attempts + 1 if prev else 1),
            )
            saved = records.save(
                "idle_run", value, anchor=anchor, expected=row.revision if row else 0
            )
            lease = Lease(owner, scope, user.data_epoch, saved.id, token, unit, window)
        with self._lock:
            old = self._active.get(owner)
            if old:
                old.cancel.set()
            self._active[owner] = lease
        return lease

    def _current(self, db, user, lease):
        require(user.data_epoch == lease.epoch, 409, "epoch_changed")
        records = Records(self.features.history, db, user, lease.scope, instant=self.clock())
        row = records.by_id(lease.id)
        require(row.kind == "idle_run")
        item = records.open(row)
        require(
            item.token == lease.token
            and item.status == "running"
            and (item.kind, item.feature, item.checkpoint, item.policy_revision)
            == (lease.unit.kind, lease.unit.feature, lease.unit.checkpoint, lease.unit.revision),
            409,
            "invalid_lease",
        )
        return records, row, item

    def finish_in(self, db, user, lease, publish):
        """Use from the structured generation publish callback in the SAME transaction."""
        records, row, item = self._current(db, user, lease)
        self.features.require(
            db, user, lease.scope, item.feature, revision=item.policy_revision, background=True
        )

        def current():
            if lease.window and lease.window.automatic:
                state = self.features.require(
                    db,
                    user,
                    lease.scope,
                    "background",
                    revision=item.policy_revision,
                    background=True,
                )
                require(not state.pause_choices)
                lease.window.guard()
            require(
                not lease.cancel.is_set() and self.clock() < item.until, 409, "idle_interrupted"
            )

        current()
        result = publish(db, user)
        current()
        records.save(
            row.kind,
            item.model_copy(update={"status": "completed"}),
            anchor=row.anchor,
            expected=row.revision,
        )
        return result

    def finish(self, lease, publish):
        try:
            with self.features.locked(None, lease.scope, owner=lease.owner) as (db, user):
                return self.finish_in(db, user, lease, publish)
        finally:
            self._remove(lease)

    def abandon(self, lease, reason):
        require(reason in ("cancelled", "failed", "busy", "stale"), 422)
        try:
            with self.features.locked(None, lease.scope, owner=lease.owner) as (db, user):
                records, row, item = self._current(db, user, lease)
                until = self.clock() + (
                    min(3600, 2 ** min(12, item.attempts)) * 1000 if reason == "failed" else 0
                )
                records.save(
                    row.kind,
                    item.model_copy(update={"status": reason, "until": until}),
                    anchor=row.anchor,
                    expected=row.revision,
                )
        finally:
            self._remove(lease)

    def run(self, owner, scope, unit, window, *, prepare, produce, publish):
        """One explicit non-model job. Model jobs call Generation with finish_in."""
        lease = self.claim(owner, scope, unit, window)
        try:
            with self.features.locked(None, scope, owner=owner) as (db, user):
                self._current(db, user, lease)
                self.features.require(
                    db, user, scope, unit.feature, revision=unit.revision, background=True
                )
                captured = prepare(db, user)
            require(
                not lease.cancel.is_set() and self.clock() < min(window.end, unit.deadline),
                409,
                "idle_interrupted",
            )
            result = produce(captured, lease.cancel)

            def commit(db, user):
                require(prepare(db, user) == captured, 409, "source_changed")
                return publish(db, user, result)

            return self.finish(lease, commit)
        except Exception as exc:
            reason = "failed"
            if lease.cancel.is_set():
                reason = "cancelled"
            elif isinstance(exc, ServiceError) and exc.status < 500:
                reason = "stale"
            try:
                self.abandon(lease, reason)
            except ServiceError:
                # A deleted space or superseding lease must not be recreated.
                pass
            raise

    def compact(self, owner, scope, *, limit=50):
        """Authenticated removal in small batches. Never reclaim controls or open-ended pins."""
        require(1 <= limit <= 100, 422)
        with self.features.locked(None, scope, owner=owner) as (db, user):
            return self.compact_in(db, user, scope, limit=limit)

    def compact_in(self, db, user, scope, *, limit=50, confirm=None):
        owner = user.id
        now = self.clock()
        store = self.features.history
        candidates = []
        for kind, rule in POLICIES.items():
            if rule.days is None:
                continue
            q = (
                select(Row)
                .filter_by(owner_id=owner, scope_id=scope, kind=kind, quarantined=False)
                .where(Row.created_at + rule.days * DAY <= now)
                .order_by(Row.created_at, Row.id)
                .limit(limit)
            )
            for row in db.scalars(q):
                if expired(row, protected_value(store, db, user, row), now):
                    candidates.append(row)
        roots = sorted(candidates, key=lambda row: (row.created_at, row.id))[:limit]
        if not roots:
            return 0
        linked = dependent_rows(db, user, store, {("record", r.id) for r in roots})
        for row in linked:
            if row.kind == "record_link":
                continue
            require(
                not row.quarantined and expired(row, protected_value(store, db, user, row), now),
                409,
                "retention_review",
            )
        if confirm:
            confirm()
        store.erase(db, user, roots + linked)
        return len(roots)
