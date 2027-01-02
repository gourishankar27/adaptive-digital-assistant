"""Optional owner controls shared by authenticated clients and server-side producers."""

from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import and_, bindparam, or_, select

from ada.chat_models import ChatGroup
from ada.errors import ServiceError
from ada.feature_catalog import CATALOG, PREREQUISITES
from ada.history import canonical
from ada.history_models import HistoryRecord
from ada.memory import owned_scope
from ada.models import Conversation, Scope, User
from ada.personality import FEATURE_PROMPT_VERSION, IDENTITY_PROMPT_VERSION
from ada.records import PromptReceipt, Records, Ref, parse_envelope, protected_value

PAUSES = {"pause_choices", "pause_background"}
# The Wikipedia review page is available. Its separate network grant is never implicit.
OPT_IN = {"desktop_wake", "weather", "resume", "edge_panel", "workshop"}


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


class FeaturePromptState(BaseModel):
    conversation_id: UUID
    epoch: int
    revision: int
    enabled: bool


class FeatureAvailability(BaseModel):
    feature: str
    label: str
    page: str
    requires: list[str]
    device: str | None
    enabled: bool
    default_enabled: bool
    effective: bool
    reason: str


class FeatureState(BaseModel):
    protocol: int = 1
    revision: int
    epoch: int
    home_id: UUID | None
    can_be_home: bool
    freedom: bool = True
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


def _homes(owner):
    """Never select a project or a group's shared memory as a settings home."""
    shared = select(ChatGroup.scope_id).where(
        ChatGroup.owner_id == owner, ChatGroup.scope_id.is_not(None)
    )
    return (
        select(Scope.id)
        .where(Scope.owner_id == owner, Scope.kind == "personal", Scope.id.not_in(shared))
        .correlate(None)
    )


def _consent_query():
    owner = bindparam("subject")
    homes = _homes(owner)
    requested = or_(
        and_(HistoryRecord.kind == "feature_control", HistoryRecord.anchor == owner),
        and_(HistoryRecord.kind == "feature_grants", HistoryRecord.anchor == Scope.id),
    )
    return (
        select(
            Scope.id.in_(homes),
            HistoryRecord.scope_id.in_(homes),
            HistoryRecord,
        )
        .select_from(Scope)
        .outerjoin(HistoryRecord, and_(HistoryRecord.owner_id == Scope.owner_id, requested))
        .where(Scope.owner_id == owner, Scope.id == bindparam("selected_scope"))
    )


# Only the shape is shared. Owners, scope IDs and all permissions are read anew.
_SCOPED_CONSENT = _consent_query()


def home_for(db, owner, preferred=None):
    query = _homes(owner)
    if preferred:
        query = query.where(Scope.id == preferred)
    return db.scalar(query.order_by(Scope.created_at, Scope.id).limit(1))


def lookup(db, user, kind, anchor):
    return db.scalar(select(HistoryRecord).filter_by(owner_id=user.id, kind=kind, anchor=anchor))


def fingerprint(user, path, body):
    return sha256(canonical([user.id, path, body.model_dump(mode="json")])).hexdigest()


class FeatureService:
    def __init__(self, private, chat):
        from ada.diagnostics import Health
        from ada.feature_generation import Generation
        from ada.idle_work import IdleWork
        from ada.initiative import Initiative
        from ada.meanings import Meanings
        from ada.time_sense import Clock

        self.private = private
        self.history = private.history
        self.settings = private.settings
        self.sessions = private.sessions
        self.sessions.configure(
            info={**self.sessions.kw.get("info", {}), "private_store": self.history}
        )
        from ada.forget import Forget

        self.forget = Forget(self)
        from ada.memory_changes import Changes

        self.changes = Changes(self)
        self.sessions.configure(info={**self.sessions.kw["info"], "changes": self.changes})
        self.generation = Generation(self, chat)
        from ada.turn_reading import Readings

        self.readings = Readings(self)
        self.initiative = Initiative(self)
        self.idle = IdleWork(self)
        from ada.background import Background

        self.background = Background(self)
        self.chat = chat
        self.time = Clock(self)
        self.glossary = Meanings(self)
        self.health = Health(self)
        self.move_sources = {}
        self.search_sources = {}
        from ada.inner_context import PRODUCERS

        self.context_producers = {k: p for k, (_, p) in PRODUCERS.items()}
        self.context_producers["time_sense"] = self.time.context

    @property
    def names(self):
        names = self.settings.feature_names
        if not self.settings.coaching_enabled:
            names = names - {"goal_coaching_v1"}
        if not self.settings.outreach_enabled:
            names = names - {"followups"}
        return names

    def managed(self, db, user, scope, key):
        row = lookup(db, user, "feature_grants", scope)
        if not row:
            return False
        if row.quarantined:
            return True
        return key in self._contents(db, user, scope, row).get("managed", [])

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

    @contextmanager
    def protected_change(self, principal, scope, *, erases=False):
        """Serialize optional record erasure with the independent recovery ledger.

        Validate owner, grant and inputs before invoking the supplied fence. Publish
        the new floor after commit, also on a replay after interrupted publication.
        """
        from contextlib import nullcontext

        if erases:
            require(self.forget.publish and self.forget.write_floor, 503, "ledger_unavailable")
        with self.forget.publish if erases else nullcontext():

            def fence():
                require(erases)
                self.forget.write_floor(prepare=True)

            with self.locked(principal, scope) as (db, user):
                yield db, user, fence
            if erases:
                self.forget.write_floor()

    def _contents(self, db, user, scope, row):
        if not row:
            return {}
        require(scope == row.scope_id, 503, "feature_storage_unavailable")
        data = protected_value(self.history, db, user, row).model_dump(mode="json")
        return {} if row.quarantined else data

    def snapshot(self, db, user, scope=None):
        row = None
        eligible = False
        if scope:
            eligible, data = self.history.read_controls(db, user, scope, _SCOPED_CONSENT)
            by_kind = {}
            for envelope, raw in data.items():
                parsed = parse_envelope(envelope, raw)
                by_kind[envelope.kind] = (
                    envelope,
                    {} if envelope.quarantined else parsed.model_dump(),
                )
            control, values = by_kind.get("feature_control", (None, {}))
            row, allowed = by_kind.get("feature_grants", (None, {}))
            home = control.scope_id if control else home_for(db, user.id)
        else:
            control = lookup(db, user, "feature_control", user.id)
            home = home_for(db, user.id, control.scope_id if control else None)
            require(not control or home, 409, "feature_home_changed")
            values = self._contents(db, user, home, control)
            allowed = {}
        quarantine = bool(control and control.quarantined)
        choices = values.get("pause_choices", quarantine)
        background = values.get("pause_background", quarantine)
        grants = allowed.get("enabled", [])
        names = self.names
        freedom = values.get("freedom", True) and not quarantine
        defaults = names - OPT_IN - set(allowed.get("managed", ()))
        active = (
            (defaults | set(grants)) & names
            if home and scope and not quarantine and not (row and row.quarantined)
            else set()
        )
        features = []
        for key in sorted(names):
            descriptor = CATALOG[key]
            if not home:
                reason = "personal_space_needed"
            elif quarantine or (row and row.quarantined):
                reason = "restore_review"
            elif not scope:
                reason = "choose_space"
            elif not freedom:
                reason = "freedom_off"
            elif key not in active:
                reason = "off"
            elif not active.issuperset(PREREQUISITES[key]):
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
                    requires=list(PREREQUISITES[key]),
                    enabled=key in active,
                    default_enabled=key not in OPT_IN,
                    effective=reason == "ready",
                    reason=reason,
                )
            )
        return FeatureState(
            revision=control.revision if control else 0,
            epoch=user.data_epoch,
            home_id=home,
            can_be_home=bool(eligible and scope != home),
            scope_id=scope,
            freedom=freedom,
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

    def bump(self, db, user, home):
        """Invalidate pending work even on a fresh profile with no saved switches."""
        row = lookup(db, user, "feature_control", user.id)
        if row:
            require(not row.quarantined and row.scope_id == str(home))
            self.history.replace(db, user, str(home), row, self._contents(db, user, str(home), row))
        else:
            self.history.add(
                db, user, str(home), uuid4(), "feature_control", {"version": 1}, anchor=user.id
            )

    def compose(self, db, conversation, messages, use_memory, selected=()):
        from ada.feature_generation import compose
        from ada.inner_context import PRODUCERS, gather

        # Grant and prompt selection share one transaction-local read. Publication
        # and the trace write still check fresh state after model execution.
        user = db.get(User, conversation.owner_id)
        if not user or user.deletion_job_id:
            return messages, None
        trace = None
        try:
            state = self.snapshot(db, user, conversation.scope_id)
            if any(x.feature == "trace" and x.effective for x in state.features):
                trace = state.revision
            lines = []
            if use_memory:
                from ada.lexicon import vocabulary

                if any(x.feature == "talk_flow" and x.effective for x in state.features):
                    from ada.talk_flow import hint

                    lines.extend(hint(messages))

                if selected and any(
                    x.feature == "sureness" and x.effective for x in state.features
                ):
                    from ada.sureness import guidance

                    lines.extend(guidance(self, db, user, conversation.scope_id, selected))
                    if any(x.feature == "recall" and x.effective for x in state.features):
                        from ada.recall import pin_note

                        lines.extend(pin_note(self, db, user, conversation.scope_id, selected))

                lines.extend(
                    vocabulary(self, db, user, conversation, messages[-1]["content"], state)
                )
                if any(x.feature == "style" and x.effective for x in state.features):
                    lines.extend(
                        self.methods.context(db, user, conversation, messages[-1]["content"], state)
                    )
                lines.extend(gather(self, db, user, conversation, state, messages[-1]["content"]))
            for item in state.features:
                if item.feature in PRODUCERS:
                    continue
                producer = self.context_producers.get(item.feature)
                if (
                    item.feature == "time_sense"
                    and item.effective
                    and producer == self.time.context
                ):
                    lines.extend(
                        self.time.for_prompt(
                            db, user, conversation, state, include_history=use_memory
                        )
                    )
                elif item.effective and producer and use_memory:
                    lines.extend(producer(db, user, conversation))
            return compose(messages, lines, self.settings.prompt_bytes), trace
        except ServiceError:
            # Optional encrypted material may be locked. Never drop the requested turn.
            return messages, trace

    def prompt(self, principal, cid, body=None):
        with self.locked(principal) as (db, user):
            row = db.scalar(
                select(Conversation).filter_by(owner_id=user.id, id=cid).with_for_update()
            )
            require(row, 404, "conversation_not_found")
            scope = row.scope_id
            owned_scope(db, user.id, scope, lock=True)
            revision = row.revision
            if body is not None:
                require(user.data_epoch == body.epoch)
                operation = str(body.operation_id)
                binding = fingerprint(user, "feature-prompt/" + cid, body)
                prior = lookup(db, user, "feature_prompt_op", operation)
                if prior:
                    saved = protected_value(self.history, db, user, prior)
                    require(saved.binding == binding, 409, "operation_reused")
                    revision = saved.revision
                else:
                    require(body.expected_revision == revision)
                    require(
                        any(f.enabled for f in self.snapshot(db, user, scope).features),
                        409,
                        "choose_space_permissions",
                    )
                    self.chat.upgrade_prompt(
                        user.id, cid, target=FEATURE_PROMPT_VERSION, transaction=db
                    )
                    db.flush()
                    revision = row.revision
                    Records(self.history, db, user, scope).save(
                        "feature_prompt_op",
                        PromptReceipt(
                            binding=binding,
                            revision=revision,
                            sources=[Ref(kind="conversation", id=cid, revision=revision)],
                        ),
                        anchor=operation,
                    )
            return FeaturePromptState(
                conversation_id=cid,
                epoch=user.data_epoch,
                revision=revision,
                enabled=row.prompt_version in (FEATURE_PROMPT_VERSION, IDENTITY_PROMPT_VERSION),
            )

    def _move_home(self, db, user, old, new, control):
        """Re-encrypt consent controls, clock choice and inert receipts, never source data."""
        require(new and old != new and home_for(db, user.id, new), 409, "personal_space_needed")
        if not control:
            return
        require(control.scope_id == old and not control.quarantined)
        rows = list(
            db.scalars(
                select(HistoryRecord)
                .filter_by(owner_id=user.id, scope_id=old)
                .where(
                    HistoryRecord.kind.in_(
                        (
                            "feature_receipt",
                            "owner_clock",
                            "clock_receipt",
                            "lookup_usage",
                            "follow_timing",
                            "shelf_clock",
                        )
                    )
                )
                .order_by(HistoryRecord.id)
            )
        )
        require(not any(r.quarantined for r in rows), 409, "restore_review")
        copies = [
            (
                r.kind,
                r.revision,
                r.anchor,
                protected_value(self.history, db, user, r).model_dump(mode="json"),
            )
            for r in rows
        ]
        self.history.erase(db, user, [control, *rows])
        for kind, revision, anchor, data in copies:
            self.history.add(
                db, user, new, uuid4(), kind, data, anchor=anchor, initial_revision=revision
            )

    def change(self, principal, body):
        key = body.feature
        global_setting = key in PAUSES or key == "freedom"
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
                data = dict(pause_background=True, pause_choices=True, freedom=False)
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
                saved = self._contents(db, user, scope, row)
                grants = set(saved.get("enabled", []))
                managed = set(saved.get("managed", [])) | {key}
                if row and row.quarantined:
                    # A reconfirmation of one setting does not endorse a restored space.
                    managed.update(CATALOG)
                if body.enabled:
                    grants.add(key)
                else:
                    grants.discard(key)
                    if key in {"look_up", "self_study", "documents", "time_sense"}:
                        from ada.look_up import revoke_grant

                        revoke_grant(Records(self.history, db, user, scope))
                grant = dict(version=1, enabled=sorted(grants), managed=sorted(managed))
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
    from ada.activity import activity_routes
    from ada.background import background_routes
    from ada.books import routes as book_routes
    from ada.comparisons import compare_routes
    from ada.customs import custom_routes
    from ada.diagnostics import diagnostic_routes
    from ada.diary import routes as diary_routes
    from ada.drawings import drawing_routes
    from ada.finder import finder_routes
    from ada.followups import routes as follow_routes
    from ada.forget import forget_routes
    from ada.growth import growth_routes
    from ada.ideas import idea_routes
    from ada.initiative import routes
    from ada.interests import routes as interest_routes
    from ada.lexicon import lexicon_routes
    from ada.live_months import months_routes
    from ada.look_up import routes as lookup_routes
    from ada.meanings import meaning_routes
    from ada.memory_changes import change_routes
    from ada.memory_checks import check_routes
    from ada.moves import move_routes
    from ada.music_request import music_routes
    from ada.night_memory import night_routes
    from ada.notebook import routes as notebook_routes
    from ada.opinions import opinion_routes
    from ada.own_promises import commitment_routes
    from ada.patterns import pattern_routes
    from ada.reading_desk import routes as reading_routes
    from ada.recall import recall_routes
    from ada.recall_trial import trial_routes
    from ada.rehearsal import recovery_routes
    from ada.routine_drafts import routine_routes
    from ada.said_by import authorship_routes
    from ada.second_look import judgment_routes
    from ada.sentence_review import sentence_routes
    from ada.shelf import routes as shelf_routes
    from ada.study_desk import routes as desk_routes
    from ada.style_methods import method_routes
    from ada.sureness import sureness_routes
    from ada.time_sense import clock_routes
    from ada.voice_pressure import routes as resource_routes
    from ada.weekly import weekly_routes
    from ada.word_fixes import word_routes
    from ada.workshop import workshop_routes

    api = APIRouter(tags=["Optional features"], responses=errors(401, 404, 409, 410, 422, 503))
    auth = Depends(principal_access(service, current_user))
    routes(api, service, auth)
    diagnostic_routes(api, service, auth)
    move_routes(api, service, auth)
    finder_routes(api, service, auth)
    activity_routes(api, service, auth)
    idea_routes(api, service, auth)
    judgment_routes(api, service, auth)
    authorship_routes(api, service, auth)
    clock_routes(api, service, auth)
    recovery_routes(api, service, auth)
    growth_routes(api, service, auth)
    routine_routes(api, service, auth)
    music_routes(api, service, auth)
    weekly_routes(api, service, auth)
    custom_routes(api, service, auth)
    drawing_routes(api, service, auth)
    shelf_routes(api, service, auth)
    diary_routes(api, service, auth)
    lookup_routes(api, service, auth)
    book_routes(api, service, auth)
    interest_routes(api, service, auth)
    reading_routes(api, service, auth)
    resource_routes(api, service, auth)
    background_routes(api, service, auth)
    workshop_routes(api, service, auth)
    months_routes(api, service, auth)
    compare_routes(api, service, auth)
    opinion_routes(api, service, auth)
    method_routes(api, service, auth)
    commitment_routes(api, service, auth)
    follow_routes(api, service, auth)
    desk_routes(api, service, auth)
    notebook_routes(api, service, auth)
    pattern_routes(api, service, auth)
    trial_routes(api, service, auth)
    night_routes(api, service, auth)
    recall_routes(api, service, auth)
    check_routes(api, service, auth)
    sureness_routes(api, service, auth)
    change_routes(api, service, auth)
    forget_routes(api, service, auth)
    lexicon_routes(api, service, auth)
    meaning_routes(api, service, auth)
    word_routes(api, service, auth)
    sentence_routes(api, service, auth)

    @api.get("/v1/me/features", response_model=FeatureState)
    def get_features(scope_id: UUID | None = None, principal=auth):
        scope = str(scope_id) if scope_id else None
        with service.locked(principal, scope) as (db, user):
            return service.snapshot(db, user, scope)

    path = "/v1/conversations/{conversation_id}/feature-prompt"

    @api.get(path, response_model=FeaturePromptState)
    def read_feature_prompt(conversation_id: UUID, principal=auth):
        return service.prompt(principal, str(conversation_id))

    @api.put(path, response_model=FeaturePromptState)
    def enable_feature_prompt(conversation_id: UUID, body: FeatureWrite, principal=auth):
        return service.prompt(principal, str(conversation_id), body)

    @api.put("/v1/me/features", response_model=FeatureReceipt)
    def put_feature(body: FeatureChoice, principal=auth):
        result = service.change(principal, body)
        if (body.feature in PAUSES and body.enabled) or (
            body.feature not in PAUSES and not body.enabled
        ):
            service.idle.activity(principal.owner)
            if body.feature != "pause_background":
                service.generation.cancel(principal.owner)
        return result

    return api
