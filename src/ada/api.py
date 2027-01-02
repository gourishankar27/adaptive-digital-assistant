import json
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi import Request as HttpRequest
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import case, select, text
from sqlalchemy.exc import SQLAlchemyError

from ada.agent_api import agent_router
from ada.agent_provider import agent_provider
from ada.agents import AgentService, UnavailableAgentProvider
from ada.config import Settings
from ada.consolidation import ConsolidationService, UnavailableConsolidator
from ada.consolidation_api import consolidation_router
from ada.consolidation_provider import OllamaConsolidator
from ada.contracts import (
    CapabilitiesOutput,
    ConversationOutput,
    ErrorOutput,
    EventOutput,
    LiveOutput,
    PersonalityOutput,
    PromptUpgradeOutput,
    ReadyOutput,
    UserOutput,
    ValidationErrorOutput,
)
from ada.curiosity import CuriosityService
from ada.curiosity_api import curiosity_router
from ada.db import connect
from ada.deletion import DeletionService
from ada.document_api import document_router
from ada.documents import MAX_UPLOAD_BYTES
from ada.entity_api import entity_router
from ada.evidence import public_source_version, validate_text
from ada.expression_api import expression_router
from ada.expression_contracts import POLICY_VERSION as EXPRESSION_POLICY_VERSION
from ada.extraction import OllamaExtractor
from ada.learning import LearningService
from ada.learning_api import learning_router
from ada.learning_contracts import VERSION as LEARNING_VERSION
from ada.learning_contracts import ContinuityCard
from ada.login_api import login_router
from ada.memory import (
    ClaimInput,
    ClaimOutput,
    DatedClaimOutput,
    MemoryService,
    NoteInput,
    SourceVersionOutput,
    SpokenSourceOutput,
    SupersedeInput,
    Timestamp,
    owned_scope,
    public_claim,
    time_ms,
)
from ada.models import (
    Claim,
    Conversation,
    Event,
    Personality,
    Request,
    RetrievalTrace,
    Scope,
    SourceVersion,
    User,
)
from ada.monitoring import Monitoring, admin_router
from ada.passwords import PasswordSessions
from ada.personality import IDENTITY_PROMPT_VERSION, PROMPT_VERSION, build_prompt
from ada.proposal_api import proposal_router
from ada.proposals import ProposalService
from ada.providers import chat_provider
from ada.quality_api import quality_router
from ada.reflection import ReflectionService
from ada.reflection_api import reflection_router
from ada.reflection_provider import OllamaReflectionProvider
from ada.research import ResearchService
from ada.research_api import research_router
from ada.retrieval import (
    CitationOutput,
    DocumentCitationOutput,
    RetrievalOutput,
    RetrieveInput,
    lock_scope_for_retrieval,
    plan_query,
    public_trace,
    retrieve,
)
from ada.schedule_api import schedule_router
from ada.scheduling import SchedulingService
from ada.schema import SCHEMA_HEAD
from ada.security import CredentialService
from ada.security_api import security_router
from ada.security_gate import SecurityGate, SecurityMiddleware
from ada.semantic import RebuildOutput
from ada.service import ChatService, ServiceError, public_request
from ada.stream_provider import StreamingOllamaProvider
from ada.streaming import StreamingService
from ada.version import __version__
from ada.web_broker import DockerWebBroker, UnavailableWebBroker


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*")
    @classmethod
    def valid_text(cls, value):
        return validate_text(value)


class PersonalityInput(StrictInput):
    name: str = Field(default="ADA", min_length=1, max_length=40, pattern=r"^[\w .-]+$")
    style: Literal["direct", "conversational", "formal"] = "conversational"
    warmth: Literal["reserved", "warm"] = "warm"
    detail: Literal["concise", "balanced", "detailed"] = "balanced"


class ConversationInput(StrictInput):
    personality_id: UUID
    prompt_version: Literal["ada-baseline-v4", "ada-baseline-v6"] = PROMPT_VERSION
    title: str = Field(default="New conversation", min_length=1, max_length=120)
    scope_id: UUID | None = None


class ScopeInput(StrictInput):
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["personal", "project"] = "project"


class ScopeOutput(BaseModel):
    id: UUID
    name: str
    kind: Literal["personal", "project"]
    created_at: Timestamp


def public_conversation(row):
    return {
        "id": row.id,
        "title": row.title,
        "scope_id": row.scope_id,
        "scope_kind": row.scope_kind,
        "personality": row.personality_snapshot,
        "prompt_version": row.prompt_version,
        "revision": row.revision,
        "created_at": row.created_at,
    }


def public_scope(row):
    return {"id": row.id, "name": row.name, "kind": row.kind, "created_at": row.created_at}


class ChatInput(StrictInput):
    request_id: UUID
    content: str = Field(min_length=1, max_length=4000)
    as_of: AwareDatetime | None = None
    use_memory: bool = Field(default=True, strict=True)
    use_documents: bool = Field(default=False, strict=True)

    @field_validator("as_of")
    @classmethod
    def millisecond_time(cls, value):
        if value is not None:
            time_ms(value)
        return value

    @field_validator("content")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("content must not be blank")
        return value


class RequestOutput(BaseModel):
    input_trust: Literal["user_explicit", "spoken_unreviewed"] = "user_explicit"
    request_id: UUID
    conversation_id: UUID
    status: Literal["running", "completed", "failed"]
    response: str | None
    error_code: str | None
    attempt: int
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    citations: list[CitationOutput]
    document_citations: list[DocumentCitationOutput] = Field(default_factory=list)
    citation_warnings: list[str]
    continuity_citations: list[ContinuityCard] = Field(default_factory=list)


class TraceOutput(RetrievalOutput):
    input_trust: Literal["user_explicit", "spoken_unreviewed"] = "user_explicit"
    request_id: UUID
    conversation_id: UUID
    created_at: Timestamp


def error_responses(*statuses):
    """Describe implemented failures without changing exception handlers."""
    statuses = set(statuses) | {408, 410, 413, 415, 429, 503}
    return {
        status: {
            "model": ValidationErrorOutput if status == 422 else ErrorOutput,
            "description": "Sanitized validation issues or error code; input is omitted"
            if status == 422
            else "Sanitized error code",
        }
        for status in statuses
    }


def create_app(settings=None, provider=None, sessions=None):
    settings = settings or Settings()
    engine = None
    if sessions is None:
        engine, sessions = connect(settings.database_url)
    provider = provider or chat_provider(settings)
    service = ChatService(sessions, provider, settings)
    memory = MemoryService(sessions)

    @asynccontextmanager
    async def lifespan(_):
        try:
            app.state.streaming.recover()
        except SQLAlchemyError:
            pass  # Readiness reports an unavailable/unmigrated database; no fabricated recovery.
        if settings.consolidation_worker_enabled:
            app.state.consolidation.start()
        if settings.scheduler_enabled:
            app.state.scheduling.start()
        app.state.deletion.start()
        try:
            yield
        finally:
            app.state.reflection.stop()
            app.state.features.background.stop()
            app.state.features.readings.stop()
            app.state.speech.close()
            app.state.laptop_voice.close()
            app.state.streaming.stop()
            app.state.consolidation.stop()
            app.state.scheduling.stop()
            app.state.deletion.stop()
            if settings.ollama_release_on_shutdown and isinstance(
                provider, StreamingOllamaProvider
            ):
                from ada.residency import release_idle

                app.state.model_release_status = release_idle(
                    settings, service.capacity, provider.transport
                )
            if engine is not None:
                engine.dispose()

    app = FastAPI(
        title="ADA",
        version=__version__,
        lifespan=lifespan,
        description="Scoped memory retrieval, cited chat, durable evidence traces and explicitly granted admin monitoring.",
    )
    app.state.sessions, app.state.chat, app.state.memory = sessions, service, memory
    app.state.security = CredentialService(sessions, settings)
    app.state.passwords = PasswordSessions(sessions, settings)
    app.state.security.passwords = app.state.passwords
    app.state.research = ResearchService(
        sessions,
        provider,
        service.capacity,
        DockerWebBroker(settings.web_broker_manifest)
        if settings.web_research_enabled and settings.web_broker_manifest
        else UnavailableWebBroker(),
        prompt_bytes=settings.prompt_bytes,
        operator_contact=settings.web_operator_contact,
    )
    app.state.curiosity = CuriosityService(sessions, service)
    app.state.scheduling = SchedulingService(sessions, settings, app.state.curiosity)
    service.scheduling = app.state.scheduling
    service.curiosity = app.state.curiosity
    app.state.security_gate = SecurityGate(settings)
    app.state.deletion = DeletionService(sessions, settings, app.state.security_gate)
    app.add_middleware(
        SecurityMiddleware, credentials=app.state.security, gate=app.state.security_gate
    )
    app.state.streaming = StreamingService(service)
    app.state.expression = service.expression
    if settings.provider == "asu":
        from ada.asu import AsuConsolidator, AsuExtractor, AsuReflection

        extractor, consolidator = AsuExtractor(settings), AsuConsolidator(settings)
    elif settings.provider == "ollama":
        extractor, consolidator = OllamaExtractor(settings), OllamaConsolidator(settings)
    else:
        extractor, consolidator = provider, UnavailableConsolidator()
    app.state.proposals = ProposalService(sessions, extractor, service.capacity)
    app.state.agents = AgentService(sessions, agent_provider(settings), service.capacity)
    app.state.agents.optional_prompt = bool(settings.feature_names)
    app.state.consolidation = ConsolidationService(
        sessions,
        consolidator,
        app.state.proposals,
        service.capacity,
    )
    app.state.reflection = ReflectionService(
        sessions, settings, app.state.scheduling, app.state.consolidation, service
    )
    if settings.provider == "ollama" and settings.reflection_model_digest:
        app.state.reflection.provider = OllamaReflectionProvider(settings)
    elif settings.provider == "asu":
        app.state.reflection.provider = AsuReflection(settings)
    app.state.scheduling.idle_dispatch = app.state.reflection.queue_once
    app.state.consolidation.idle_work = app.state.reflection.run_once
    service.reflection = app.state.reflection
    from ada.work import WorkService

    app.state.work = WorkService(sessions, app.state.scheduling, app.state.proposals)
    from ada.edge import EdgeService

    app.state.edge = EdgeService(sessions, settings, app.state.scheduling, app.state.work)
    from ada.pdf_sandbox import DockerPdfParser
    from ada.pdf_service import PdfService

    app.state.pdfs = PdfService(
        sessions,
        DockerPdfParser(settings.pdf_parser_manifest if settings.pdf_ingestion_enabled else None),
    )
    app.state.learning = LearningService(
        sessions, app.state.proposals, app.state.consolidation, settings.learning_threshold
    )
    service.learning = app.state.learning

    @app.middleware("http")
    async def monitoring_cache(request: HttpRequest, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/v1/admin/") or (
            request.url.path.startswith("/v1/")
            and (
                "/speech/" in request.url.path
                or "/edge/" in request.url.path
                or "/document-" in request.url.path
                or "/documents" in request.url.path
                or "/reading" in request.url.path
                or "/semantic-index/" in request.url.path
                or "/memory-proposals" in request.url.path
                or "/memory-extractions" in request.url.path
                or "/memory-reviews" in request.url.path
                or "/agent-" in request.url.path
                or "/research-" in request.url.path
                or "/curiosity" in request.url.path
                or "/tool-receipts" in request.url.path
                or request.url.path == "/v1/tools"
                or "/episodes" in request.url.path
                or "/episode-contexts" in request.url.path
                or "/consolidation-jobs" in request.url.path
                or "/expression" in request.url.path
                or "/preferences/" in request.url.path
                or "/learning" in request.url.path
                or "/stream" in request.url.path
                or request.url.path.endswith("/cancel")
            )
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(SQLAlchemyError)
    def database_error(request: HttpRequest, exc: SQLAlchemyError):
        # Do not echo SQL parameters, credential hashes or connection strings.
        return JSONResponse(status_code=503, content={"detail": "database_not_ready"})

    @app.exception_handler(ServiceError)
    async def service_error(_: HttpRequest, exc: ServiceError):
        headers = {"Retry-After": "3"} if exc.status == 503 else None
        return JSONResponse(status_code=exc.status, content={"detail": exc.code}, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: HttpRequest, exc: RequestValidationError):
        # Avoid echoing private input. ASCII JSON also handles deliberately
        # malformed Unicode keys/values without turning validation into a 500.
        errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return Response(
            status_code=422,
            media_type="application/json",
            content=json.dumps({"detail": errors}, ensure_ascii=True),
        )

    bearer = HTTPBearer(auto_error=False)
    cookie_auth = APIKeyCookie(name="__Host-ada-access", auto_error=False)

    def current_user(
        request: HttpRequest,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        cookie: Annotated[str | None, Depends(cookie_auth)],
    ):
        principal = request.scope.get("ada.principal")
        if principal is not None:
            if app.state.security.current(principal):
                from ada.background import interactive

                if interactive(request):
                    app.state.features.background.activity(principal.owner)
                return principal.owner
            raise HTTPException(401, "invalid_token")
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                401, "authentication_required", headers={"WWW-Authenticate": "Bearer"}
            )
        if len(credentials.credentials) > 200:
            raise HTTPException(401, "invalid_token")
        owner = app.state.security.authenticate(credentials.credentials).owner
        from ada.background import interactive

        if interactive(request):
            app.state.features.background.activity(owner)
        return owner

    app.state.admin = Monitoring(sessions, settings, provider, service)
    app.include_router(login_router(app.state.passwords, current_user, error_responses))
    app.include_router(quality_router(service, sessions, current_user, error_responses))
    app.include_router(
        research_router(app.state.research, app.state.security, current_user, error_responses)
    )
    app.include_router(
        curiosity_router(app.state.curiosity, app.state.security, current_user, error_responses)
    )
    app.include_router(admin_router(app.state.admin, current_user))
    app.include_router(schedule_router(app.state.scheduling, current_user, error_responses))
    from ada.work_api import work_router

    app.include_router(work_router(app.state.work, current_user, error_responses))
    from ada.journal import Journal
    from ada.journal_api import journal_router

    app.state.journal = Journal(app.state.scheduling, settings)
    app.state.deletion.journal = app.state.journal
    app.include_router(journal_router(app.state.journal, current_user, error_responses))
    from ada.private_history import PrivateHistory, history_router

    app.state.private_history = PrivateHistory(app.state.scheduling, settings, app.state.journal)
    app.include_router(history_router(app.state.private_history, current_user, error_responses))
    from ada.features import FeatureService, feature_router

    app.state.features = FeatureService(app.state.private_history, service)
    app.state.features.research = app.state.research
    app.state.features.security = app.state.security
    background = app.state.features.background
    app.state.consolidation.idle_work = lambda: (
        app.state.reflection.run_once() or background.scheduled()
    )
    app.state.scheduling.features = app.state.features
    app.state.features.work = app.state.work
    service.features = app.state.features
    app.state.learning.features = app.state.features
    app.include_router(feature_router(app.state.features, current_user, error_responses))
    from ada.chat_library import router as chat_library_router

    app.include_router(chat_library_router(app, service, sessions, settings, current_user))
    from ada.speech_http import Speech, speech_router

    app.state.speech = Speech(app.state.private_history)
    app.include_router(speech_router(app.state.speech, current_user, error_responses))
    from ada.laptop_voice import PROTOCOL as LAPTOP_VOICE
    from ada.laptop_voice import LaptopVoice, laptop_voice_router

    app.state.laptop_voice = LaptopVoice(settings.breeze_folder)
    from ada.voice_pressure import attach

    attach(app.state.features, app.state.laptop_voice)
    app.state.features.health.voice = app.state.laptop_voice
    app.include_router(laptop_voice_router(app.state.laptop_voice, current_user, error_responses))
    from ada.coaching import Coach, coaching_router

    app.state.coaching = Coach(app.state.work, settings)
    app.state.coaching.initiative = app.state.features.initiative
    app.state.features.coach = app.state.coaching
    app.include_router(coaching_router(app.state.coaching, current_user, error_responses))
    from ada.edge_api import edge_router

    app.include_router(edge_router(app.state.edge, current_user, error_responses))
    app.include_router(reflection_router(app.state.reflection, current_user, error_responses))
    app.include_router(document_router(sessions, current_user, error_responses))
    from ada.pdf_api import pdf_router

    app.include_router(
        pdf_router(app.state.pdfs, sessions, current_user, app.state.scheduling, error_responses)
    )
    app.include_router(entity_router(sessions, current_user, error_responses))
    app.include_router(proposal_router(app.state.proposals, current_user, error_responses))
    app.include_router(agent_router(app.state.agents, current_user, error_responses))
    app.include_router(consolidation_router(app.state.consolidation, current_user, error_responses))
    app.include_router(expression_router(app.state.expression, current_user, error_responses))
    app.include_router(learning_router(app.state.learning, current_user, error_responses))
    app.include_router(
        security_router(
            app.state.security,
            app.state.deletion,
            app.state.security_gate,
            current_user,
            error_responses,
        )
    )
    from ada.stream_api import stream_router

    app.include_router(
        stream_router(app.state.streaming, current_user, error_responses, ChatInput, RequestOutput)
    )
    from ada.observations import Observations, observation_router

    app.state.observations = Observations(app.state.scheduling, settings)
    app.include_router(observation_router(app.state.observations, current_user, error_responses))
    from ada.bedtime import Bedtime, bedtime_router

    app.state.bedtime = Bedtime(app.state.scheduling, settings, app.state.observations)
    app.include_router(bedtime_router(app.state.bedtime, current_user, error_responses))
    from ada.connected import Connected, connected_router

    app.state.connected = Connected(app.state.scheduling, settings)
    app.state.features.connected = app.state.connected
    app.include_router(connected_router(app.state.connected, current_user, error_responses))
    from ada.temporary import Temporary, temporary_router

    app.state.temporary = Temporary(app.state.connected)
    app.include_router(temporary_router(app.state.temporary, current_user, error_responses))
    from ada.calendar_ask import PLAN_SECONDS, CalendarAsk, ask_router

    app.state.calendar_ask = CalendarAsk(
        app.state.temporary,
        agent_provider(settings, max_seconds=PLAN_SECONDS),
        service.capacity,
    )
    app.include_router(ask_router(app.state.calendar_ask, current_user, error_responses))
    from ada.reminder_ask import ReminderAsks, reminder_router

    app.state.reminder_ask = ReminderAsks(
        app.state.scheduling, app.state.calendar_ask.provider, service.capacity
    )
    app.include_router(reminder_router(app.state.reminder_ask, current_user, error_responses))
    from ada.mail import mail_router

    app.include_router(mail_router(app.state.temporary, current_user, error_responses))
    from ada.mail_ask import MailAsk, mail_ask_router

    app.state.mail_ask = MailAsk(
        app.state.temporary, app.state.calendar_ask.provider, service.capacity
    )
    app.include_router(mail_ask_router(app.state.mail_ask, current_user, error_responses))
    from ada.calendar_changes import change_router

    app.include_router(change_router(app.state.temporary, current_user, error_responses))
    from ada.event_creation import creation_router

    app.include_router(creation_router(app.state.temporary, current_user, error_responses))
    from ada.modes import mode_router
    from ada.outreach import Outreach, outreach_router

    app.state.outreach = Outreach(app.state.scheduling, settings)
    app.state.outreach.initiative = app.state.features.initiative
    app.state.features.outreach = app.state.outreach
    app.include_router(outreach_router(app.state.outreach, current_user, error_responses))
    app.include_router(mode_router(app.state.outreach, current_user, error_responses))
    from ada.promises import promise_router

    notices = settings.provider in {"asu", "ollama"}
    if notices:
        app.state.outreach.reader = app.state.calendar_ask.provider
        app.state.outreach.capacity = service.capacity
    app.include_router(promise_router(app.state.outreach, current_user, error_responses))
    from ada.station import Broker, station_router

    app.state.station = Broker(app.state.scheduling, settings)
    app.include_router(station_router(app.state.station, current_user, error_responses))
    from ada.clips import reminders
    from ada.personal import Personal, personal_router

    app.state.personal = Personal(app.state.scheduling, settings)
    app.state.personal.outreach = app.state.outreach
    app.state.outreach.future = lambda db, user, scope, at: reminders(
        app.state.personal, db, user, scope, at
    )
    app.include_router(personal_router(app.state.personal, current_user, error_responses))
    from ada.study import Study, study_router

    app.state.study = Study(app.state.scheduling, settings)
    app.state.features.study = app.state.study
    app.state.study.outreach = app.state.outreach
    app.include_router(study_router(app.state.study, current_user, error_responses))
    from ada.frame import Frames, frame_router

    app.state.frames = Frames(app.state.scheduling, settings, service.capacity)
    app.include_router(frame_router(app.state.frames, current_user, error_responses))
    from ada.life import Life, life_router

    app.state.life = Life(app.state.scheduling, settings)
    app.state.life.notes = app.state.private_history
    app.state.life.personal = app.state.personal
    app.state.life.sensors = app.state.observations
    if notices:
        for writer in (app.state.life, app.state.study, app.state.coaching):
            writer.writer, writer.capacity = app.state.calendar_ask.provider, service.capacity
    app.include_router(life_router(app.state.life, current_user, error_responses))
    from ada.spoken import HandsFree, spoken_router

    app.state.hands_free = HandsFree(app.state.streaming, app.state.scheduling, settings)
    app.include_router(spoken_router(app.state.hands_free, current_user, error_responses))
    from ada.voice import VoiceService
    from ada.voice_api import voice_router

    app.state.voice = VoiceService(app.state.streaming)
    app.include_router(voice_router(app.state.voice, current_user, error_responses, ChatInput))

    def owned_conversation(db, owner, conversation_id):
        row = db.scalar(
            select(Conversation).where(
                Conversation.id == str(conversation_id), Conversation.owner_id == owner
            )
        )
        if row is None:
            raise HTTPException(404, "conversation_not_found")
        return row

    @app.get("/health/live", response_model=LiveOutput)
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", response_model=ReadyOutput, responses={503: {"model": ErrorOutput}})
    def ready():
        try:
            with sessions() as db:
                version = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                if version != SCHEMA_HEAD:
                    raise RuntimeError("schema mismatch")
        except Exception:
            raise HTTPException(503, "database_not_ready") from None
        return {"status": "ready", "schema": version}

    @app.get("/v1/me", response_model=UserOutput, responses=error_responses(401))
    def me(owner: str = Depends(current_user)):
        with sessions() as db:
            row = db.get(User, owner)
            return {"id": row.id, "name": row.name, "data_epoch": row.data_epoch}

    @app.get("/v1/capabilities", response_model=CapabilitiesOutput, responses=error_responses(401))
    def capabilities(owner: str = Depends(current_user)):
        return {
            "conversation_library": "ada-conversations-v1"
            if settings.conversation_controls_enabled
            else "disabled",
            "space_management": settings.conversation_controls_enabled,
            "tool_history_removal": settings.conversation_controls_enabled,
            "adaptive_tone": settings.adaptive_tone,
            "answer_quality": "ada-quality-context-v1",
            "calendar_windows": "ada-time-window-v1",
            "quality_prompt_version": "ada-baseline-v5",
            "identity_prompt_version": IDENTITY_PROMPT_VERSION,
            "new_chat_prompt_version": IDENTITY_PROMPT_VERSION,
            "device_credentials": "ada-device-credentials-v1",
            "web_research": "ada-web-research-v1"
            if app.state.research.broker.available
            else "disabled",
            "curiosity_protocol": "ada-curiosity-v1",
            "curiosity_notifications": False,
            "scheduling_protocol": "ada-scheduling-v1",
            "reflection_protocol": "ada-reflection-v1",
            "playback_protocol": "ada-speech-v1"
            if app.state.speech.available("laptop_playback")
            else "disabled",
            "laptop_voice": LAPTOP_VOICE if app.state.laptop_voice.available() else "disabled",
            "speech_protocol": "ada-speech-v1"
            if app.state.speech.available("laptop_speech")
            else "disabled",
            "history_protocol": "ada-history-v1"
            if settings.private_history_enabled
            else "disabled",
            "journal_protocol": "ada-journal-v1" if settings.journal_root else "disabled",
            "work_protocol": "ada-work-v1",
            "goal_coaching": "goal_coaching_v1" if settings.coaching_enabled else "disabled",
            "scheduling_background_push": False,
            "reminder_suggestions": "ada-reminder-ask-v1"
            if settings.provider in {"asu", "ollama"}
            else "disabled",
            "web_search": "wikimedia-rest-v1"
            if app.state.research.broker.available and settings.web_operator_contact
            else "disabled",
            "private_deletion": "ada-private-deletion-v1",
            "stream_protocol": "ada-stream-v1" if app.state.streaming.available else "unsupported",
            "generation_cancellation": app.state.streaming.available,
            "voice_input": "ada-reviewed-voice-v1"
            if app.state.streaming.available
            else "unsupported",
            "long_voice_input": "ada-long-reviewed-voice-v1"
            if app.state.streaming.available
            else "unsupported",
            "observation_protocol": "ada-observations-v1"
            if settings.observations_enabled
            else "disabled",
            "automatic_observations": settings.automatic_observations
            and settings.observations_enabled,
            "bedtime_protocol": "ada-bedtime-v1" if settings.bedtime_enabled else "disabled",
            "connected_protocol": "ada-connected-v1" if settings.connected_enabled else "disabled",
            "calendar_creation": settings.connected_enabled and settings.calendar_creation_enabled,
            "outreach_protocol": "ada-outreach-v1" if settings.outreach_enabled else "disabled",
            "promise_suggestions": "ada-promise-notice-v1" if notices else "disabled",
            "outreach_notifications": settings.outreach_enabled and settings.outreach_notifications,
            "station_protocol": "ada-station-v1" if settings.station_enabled else "disabled",
            "station_measure": settings.station_enabled and settings.station_measure,
            "calendar_changes": settings.connected_enabled
            and settings.calendar_creation_enabled
            and settings.calendar_changes_enabled,
            "gmail_read": settings.connected_enabled and settings.gmail_enabled,
            "mail_questions": "ada-mail-ask-v1"
            if notices and settings.connected_enabled and settings.gmail_enabled
            else "disabled",
            "station_projects": settings.station_enabled and settings.station_projects,
            "station_github": settings.station_enabled
            and settings.station_projects
            and settings.station_github,
            "calendar_deletion": settings.connected_enabled
            and settings.calendar_creation_enabled
            and settings.calendar_changes_enabled
            and settings.calendar_deletion_enabled,
            "outreach_context": settings.outreach_enabled and settings.outreach_context,
            "outreach_focus": settings.outreach_enabled and settings.outreach_focus,
            "personal_protocol": "ada-personal-v1" if app.state.personal.active() else "disabled",
            "speaker_check": app.state.personal.available("speaker"),
            "energy_checkins": settings.energy_checkins,
            "voice_mood": app.state.personal.available("tone"),
            "future_clips": app.state.personal.available("clips"),
            "study_questions": "ada-study-writer-v1"
            if notices and settings.study_enabled
            else "disabled",
            "coaching_steps": "ada-coach-steps-v1"
            if app.state.coaching.writer is not None and settings.coaching_enabled
            else "disabled",
            "study_protocol": "ada-study-v1" if settings.study_enabled else "disabled",
            "selection_protocol": "ada-selection-v1" if settings.debug_selection else "disabled",
            "debate_protocol": "ada-debate-v1" if settings.debate else "disabled",
            "frame_protocol": app.state.frames.protocol,
            "recap_writing": "ada-recap-writer-v1"
            if notices and app.state.life.available("life")
            else "disabled",
            "life_protocol": "ada-life-v1" if app.state.life.available("life") else "disabled",
            "hands_free_voice": "ada-hands-free-v1"
            if settings.hands_free_enabled and app.state.streaming.available
            else "disabled",
            "voice_audio_uploads": False,
            "interaction_learning": LEARNING_VERSION,
            "interaction_preferences": "explicit_settings_v1",
            "session_expression": EXPRESSION_POLICY_VERSION,
            "automatic_affect_inference": False,
            "api_version": "v1",
            "episodes": "source_linked_v1",
            "consolidation_jobs": "bounded_jobs_v1",
            "consolidation_generation": app.state.consolidation.generation_available,
            "consolidation_worker": settings.consolidation_worker_enabled,
            "agent_tools": "approval_read_only_v1"
            if not isinstance(app.state.agents.provider, UnavailableAgentProvider)
            else "unsupported",
            "agent_protocol": "ada-agent-v1",
            "agent_registry": ["calculator", "memory_lookup", "source_lookup"],
            "memory_proposals": "selected_sources_v1",
            "memory_review": True,
            "memory_provenance": "review-v1",
            "semantic_retrieval": service.semantic.enabled,
            "semantic_state": service.semantic.last_state
            if service.semantic.enabled
            else "disabled",
            "admin_monitoring": True,
            "document_ingestion": "text_markdown_v1",
            "device_draft_sync": "ada-device-drafts-v1"
            if settings.edge_draft_sync_enabled
            else "disabled",
            "pdf_ingestion": "ada-text-pdf-v1" if app.state.pdfs.parser.available else "disabled",
            "document_uploads": True,
            "document_retrieval": True,
            "document_citations": True,
            "document_max_bytes": MAX_UPLOAD_BYTES,
            "scoped_entities": True,
            "entity_resolution": "explicit_aliases_v1",
            "entity_writes": True,
            "chat": True,
            "streaming": app.state.streaming.available,
            "tools": False,
            "structured_memory": True,
            "memory_writes": "explicit_user_assertions",
            "memory_in_chat": True,
            "memory_retrieval": "full_text_and_subject",
            "memory_citations": True,
            "retrieval_traces": True,
            "chat_prompt_version": PROMPT_VERSION,
            "automatic_memory_extraction": False,
            "historical_memory_queries": True,
            "private_project_scopes": True,
            "shared_scopes": False,
            "edge_inference": False,
            "personality_isolation": True,
            "authority": "server",
            "provider": provider.id,
            "model": provider.model,
        }

    @app.post(
        "/v1/personalities",
        status_code=201,
        response_model=PersonalityOutput,
        responses=error_responses(401, 422),
    )
    def create_personality(body: PersonalityInput, owner: str = Depends(current_user)):
        with sessions.begin() as db:
            row = Personality(owner_id=owner, **body.model_dump())
            db.add(row)
            db.flush()
            return {"id": row.id, **body.model_dump()}

    @app.get(
        "/v1/personalities",
        response_model=list[PersonalityOutput],
        responses=error_responses(401, 422),
    )
    def personalities(
        owner: str = Depends(current_user),
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as db:
            rows = db.scalars(
                select(Personality)
                .where(Personality.owner_id == owner)
                .order_by(Personality.created_at, Personality.id)
                .limit(limit)
                .offset(offset)
            )
            return [
                {
                    "id": p.id,
                    "name": p.name,
                    "style": p.style,
                    "warmth": p.warmth,
                    "detail": p.detail,
                }
                for p in rows
            ]

    @app.post(
        "/v1/conversations",
        status_code=201,
        response_model=ConversationOutput,
        responses=error_responses(401, 404, 422),
    )
    def create_conversation(body: ConversationInput, owner: str = Depends(current_user)):
        with sessions.begin() as db:
            personality = db.scalar(
                select(Personality).where(
                    Personality.id == str(body.personality_id), Personality.owner_id == owner
                )
            )
            if personality is None:
                raise HTTPException(404, "personality_not_found")
            snapshot = {k: getattr(personality, k) for k in ("name", "style", "warmth", "detail")}
            if body.scope_id:
                scope = owned_scope(db, owner, str(body.scope_id))
            else:
                scope = Scope(owner_id=owner, kind="personal", name=body.title)
                db.add(scope)
                db.flush()
            row = Conversation(
                owner_id=owner,
                personality_id=personality.id,
                scope_id=scope.id,
                scope_kind=scope.kind,
                title=body.title,
                personality_snapshot=snapshot,
                system_prompt=build_prompt(snapshot, version=body.prompt_version),
                prompt_version=body.prompt_version,
            )
            db.add(row)
            db.flush()
            service.expression.bind_new(db, row)
            return public_conversation(row)

    @app.get(
        "/v1/conversations",
        response_model=list[ConversationOutput],
        responses=error_responses(401, 422),
    )
    def conversations(
        owner: str = Depends(current_user),
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as db:
            rows = db.scalars(
                select(Conversation)
                .where(Conversation.owner_id == owner)
                .order_by(Conversation.created_at, Conversation.id)
                .limit(limit)
                .offset(offset)
            )
            return [public_conversation(c) for c in rows]

    @app.get(
        "/v1/conversations/{conversation_id}",
        response_model=ConversationOutput,
        responses=error_responses(401, 404, 422),
    )
    def conversation(conversation_id: UUID, owner: str = Depends(current_user)):
        with sessions() as db:
            return public_conversation(owned_conversation(db, owner, conversation_id))

    @app.post(
        "/v1/conversations/{conversation_id}/prompt-upgrade",
        response_model=PromptUpgradeOutput,
        responses=error_responses(401, 404, 409, 422),
    )
    def upgrade_prompt(conversation_id: UUID, owner: str = Depends(current_user)):
        return service.upgrade_prompt(owner, str(conversation_id))

    @app.get(
        "/v1/conversations/{conversation_id}/events",
        response_model=list[EventOutput],
        responses=error_responses(401, 404, 422),
    )
    def events(
        conversation_id: UUID,
        owner: str = Depends(current_user),
        limit: int = Query(100, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as db:
            owned_conversation(db, owner, conversation_id)
            rows = db.execute(
                select(Event, Request.status)
                .join(
                    Request, (Request.owner_id == Event.owner_id) & (Request.id == Event.request_id)
                )
                .where(Event.owner_id == owner, Event.conversation_id == str(conversation_id))
                .order_by(Request.created_at, Request.id, case((Event.role == "user", 0), else_=1))
                .limit(limit)
                .offset(offset)
            )
            return [
                {
                    "id": e.id,
                    "role": e.role,
                    "content": e.content,
                    "trust_class": e.trust_class,
                    "request_id": e.request_id,
                    "request_status": status,
                    "created_at": e.created_at,
                    "source_version_id": e.id,
                }
                for e, status in rows
            ]

    @app.post(
        "/v1/conversations/{conversation_id}/messages",
        response_model=RequestOutput,
        responses=error_responses(401, 404, 409, 413, 422, 502, 503),
    )
    def chat(conversation_id: UUID, body: ChatInput, owner: str = Depends(current_user)):
        return service.chat(
            owner,
            str(conversation_id),
            str(body.request_id),
            body.content,
            as_of=body.as_of,
            use_memory=body.use_memory,
            use_documents=body.use_documents,
        )

    @app.get(
        "/v1/requests/{request_id}",
        response_model=RequestOutput,
        responses=error_responses(401, 404, 422),
    )
    def request_status(request_id: UUID, owner: str = Depends(current_user)):
        with sessions() as db:
            row = db.get(Request, (owner, str(request_id)))
            if row is None:
                raise HTTPException(404, "request_not_found")
            return public_request(row, db.get(RetrievalTrace, (owner, str(request_id))))

    @app.get(
        "/v1/requests/{request_id}/retrieval",
        response_model=TraceOutput,
        responses=error_responses(401, 404, 422),
    )
    def request_retrieval(request_id: UUID, owner: str = Depends(current_user)):
        with sessions() as db:
            row = db.get(Request, (owner, str(request_id)))
            if row is None:
                raise HTTPException(404, "request_not_found")
            trace = db.get(RetrievalTrace, (owner, str(request_id)))
            if trace is None:
                raise HTTPException(404, "retrieval_trace_unavailable")
            return public_trace(trace) | {
                "input_trust": trace.plan.get("input_trust", "user_explicit")
            }

    @app.post(
        "/v1/scopes",
        status_code=201,
        response_model=ScopeOutput,
        responses=error_responses(401, 422),
    )
    def create_scope(body: ScopeInput, owner: str = Depends(current_user)):
        with sessions.begin() as db:
            row = Scope(owner_id=owner, **body.model_dump())
            db.add(row)
            db.flush()
            return public_scope(row)

    @app.get("/v1/scopes", response_model=list[ScopeOutput], responses=error_responses(401, 422))
    def scopes(
        owner: str = Depends(current_user),
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as db:
            rows = db.scalars(
                select(Scope)
                .where(Scope.owner_id == owner)
                .order_by(Scope.created_at, Scope.id)
                .limit(limit)
                .offset(offset)
            )
            return [public_scope(row) for row in rows]

    @app.get(
        "/v1/scopes/{scope_id}",
        response_model=ScopeOutput,
        responses=error_responses(401, 404, 422),
    )
    def scope(scope_id: UUID, owner: str = Depends(current_user)):
        with sessions() as db:
            return public_scope(owned_scope(db, owner, str(scope_id)))

    @app.post(
        "/v1/scopes/{scope_id}/retrieve",
        response_model=RetrievalOutput,
        responses=error_responses(401, 404, 422),
    )
    def retrieve_memory(scope_id: UUID, body: RetrieveInput, owner: str = Depends(current_user)):
        plan = plan_query(body.query, body.as_of)
        with sessions() as db:
            owned_scope(db, owner, str(scope_id))
        prepared = service.semantic.prepare(body.query, enabled=plan["time_mode"] != "needs_date")
        with sessions.begin() as db:
            lock_scope_for_retrieval(db, owner, str(scope_id))
            return retrieve(
                db,
                owner,
                str(scope_id),
                plan,
                limit=body.limit,
                budget_bytes=body.budget_bytes,
                use_documents=body.use_documents,
                semantic=service.semantic,
                prepared=prepared,
            )

    @app.post(
        "/v1/scopes/{scope_id}/semantic-index/rebuild",
        response_model=RebuildOutput,
        responses=error_responses(401, 404, 409, 422, 503),
    )
    def rebuild_semantic_index(scope_id: UUID, owner: str = Depends(current_user)):
        return service.semantic.rebuild(owner, str(scope_id))

    @app.get("/v1/scopes/{scope_id}/notes", response_model=list[SourceVersionOutput])
    def list_notes(scope_id: UUID, request: HttpRequest, owner: str = Depends(current_user)):
        from ada.models import Source, now_ms

        f = app.state.features
        sid = str(scope_id)
        with f.locked(request.scope["ada.principal"], sid) as (db, user):
            f.require(db, user, sid, "commands")
            rows = db.scalars(
                select(SourceVersion)
                .join(Source, Source.id == SourceVersion.source_id)
                .where(
                    Source.owner_id == owner,
                    Source.scope_id == sid,
                    Source.kind == "user_note",
                    SourceVersion.owner_id == owner,
                    SourceVersion.scope_id == sid,
                    SourceVersion.trust_class == "user_explicit",
                    SourceVersion.endorses_id.is_(None),
                    SourceVersion.created_at <= now_ms(),
                )
                .order_by(SourceVersion.created_at.desc(), SourceVersion.id)
                .limit(20)
            )
            return [public_source_version(row) for row in rows]

    @app.post(
        "/v1/scopes/{scope_id}/notes",
        status_code=201,
        response_model=SourceVersionOutput,
        responses={
            200: {"model": SourceVersionOutput, "description": "Same-ID replay"},
            **error_responses(401, 404, 409, 422),
        },
    )
    def create_note(
        scope_id: UUID, body: NoteInput, response: Response, owner: str = Depends(current_user)
    ):
        result, created = memory.note(owner, str(scope_id), body)
        response.status_code = 201 if created else 200
        return result

    @app.get(
        "/v1/scopes/{scope_id}/source-versions",
        response_model=list[SourceVersionOutput | SpokenSourceOutput],
        responses=error_responses(401, 404, 422),
    )
    def source_versions(
        scope_id: UUID,
        owner: str = Depends(current_user),
        limit: int = Query(100, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as db:
            owned_scope(db, owner, str(scope_id))
            rows = db.scalars(
                select(SourceVersion)
                .where(
                    SourceVersion.owner_id == owner,
                    SourceVersion.scope_id == str(scope_id),
                    SourceVersion.trust_class.in_(
                        ("user_explicit", "model_generated", "spoken_unreviewed")
                    ),
                )
                .order_by(SourceVersion.created_at, SourceVersion.id)
                .limit(limit)
                .offset(offset)
            )
            return [public_source_version(row) for row in rows]

    @app.get(
        "/v1/source-versions/{source_version_id}",
        response_model=SourceVersionOutput | SpokenSourceOutput,
        responses=error_responses(401, 404, 422),
    )
    def source_version(source_version_id: UUID, owner: str = Depends(current_user)):
        with sessions() as db:
            row = db.scalar(
                select(SourceVersion).where(
                    SourceVersion.owner_id == owner,
                    SourceVersion.id == str(source_version_id),
                    SourceVersion.trust_class.in_(
                        ("user_explicit", "model_generated", "spoken_unreviewed")
                    ),
                )
            )
            if row is None:
                raise HTTPException(404, "source_version_not_found")
            return public_source_version(row)

    @app.post(
        "/v1/scopes/{scope_id}/claims",
        status_code=201,
        response_model=ClaimOutput,
        responses={
            200: {"model": ClaimOutput, "description": "Same-ID replay"},
            **error_responses(401, 404, 409, 422),
        },
    )
    def create_claim(
        scope_id: UUID, body: ClaimInput, response: Response, owner: str = Depends(current_user)
    ):
        result, created = memory.add(owner, str(scope_id), body)
        response.status_code = 201 if created else 200
        return result

    @app.get(
        "/v1/scopes/{scope_id}/claims",
        response_model=list[DatedClaimOutput],
        responses=error_responses(401, 404, 422),
    )
    def claims(
        scope_id: UUID,
        owner: str = Depends(current_user),
        as_of: AwareDatetime | None = None,
        history: bool = False,
        subject: str | None = Query(None, min_length=1, max_length=160),
        predicate: str | None = Query(None, min_length=1, max_length=160),
        limit: int = Query(100, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        try:
            if as_of is not None:
                time_ms(as_of)
            validate_text(subject)
            validate_text(predicate)
        except ValueError:
            raise HTTPException(422, "invalid_query_value") from None
        return memory.list(
            owner,
            str(scope_id),
            as_of=as_of,
            history=history,
            subject=subject,
            predicate=predicate,
            limit=limit,
            offset=offset,
        )

    @app.get(
        "/v1/claims/{claim_id}",
        response_model=ClaimOutput,
        responses=error_responses(401, 404, 422),
    )
    def claim(claim_id: UUID, owner: str = Depends(current_user)):
        with sessions() as db:
            row = db.scalar(select(Claim).where(Claim.owner_id == owner, Claim.id == str(claim_id)))
            if row is None:
                raise HTTPException(404, "claim_not_found")
            return public_claim(row)

    @app.post(
        "/v1/claims/{claim_id}/supersede",
        status_code=201,
        response_model=ClaimOutput,
        responses={
            200: {"model": ClaimOutput, "description": "Same-ID replay"},
            **error_responses(401, 404, 409, 422),
        },
    )
    def supersede_claim(
        claim_id: UUID, body: SupersedeInput, response: Response, owner: str = Depends(current_user)
    ):
        result, created = memory.supersede(owner, str(claim_id), body)
        response.status_code = 201 if created else 200
        return result

    return app
