"""Optional owner controls shared by authenticated clients and server-side producers."""

from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select

from ada.chat_models import ChatGroup
from ada.errors import ServiceError
from ada.feature_catalog import CATALOG
from ada.history import canonical
from ada.history_models import HistoryRecord
from ada.memory import owned_scope
from ada.models import Scope
from ada.records import protected_value

PAUSES = {"pause_choices", "pause_background"}


class FeatureWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    operation_id: UUID
    expected_revision: int = Field(ge=0, strict=True)
    epoch: int = Field(ge=0, strict=True)


class FeatureChoice(FeatureWrite):
    home_id: UUID | None = None
    scope_id: UUID | None = None
    feature: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    enabled: StrictBool


class FeatureReceipt(BaseModel):
    operation_id: UUID
    revision: int


class FeatureAvailability(BaseModel):
    feature: str
    label: str
    page: str
    requires: list[str]
    device: str | None
    enabled: bool
    effective: bool
    reason: str


class FeatureState(BaseModel):
    protocol: int = 1
    revision: int
    epoch: int
    home_id: UUID | None
    can_be_home: bool
    scope_id: UUID | None
    pause_choices: bool
    pause_background: bool
    reason: str
    features: list[FeatureAvailability]


def require(test, status=409, code="feature_changed"):
    if not test:
        raise ServiceError(status, code)


def principal_access(service, current_user):
    def access(request: Request, owner: str = Depends(current_user)):
        principal = request.scope.get("ada.principal")
        require(principal and principal.owner == owner, 401, "invalid_token")
        require(service.names, 404, "features_unavailable")
        return principal

    return access


def home_for(db, owner, preferred=None):
    """Never select a project or a group's shared memory as a settings home."""
    shared = select(ChatGroup.scope_id).where(
        ChatGroup.owner_id == owner, ChatGroup.scope_id.is_not(None)
    )
    query = select(Scope.id).where(
        Scope.owner_id == owner, Scope.kind == "personal", Scope.id.not_in(shared)
    )
    if preferred:
        query = query.where(Scope.id == preferred)
    return db.scalar(query.order_by(Scope.created_at, Scope.id).limit(1))


def lookup(db, user, kind, anchor):
    return db.scalar(select(HistoryRecord).filter_by(owner_id=user.id, kind=kind, anchor=anchor))


def fingerprint(user, path, body):
    return sha256(canonical([user.id, path, body.model_dump(mode="json")])).hexdigest()


class FeatureService:
    def __init__(self, private):
        self.private = private
        self.history = private.history
        self.settings = private.settings
        self.sessions = private.sessions

    @property
    def names(self):
        return self.settings.feature_names

    @contextmanager
    def locked(self, principal, scope=None, *, owner=None):
        """Serializes policy and publication. No provider or OS calls in this section."""
        with self.sessions.begin() as db:
            if db.bind.dialect.name == "sqlite":
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            user = self.private.scheduler._owner(
                db, principal.owner if principal else owner, principal
            )
            if scope:
                owned_scope(db, user.id, scope, lock=True)
            yield db, user

    def _contents(self, db, user, scope, row):
        if not row:
            return {}
        require(scope == row.scope_id, 503, "feature_storage_unavailable")
        data = protected_value(self.history, db, user, row).model_dump(mode="json")
        return {} if row.quarantined else data

    def snapshot(self, db, user, scope=None):
        if scope:
            owned_scope(db, user.id, scope)
        control = lookup(db, user, "feature_control", user.id)
        home = home_for(db, user.id, control.scope_id if control else None)
        require(not control or home, 409, "feature_home_changed")
        values = self._contents(db, user, home, control)
        quarantine = bool(control and control.quarantined)
        choices = values.get("pause_choices", quarantine)
        background = values.get("pause_background", quarantine)
        row = lookup(db, user, "feature_grants", scope) if scope else None
        grants = self._contents(db, user, scope, row).get("enabled", [])
        active = set(grants).intersection(self.names) if control and not quarantine else set()
        features = []
        for key in sorted(self.names):
            descriptor = CATALOG[key]
            if not home:
                reason = "personal_space_needed"
            elif quarantine or (row and row.quarantined):
                reason = "restore_review"
            elif not scope:
                reason = "choose_space"
            elif key not in active:
                reason = "off"
            elif not set(descriptor.requires).issubset(active):
                reason = "prerequisite"
            elif descriptor.discretionary and choices:
                reason = "choices_paused"
            else:
                reason = "ready"
            features.append(
                FeatureAvailability(
                    feature=key,
                    label=descriptor.label,
                    page=descriptor.page,
                    device=descriptor.device,
                    requires=list(descriptor.requires),
                    enabled=key in active,
                    effective=reason == "ready",
                    reason=reason,
                )
            )
        return FeatureState(
            revision=control.revision if control else 0,
            epoch=user.data_epoch,
            home_id=home,
            can_be_home=bool(scope and scope != home and home_for(db, user.id, scope)),
            scope_id=scope,
            pause_choices=choices,
            pause_background=background,
            features=features,
            reason="personal_space_needed"
            if not home
            else "restore_review"
            if quarantine
            else "ready",
        )

    def require(self, db, user, scope, feature, *, revision=None, background=False):
        state = self.snapshot(db, user, scope)
        require(
            any(f.feature == feature and f.effective for f in state.features),
            404,
            "feature_unavailable",
        )
        require(revision is None or revision == state.revision)
        require(not background or not state.pause_background, 409, "background_paused")
        return state

    def _move_home(self, db, user, old, new, control):
        """Re-encrypt only pauses and inert deduplication receipts, never source data."""
        require(new and old != new and home_for(db, user.id, new), 409, "personal_space_needed")
        if not control:
            return
        require(control.scope_id == old and not control.quarantined)
        rows = list(
            db.scalars(
                select(HistoryRecord)
                .filter_by(owner_id=user.id, scope_id=old, kind="feature_receipt")
                .order_by(HistoryRecord.id)
            )
        )
        copies = [
            (r.anchor, protected_value(self.history, db, user, r).model_dump(mode="json"))
            for r in rows
        ]
        self.history.erase(db, user, [control, *rows])
        for anchor, data in copies:
            self.history.add(db, user, new, uuid4(), "feature_receipt", data, anchor=anchor)

    def change(self, principal, body):
        key = body.feature
        global_setting = key in PAUSES
        moving = key == "settings_home"
        require(global_setting or moving or key in self.names, 404, "feature_unavailable")
        require(global_setting == (body.scope_id is None), 422, "invalid_feature_scope")
        scope = str(body.scope_id) if body.scope_id else None
        home = str(body.home_id) if body.home_id else None
        with self.locked(principal) as (db, user):
            for sid in sorted({sid for sid in (home, scope) if sid}):
                owned_scope(db, user.id, sid, lock=True)
            require(user.data_epoch == body.epoch)
            require(home and home_for(db, user.id, home), 409, "personal_space_needed")
            op = str(body.operation_id)
            binding = fingerprint(user, "features", body)
            prior = lookup(db, user, "feature_receipt", op)
            if prior:
                saved = protected_value(self.history, db, user, prior).model_dump(mode="json")
                require(saved.get("binding") == binding, 409, "operation_reused")
                return FeatureReceipt(operation_id=op, revision=saved["revision"])
            control = lookup(db, user, "feature_control", user.id)
            require((control.revision if control else 0) == body.expected_revision)
            require(not control or control.scope_id == home)
            data = self._contents(db, user, home, control)
            if control and control.quarantined:
                data = dict(pause_background=True, pause_choices=True)
            data["version"] = 1
            if moving:
                require(body.enabled, 422, "invalid_feature_change")
                self._move_home(db, user, home, scope, control)
                home = scope
                control = None
            elif global_setting:
                data[key] = body.enabled
            else:
                row = lookup(db, user, "feature_grants", scope)
                grants = set(self._contents(db, user, scope, row).get("enabled", []))
                if body.enabled:
                    grants.add(key)
                else:
                    grants.discard(key)
                grant = dict(version=1, enabled=sorted(grants))
                if row:
                    self.history.replace(db, user, scope, row, grant, reconfirm=True)
                else:
                    self.history.add(
                        db, user, scope, uuid4(), "feature_grants", grant, anchor=scope
                    )
            if control:
                self.history.replace(db, user, home, control, data, reconfirm=True)
            else:
                control = self.history.add(
                    db,
                    user,
                    home,
                    uuid4(),
                    "feature_control",
                    data,
                    anchor=user.id,
                    initial_revision=body.expected_revision + 1,
                )
            self.history.add(
                db,
                user,
                home,
                uuid4(),
                "feature_receipt",
                dict(version=1, binding=binding, revision=control.revision),
                anchor=op,
            )
            return FeatureReceipt(operation_id=op, revision=control.revision)


def feature_router(service, current_user, errors):
    api = APIRouter(tags=["Optional features"], responses=errors(401, 404, 409, 410, 422, 503))
    auth = Depends(principal_access(service, current_user))

    @api.get("/v1/me/features", response_model=FeatureState)
    def get_features(scope_id: UUID | None = None, principal=auth):
        scope = str(scope_id) if scope_id else None
        with service.locked(principal, scope) as (db, user):
            return service.snapshot(db, user, scope)

    @api.put("/v1/me/features", response_model=FeatureReceipt)
    def put_feature(body: FeatureChoice, principal=auth):
        return service.change(principal, body)

    return api
