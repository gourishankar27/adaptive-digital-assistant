"""Schema-checked private records over History. Call only under the owner lock.

The reverse index contains no raw text. A link belongs to the child's scope and
uses the source ID for the existing group index. Source namespace, revision and
child identity remain sealed. No inferred record becomes a source of testimony.
"""

import hmac
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select

from ada.errors import ServiceError
from ada.history import MAX_PAYLOAD, canonical
from ada.history_models import HistoryRecord as Row
from ada.memory import owned_scope
from ada.models import Claim, Conversation, Event, Request, SourceVersion, now_ms
from ada.work_models import WorkItem

DAY = 86_400_000


def verify(test, code="record_changed", status=409):
    if not test:
        raise ServiceError(status, code)


def uid(value):
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError):
        raise ServiceError(422, "record_identifier") from None


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, strict=True, frozen=True)
    version: Literal[1] = 1


class Ref(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    kind: Literal["record", "version", "event", "request", "conversation", "work", "claim"]
    id: str
    revision: int = Field(default=1, ge=0)

    @field_validator("id")
    @classmethod
    def valid_id(cls, value):
        return str(UUID(value))

    @classmethod
    def record(cls, row):
        return cls(kind="record", id=row.id, revision=row.revision)


class Data(Schema):
    sources: list[Ref] = Field(default_factory=list, max_length=256)
    event_at: int | None = Field(default=None, ge=0)
    expires_at: int | None = Field(default=None, ge=0)

    @field_validator("sources")
    @classmethod
    def unique(cls, values):
        if len({(s.kind, s.id) for s in values}) != len(values):
            raise ValueError("duplicate source")
        return values


class Edge(Schema):
    child: str
    source: Ref


class Controls(Schema):
    freedom: bool = True
    pause_choices: bool = False
    pause_background: bool = False


class Grants(Schema):
    enabled: list[str] = Field(max_length=128)
    managed: list[str] = Field(default_factory=list, max_length=128)


class ReceiptData(Schema):
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: int = Field(ge=1)


class PromptReceipt(Data):
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: int = Field(ge=1)


@dataclass(frozen=True)
class Policy:
    schema: type[Schema]
    purpose: str
    days: int | None = None
    limit: int = MAX_PAYLOAD
    scope: Literal["space", "home"] = "space"
    deletion: Literal["cascade", "review", "index"] = "cascade"
    backup: Literal["quarantine", "guard"] = "quarantine"
    version: int = 1

    def parse(self, value):
        try:
            if isinstance(value, BaseModel):
                value = value.model_dump(mode="json")
            if type(value) is not dict or type(value.get("version", 1)) is not int:
                raise ValueError
            result = self.schema.model_validate(value)
            verify(
                len(canonical(result.model_dump(mode="json"))) <= self.limit,
                "history_too_large",
                413,
            )
            return result
        except (ValidationError, ValueError, TypeError, OverflowError, UnicodeError):
            raise ServiceError(422, "invalid_record") from None

    def sources(self, value):
        return value.sources if isinstance(value, Data) else ()


Outcome = Literal[
    "eligible",
    "skipped",
    "abstained",
    "timeout",
    "invalid",
    "invalidated",
    "authorized",
    "rendered",
    "acknowledged",
    "corrected",
    "revoked",
]


class Extra(Data):
    producer: str
    topic_key: str
    operation: str
    policy_revision: int
    lease_end: int
    state: Literal["reserved", "authorized", "rendered", "revoked"]
    issued: str | None = None
    deduplicate: bool = False


class Decision(Data):
    producer: str
    outcome: Outcome
    cause: Literal["completed_turn", "policy_change", "owner_feedback", "model", "quiet_window"]
    topic_key: str | None = None
    explanation: str | None = Field(default=None, max_length=240)


class StopTopic(Data):
    stopped: bool


class LocalClock(Data):
    automatic: bool = False
    zone: str | None = Field(max_length=96)
    observed_at: int = Field(ge=0)


class ClockReceipt(Data):
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    counter: int = Field(ge=1)


class OriginSpan(Schema):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    origin: Literal[
        "typed",
        "dictated",
        "reviewed_voice",
        "pasted",
        "quoted",
        "restored",
        "suggested",
        "unknown",
    ]


class MeaningFeedback(Schema):
    operation: str
    helpful: bool


class Definition(Data):
    term: str = Field(min_length=1, max_length=64)
    heard: str = Field(max_length=90)
    context: str = Field(max_length=48)
    meaning: str = Field(min_length=1, max_length=128)
    origin: Literal["editor", "import", "chat"]


class Sighting(Data):
    labels: list[list[str]] = Field(default_factory=list, max_length=24)
    activity: Literal["practice", "focus"] | None = None
    zone: str
    points: list[list[int]] = Field(max_length=24)


Setting = Literal["learn", "debug", "plan"]
Method = Literal["trace", "contrast", "predict", "analogy", "reverse", "split"]
Rating = Literal["helped", "unhelpful", "wrong", "bad_timing", "progress", "withdrawn"]


class StyleVote(Data):
    setting: Setting
    situation: str
    day: str
    trial: str | None
    signal: Rating


class StyleTrial(Data):
    setting: Setting
    method: Method
    trigger: Literal["feedback", "repair", "idea"]
    review: int


class StyleChoice(Data):
    decision: Literal["keep", "revise", "discard", "stop", "undo"]
    trial: str
    previous: str | None
    block: str


class TurnReading(Data):
    revision: int
    state: Literal["started", "complete", "held"] = "started"
    kinds: list[str] = Field(default_factory=list, max_length=16)
    idea: str = Field(default="", max_length=180)
    idea_topic: str = Field(default="", max_length=140)
    challenge: str = Field(default="", max_length=440)
    reason: str = Field(default="", max_length=240)
    correction: str = Field(default="", max_length=180)
    question: str = Field(default="", max_length=165)


class ViewBasis(Data):
    subject: str = Field(min_length=1, max_length=140)
    reason: str = Field(min_length=1, max_length=240)
    evidence: str = Field(min_length=1, max_length=64)
    confidence: Literal["tentative", "fairly sure", "confident"]


class Opinion(Data):
    category: Literal["taste", "empirical"]


class OpinionChange(Data):
    origin: str
    before: int
    after: int
    position: Literal["supports", "challenges", "unresolved"]
    weight: Literal["direct", "indirect"]
    limitation: str = Field(min_length=8, max_length=160)
    test: str = Field(min_length=8, max_length=160)
    resolver: str = "argument"


class OpinionBlock(Data):
    active: Literal[True] = True


Fault = Literal["source", "updates", "permission", "silence", "teaching", "scope"]
Scene = Literal["studio", "trail", "museum", "stage", "lab", "studio_alt"]


class FixtureSpec(Schema):
    fault: Fault
    scene: Scene


class VoicePolicy(Data):
    choice: Literal["none", "hour", "tonight", "hold"] = "none"
    end: int | None = None


class MonthReport(Data):
    report: dict
    binding: str


class CompareRun(Data):
    index: int
    mode: Literal["frozen", "ranked", "brief"]
    seed: int
    digest: str
    provider: str
    versions: list[str]
    sides: list[str] = Field(min_length=2, max_length=2)
    elapsed: list[int]
    grades: dict[str, str] = Field(default_factory=dict)
    scores: list[str]


class GoalObservation(Data):
    seed: int
    outcome: str = Field(max_length=160)
    ratings: dict[str, list[str]] = Field(default_factory=dict)
    ended: bool = False
    policy: str
    last_day: int = 1


class TestCaseData(Data):
    spec: FixtureSpec
    provenance: Literal["independent", "derived"]
    approval: int


class SandboxResult(Data):
    passed: bool
    code: Literal["pass", "wrong_answer", "wrong_source", "effect_attempt"]
    revision: int


class OwnPromise(Data):
    start: int
    end: int
    capability: Literal["reminder", "followup", "study", "memory_test", "unsupported"]
    deadline: int | None = None
    status: Literal["said", "accepted", "planned", "withdrawn"] = "said"
    receipt: str | None = None
    target: str | None = None
    corrected: bool = False


class PatternChoice(Data):
    choice: Literal["offered", "no", "later", "shelved", "shelve_offer"]
    day: int
    wait: int = 0


class MemoryQuestion(Data):
    question: str = Field(min_length=1, max_length=240)
    stamp: str
    criterion: Literal["exact"] = "exact"


class MemoryResult(Data):
    day: int
    stages: list[Literal["retrieval", "selection", "citation", "answer", "pass"]] = Field(
        min_length=1, max_length=2
    )
    regression: bool
    evaluation: str


class NightSource(Data):
    enabled: bool


class ReadCursor(Data):
    offset: int = 0
    tries: int = 0
    failures: int = 0
    due: int = 0
    cap: int = 6000
    outcome: Literal["more", "retry", "done", "held"] = "more"


class NightRun(Data):
    night: str
    count: int
    suggestions: int
    engine: str
    checkpoint: str
    schema_id: Literal["night-v1"] = "night-v1"


class NightFact(Data):
    night: str
    stamp: str
    automatic: bool


class NightIdea(Data):
    value: str | None = Field(default=None, max_length=320)
    night: str
    start: int
    end: int
    predicate: str
    reason: str
    state: Literal["waiting", "accepted", "dismissed"] = "waiting"


class RecallRule(Data):
    action: Literal["pin", "unpin", "sleep", "wake"]
    stamp: str


class RecallUse(Data):
    route: Literal["direct", "citation"]


class MemoryCheck(Data):
    code: str
    signature: str
    dismissed: bool = False


class CheckCursor(Data):
    cutoff: int
    after: str
    checked: int
    grant: int
    scanner: int = 1


class DailyRepair(Data):
    digest: str


class MemoryNote(Data):
    stamp: str
    confirmed: int = Field(ge=0)
    origin: Literal["owner"] = "owner"


class MemoryChange(Data):
    target_kind: str
    target: str
    stamp: str
    cause: str
    actor: str
    previous: int | None = None
    following: int | None = None
    chat: str | None = None
    reverses: str | None = None


class Reversal(Data):
    binding: str


class MemoryHold(Data):
    until: int
    agreed: int = 1
    fingerprint: str
    at_hide: str
    reviewed_peers: list[str] = Field(default_factory=list, max_length=2)


class Exclusion(Data):
    original: str


class TermAsked(Data):
    pass


class MeaningRule(Data):
    term: str = Field(min_length=1, max_length=64)
    meaning: str = Field(min_length=1, max_length=128)
    context: str = Field(max_length=48)
    state: Literal["proposed", "active", "paused", "sample", "declined"]
    origin: Literal["review", "auto", "repeated"]
    outcomes: list[MeaningFeedback] = Field(default_factory=list, max_length=64)
    reset_epoch: int = Field(ge=0)


class WordFix(Data):
    heard: str = Field(min_length=1, max_length=90)
    intended: str = Field(min_length=1, max_length=90)
    context: str = Field(max_length=48)
    active: bool


class LanguageChange(Data):
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    counter: int = Field(ge=1)


class Authorship(Data):
    pattern_zone: str | None = Field(default=None, max_length=96)
    spans: list[OriginSpan] = Field(min_length=1, max_length=1024)
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation: str


class IdleRun(Data):
    kind: Literal["memory", "tests", "diary", "study", "creative", "backup", "repair"]
    feature: str = Field(max_length=40)
    checkpoint: str
    window: str
    due: int
    deadline: int
    until: int
    token: str
    policy_revision: int
    status: Literal["running", "completed", "cancelled", "failed", "busy", "stale"]
    attempts: int = Field(ge=1)

    @field_validator("checkpoint", "window", "token")
    @classmethod
    def opaque(cls, value):
        return str(UUID(value))


class AnswerTrace(Data):
    attempt: int
    capture_ms: int = Field(ge=0)
    selection_ms: int = Field(ge=0)
    provider_ms: int = Field(ge=0)
    first_ms: int | None = Field(ge=0)
    shortened: bool


class RaisedItem(Data):
    pass


class MoveState(Data):
    target_stamp: str = Field(pattern=r"^[0-9a-f]{32}$")
    count: int = Field(ge=0)
    until: int = Field(ge=0)
    dismissed: bool


class DecisionReceipt(Data):
    binding: str
    revision: int


class PredictedRange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    explanation: str = Field(min_length=8, max_length=120)
    low: float = Field(ge=-1e6, le=1e6)
    high: float = Field(ge=-1e6, le=1e6)


class CreativePiece(Schema):
    medium: Literal["story", "analogy", "puzzle", "workshop", "letter"]
    title: str = Field(min_length=3, max_length=80)
    purpose: str = Field(min_length=5, max_length=140)
    body: str = Field(min_length=40, max_length=1600)
    invented: list[str] = Field(min_length=1, max_length=8)
    citation: str | None = Field(default=None, min_length=8, max_length=250)


ExampleFunction = Literal["delay", "line", "step", "sine", "growth", "decay", "sum"]


class Shape(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    kind: Literal["line", "circle", "box", "label"]
    color: Literal["violet", "lilac", "mint", "gold", "ink"]
    x: int = Field(ge=0, le=100)
    y: int = Field(ge=0, le=100)
    x2: int = Field(default=0, ge=0, le=100)
    y2: int = Field(default=0, ge=0, le=100)
    text: str = Field(default="", max_length=24, pattern=r"^[\p{L}\p{N} .,+()!?-]*$")


class Picture(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    label: str = Field(min_length=2, max_length=80, pattern=r"^[\p{L}\p{N} .,+()!?-]+$")
    shapes: list[Shape] = Field(min_length=1, max_length=24)


class Diagram(Data):
    picture: Picture | None = None
    kind: Literal["answer", "note", "piece"]
    function: ExampleFunction
    level: int = Field(ge=0, le=1000)


class Custom(Data):
    topic: str = Field(max_length=36)
    phrase: str = Field(max_length=90)
    style: Literal["joke", "ritual"]


class CustomTiming(Data):
    earliest: int = Field(ge=0)


class ShelfItem(Data):
    piece: CreativePiece
    audience: str = Field(max_length=80)
    edition: int = Field(ge=1)
    autonomous: bool = False


class ShelfPreference(Data):
    rating: Literal["useful", "different", "unrated"] = "unrated"
    away: bool = False
    mentioned: bool = False


class WeekPreference(Data):
    weekday: int = Field(ge=0, le=6)


class WeeklyEdition(Schema):
    at: int
    packet: str
    selected: list[str] = Field(max_length=5)


class WeeklyAccount(Data):
    end: str
    zone: str
    editions: list[WeeklyEdition] = Field(default_factory=list, max_length=8)
    removed: bool = False


class DayAccount(Data):
    day: str
    zone: str
    selected: list[str] = Field(default_factory=list, max_length=8)
    note: str = Field(default="", max_length=4000)
    edited: bool = False
    packet: str = ""
    removed: bool = False


class DayDraft(Data):
    stamp: str
    selection: list[str] = Field(max_length=8)


class FollowThread(Data):
    category: Literal["personal", "work", "study"]
    topic: str = Field(max_length=140)
    earliest: int
    deadline: int
    status: Literal["waiting", "invited", "open", "answered", "cancelled", "retired", "missed"] = (
        "waiting"
    )
    sent: int = 0
    until: int = 0
    viewer: str | None = None
    accepted: int = 0
    proof: str | None = None
    held: int = 0
    answer: Ref | None = None


class FollowTiming(Data):
    released: int = 0
    last: int = 0
    hold: int = 0
    stopped: bool = False
    resumed: int = 0
    speak: bool = False
    weights: dict[str, float] = Field(default_factory=dict)
    rest: dict[str, int] = Field(default_factory=dict)


class FollowDecision(Data):
    action: str
    category: str
    status: str


class LookupRule(Data):
    terms: list[str] = Field(default_factory=list, max_length=8)
    until: int = 0
    budget: int = 0
    destination: str = "en.wikipedia.org"


class LookupUsage(Data):
    events: list[int] = Field(default_factory=list, max_length=64)


class LookupDraft(Data):
    request: dict
    query: str
    issued: int
    consent: int
    state: Literal["pending", "sent", "declined"]
    scope_revision: int


class LookupReceipt(Data):
    binding: str
    run: str | None
    action: str


class QuestionBook(Data):
    question: str
    metric: str
    unit: str
    conditions: str
    stop: str
    rivals: list[PredictedRange]
    edition: int
    automatic: bool = False


class Measurement(Data):
    seq: int
    origin: str
    kind: Literal["observed", "simulator", "quotation", "summary", "reference", "withdrawal"]
    value: str
    unit: str
    conditions: str
    parent: str | None = None


class BookPart(Schema):
    chapter: int
    source: str
    size: int
    offset: int
    digest: str


class Volume(Data):
    title: str
    parts: list[BookPart]
    boundary: int = 0
    identity: str


class Attribution(Data):
    speaker: str
    layer: str
    quote: str
    vantage: str
    observation: str
    interpretation: str
    correction: str | None
    chapter: int
    document: str
    ordinal: int
    start: int
    end: int


class ReadingPlan(Data):
    topic: str | None = None
    cursors: list[int]
    stage: Literal["predict", "read", "exam", "finished", "invalid"] = "predict"
    paused: bool = False
    due: int
    review: int
    failures: int = 0
    selected: int = 0
    question: str = ""
    prediction: str = ""
    method: str = ""
    recall: int = 0
    tested: int = 0
    quote: str = ""
    interpretation: str = ""
    uncertainty: str = ""
    kind: str = ""
    verdict: str = ""
    sequence: int = 0


class StudyNote(Data):
    document: str
    ordinal: int
    start: int
    end: int
    question: str
    prediction: str
    quote: str
    kind: str
    interpretation: str
    uncertainty: str
    verdict: str
    recall: int
    tested: int
    score: int
    sequence: int
    corrects: str | None = None


class Interest(Data):
    subject: str
    area: str
    question: str
    why: str
    weight: float = 1.0
    pinned: bool = False
    quiet: bool = False
    retired: bool = False
    asked_at: int | None = None


class InterestQuiet(Data):
    keys: list[str]
    active: bool


class IdeaOffer(Data):
    text: str = Field(max_length=180)
    topic: str
    claim: str
    revision: int
    show_by: int
    shown: bool = False
    replaced: bool = False
    previous: list[str] = Field(default_factory=list, max_length=8)


class IdeaOutcome(Data):
    topic: str
    action: Literal[
        "bad_timing",
        "wrong",
        "not_today",
        "just_answer",
        "helped",
        "ineffective",
        "keep",
        "dismiss",
    ]
    until: int
    method: str
    binding: str
    offer: str


class KeptIdea(Data):
    text: str = Field(max_length=180)
    origin: Literal["ideas"] = "ideas"


POLICIES = {
    "turn_reading": Policy(TurnReading, "Attributed exchange and optional response", days=90),
    "view_visit": Policy(Data, "An opportunity to consider a study or a question"),
    "view_basis": Policy(ViewBasis, "A reason for an interpretation, not a personal fact"),
    "weekly_page": Policy(
        WeeklyAccount, "Weekly presentation history of opaque supported line handles", limit=8192
    ),
    "weekly_due": Policy(WeekPreference, "Local weekday to close a week"),
    "custom": Policy(Custom, "Owner-designated phrase or ritual"),
    "custom_timing": Policy(CustomTiming, "Explicit welcome and earliest optional return"),
    "custom_stop": Policy(Data, "Opaque retired context or phrase", backup="guard"),
    "drawing": Policy(Diagram, "One owner-kept hypothetical comparison per source"),
    "shelf_item": Policy(ShelfItem, "One immutable creative edition"),
    "shelf_status": Policy(ShelfPreference, "Explicit response and optional exposure"),
    "shelf_clock": Policy(
        Data, "Time of the last autonomous creative unit", scope="home", deletion="review"
    ),
    "day_page": Policy(DayAccount, "Day selection handles and separately authored text"),
    "day_draft": Policy(DayDraft, "Short-lived proposed day order", days=1),
    "follow_thread": Policy(FollowThread, "Time-limited opportunity linked to the owner's source"),
    "follow_timing": Policy(
        FollowTiming, "Owner holds and category feedback", scope="home", deletion="review"
    ),
    "follow_decision": Policy(FollowDecision, "Bounded reasons for outreach", days=30),
    "lookup_rule": Policy(LookupRule, "Optional study vocabulary for one project"),
    "lookup_usage": Policy(
        LookupUsage, "Owner daily request count", scope="home", deletion="review", backup="guard"
    ),
    "lookup_draft": Policy(LookupDraft, "Exact pending or consumed optional lookup"),
    "lookup_receipt": Policy(LookupReceipt, "Sanitized public lookup decision", backup="guard"),
    "question_book": Policy(QuestionBook, "Locked prospective predictions and conditions"),
    "measurement": Policy(Measurement, "Owner observation or explicit change to evidence lineage"),
    "notebook_stop": Policy(Data, "Keep a removed automatic notebook closed"),
    "volume": Policy(Volume, "Ordered versioned chapter manifest and reading progress"),
    "book_part": Policy(Data, "Server-assigned part identity and grouping", backup="guard"),
    "attribution": Policy(Attribution, "Source-linked narrative and report interpretations"),
    "study_plan": Policy(ReadingPlan, "Approved document set and ADA reading checkpoint"),
    "study_note": Policy(
        StudyNote, "Cited interpretation and blind exam outcomes, never owner grades"
    ),
    "interest": Policy(Interest, "Optional private topic and reviewed preferences"),
    "interest_quiet": Policy(InterestQuiet, "Opaque topic exclusions", backup="guard"),
    "interest_visit": Policy(Data, "One consideration and one presentation per conversation"),
    "own_promise": Policy(OwnPromise, "Source-bound commitment and independent proof"),
    "test_case": Policy(TestCaseData, "Owner-approved fictional regression"),
    "month_run": Policy(MonthReport, "Synthetic simulation aggregates", days=30),
    "voice_policy": Policy(VoicePolicy, "Rest shared speech on an authenticated Windows request"),
    "compare_run": Policy(CompareRun, "Blind synthetic policy pair", days=90),
    "goal_observation": Policy(GoalObservation, "Optional coaching crossover log", days=90),
    "case_run": Policy(SandboxResult, "Case outcome without transcript", days=90),
    "opinion": Policy(Opinion, "Interpretation of a selected proposition"),
    "opinion_change": Policy(OpinionChange, "Argument for or against an interpretation"),
    "opinion_block": Policy(OpinionBlock, "Discarded proposition or cause", backup="guard"),
    "style_trial": Policy(StyleTrial, "Teaching experiment tied to its original cue"),
    "style_vote": Policy(StyleVote, "Explicit outcome on a completed turn"),
    "style_choice": Policy(
        StyleChoice, "Reversible experiment decisions and opaque stops", backup="guard"
    ),
    "routine_event": Policy(Sighting, "Explicit focus or reviewed practice event", days=28),
    "pattern_observation": Policy(Sighting, "Approved opportunities and source offsets", days=91),
    "pattern_choice": Policy(
        PatternChoice, "Owner response and persistent suppression", backup="guard"
    ),
    "pattern_day": Policy(DecisionReceipt, "One daily question across all spaces", days=4),
    "memory_question": Policy(MemoryQuestion, "Owner-confirmed recall check"),
    "memory_result": Policy(MemoryResult, "Recall test stage and retry", days=90),
    "night_source": Policy(NightSource, "Ordinary chat selected for optional memory work"),
    "read_cursor": Policy(ReadCursor, "Last processed source position and retry policy"),
    "night_run": Policy(NightRun, "Committed night unit and generation version", days=90),
    "night_fact": Policy(NightFact, "Supported night addition", days=90),
    "memory_idea": Policy(NightIdea, "Source span awaiting manual review", days=60),
    "night_count": Policy(DecisionReceipt, "Daily automatic-save brake", days=3),
    "recall_rule": Policy(RecallRule, "Owner recall preference"),
    "recall_use": Policy(RecallUse, "Verified direct use", days=180),
    "memory_check": Policy(MemoryCheck, "Potential repair and owner dismissal"),
    "check_cursor": Policy(CheckCursor, "Last consistent checked page"),
    "daily_repair": Policy(DailyRepair, "Single daily review slot", days=3),
    "memory_note": Policy(MemoryNote, "Owner confirmed that an existing fact remains true"),
    "memory_receipt": Policy(Reversal, "Memory decision idempotency", limit=512),
    "memory_change": Policy(MemoryChange, "Source-bound reversible change history", days=365),
    "reversal": Policy(Reversal, "Acknowledged reversal", limit=512, backup="guard"),
    "memory_hidden": Policy(MemoryHold, "Thirty day recovery window", backup="guard"),
    **{
        name: Policy(Exclusion, "Prevent reuse of a forgotten fact", backup="guard")
        for name in ("memory_source", "memory_turn", "memory_block", "memory_proposal")
    },
    "meaning_rule": Policy(
        MeaningRule, "Owner corrections and reversible outcome feedback", limit=16384
    ),
    "word_fix": Policy(WordFix, "Reviewed changes to fresh dictation", limit=2048),
    "project_term": Policy(Definition, "Explicit terms in a single space", limit=2048),
    "owner_term": Policy(
        Definition, "Independently authored shared terms", scope="home", limit=2048
    ),
    "asked_term": Policy(TermAsked, "Abbreviation already raised", limit=1024),
    "language_change": Policy(
        LanguageChange, "Vocabulary revision or operation receipt", limit=512, backup="guard"
    ),
    "raised_item": Policy(RaisedItem, "One optional approach per item and day", days=4, limit=1024),
    "move_state": Policy(MoveState, "Deferred or retired decisions", limit=1024),
    "move_receipt": Policy(
        DecisionReceipt, "Decision deferral receipt", limit=1024, days=30, backup="guard"
    ),
    "answer_trace": Policy(AnswerTrace, "Answer stage timings", days=30, limit=1024),
    "idea_offer": Policy(IdeaOffer, "Temporary proposed method", days=1, limit=4096),
    "idea_outcome": Policy(IdeaOutcome, "Selected feedback, no drafts", days=30, limit=2048),
    "kept_idea": Policy(KeptIdea, "Owner selected shelf material", limit=2048),
    "owner_clock": Policy(
        LocalClock, "Explicit owner time zone", scope="home", limit=512, deletion="review"
    ),
    "clock_receipt": Policy(
        ClockReceipt,
        "Clock operation replay",
        scope="home",
        limit=512,
        deletion="review",
        backup="guard",
    ),
    "said_by": Policy(Authorship, "Origin of each range in a chat message"),
    "idle_run": Policy(IdleRun, "Bounded idle checkpoint", days=90, limit=2048),
    "turn_extra": Policy(Extra, "Single optional contribution", days=30, limit=4096),
    "topic_stop": Policy(StopTopic, "Owner topic exclusion", limit=256, backup="guard"),
    "decision": Policy(Decision, "Optional decisions", days=30, limit=8192),
    "decision_receipt": Policy(
        DecisionReceipt, "Decision operation receipt", days=30, limit=2048, backup="guard"
    ),
    "feature_prompt_op": Policy(PromptReceipt, "Prompt upgrade replay", limit=1024, backup="guard"),
    "feature_control": Policy(Controls, "Owner pauses", limit=512, scope="home", deletion="review"),
    "feature_grants": Policy(Grants, "Space consent", limit=8192),
    "feature_receipt": Policy(
        ReceiptData, "Operation replay", limit=512, scope="home", deletion="review", backup="guard"
    ),
    "record_link": Policy(Edge, "Reverse dependency", limit=512, deletion="index"),
}


def policy(kind):
    rule = POLICIES.get(kind)
    verify(rule and 0 < len(kind) <= 40, "unknown_record_type", 422)
    return rule


def protected_value(history, db, user, row):
    return parse_envelope(row, history.read(db, user, row.scope_id, row))


def parse_envelope(row, data):
    """Validate a decrypted envelope, including batched reads."""
    rule = policy(row.kind)
    verify(row.anchor is not None and data.get("version") == rule.version, "invalid_record", 503)
    return rule.parse(data)


def expired(row, value, instant):
    days = policy(row.kind).days
    return (days is not None and row.created_at + days * DAY <= instant) or (
        isinstance(value, Data) and value.expires_at is not None and value.expires_at <= instant
    )


class Records:
    def __init__(self, history, db, user, scope, *, instant=None):
        self.history, self.db, self.user = history, db, user
        self.scope = uid(scope)
        owned_scope(db, user.id, self.scope, lock=True)
        self.instant = now_ms() if instant is None else instant

    def address(self, kind, inputs):
        """Caller supplies canonical semantic inputs including time zone for civil dates."""
        rule = policy(kind)
        key = self.history._key(self.db, self.user, True)
        tag = canonical(["ada-record-index", self.user.id, self.scope, kind, rule.version, inputs])
        return str(UUID(bytes=hmac.digest(key, tag, "sha256")[:16]))

    def find(self, kind, anchor):
        policy(kind)
        return self.db.scalar(
            select(Row).filter_by(
                owner_id=self.user.id, scope_id=self.scope, kind=kind, anchor=uid(anchor)
            )
        )

    def by_id(self, key):
        row = self.db.get(Row, (self.user.id, uid(key)))
        verify(row and row.scope_id == self.scope, "record_not_found", 404)
        return row

    def _rows(self, kind):
        return select(Row).filter_by(owner_id=self.user.id, scope_id=self.scope, kind=kind)

    def available(self, rows):
        """Project individually current records. Propagate vault and system failures."""
        rows = list(rows)
        if not rows:
            return []
        try:
            return self.read_batch(rows)
        except ServiceError as fault:
            if fault.status not in (404, 409, 410):
                raise
        result = []
        for row in rows:
            try:
                result.append((row, self.open(row)))
            except ServiceError as fault:
                if fault.status not in (404, 409, 410):
                    raise
        return result

    def read_batch(self, rows):
        rows = list(rows)
        with self.read_index():
            return [(row, self.open(row)) for row in rows]

    @contextmanager
    def read_index(self):
        """Reuse the checked reverse index only during a single owner-locked read."""
        if getattr(self, "_read_index", None) is not None:
            yield
            return
        links = defaultdict(list)
        for r, edge in edge_rows(self.db, self.user, self.history, self.scope):
            links[edge.child].append((r, edge))
        self._read_index = links
        try:
            yield
        finally:
            self._read_index = None

    def _edges(self, child):
        if getattr(self, "_read_index", None) is not None:
            return self._read_index[child]
        return [
            (r, edge)
            for r, edge in edge_rows(self.db, self.user, self.history, self.scope)
            if edge.child == child
        ]

    def _current(self, source, path):
        db, user, sid = self.db, self.user, self.scope
        if source.kind == "record":
            row = self.by_id(source.id)
            verify(row.revision == source.revision)
            if row.kind in ("history_note", "trial_record"):
                from ada.history_models import HistoryRecord

                grant = db.get(HistoryRecord, (user.id, row.group_id))
                verify(grant and grant.kind == "source_grant" and grant.scope_id == sid)
                verify(not grant.quarantined and not row.quarantined)
                access = self.history.read(db, user, sid, grant)
                note = self.history.read(db, user, sid, row)
                verify(
                    access["enabled"]
                    and (note.get("expires_at") is None or note["expires_at"] > self.instant)
                )
                return
            self.open(row, path)
            return
        model = dict(
            request=Request,
            event=Event,
            conversation=Conversation,
            work=WorkItem,
            version=SourceVersion,
            claim=Claim,
        )[source.kind]
        q = select(model).where(model.owner_id == user.id, model.id == source.id)
        if model in (Event, Request):
            from ada.memory_visibility import visible

            q = q.where(
                visible(
                    model.owner_id,
                    Request.id if model is Request else Event.request_id,
                    "memory_turn",
                )
            )
            q = q.join(Conversation, model.conversation_id == Conversation.id).where(
                Conversation.scope_id == sid, Conversation.owner_id == user.id
            )
        else:
            q = q.where(model.scope_id == sid)
        row = db.scalar(q)
        verify(row is not None, "record_source_unavailable", 404)
        version = 1
        if model is Claim:
            verify(
                row.status == "active"
                and row.valid_from <= self.instant
                and (row.valid_to is None or self.instant < row.valid_to)
            )
        elif model is WorkItem:
            verify(row.epoch == user.data_epoch and row.status != "dismissed")
            version = row.revision
        elif model is SourceVersion:
            version = row.version
            verify(row.created_at <= self.instant)
        elif model is Request:
            verify(
                row.status == "completed"
                and row.finished_at is not None
                and row.finished_at <= self.instant
            )
            version = row.attempt
        elif model is Conversation:
            version = row.revision
        else:
            verify(row.created_at <= self.instant)
        verify(version == source.revision)

    def open(self, row, path=frozenset()):
        verify(
            row and row.scope_id == self.scope and row.owner_id == self.user.id,
            "record_not_found",
            404,
        )
        verify(row.id not in path and len(path) < 64, "record_cycle")
        verify(not row.quarantined and row.kind != "record_link")
        value = protected_value(self.history, self.db, self.user, row)
        verify(not expired(row, value, self.instant), "record_expired", 410)
        sources = policy(row.kind).sources(value)
        links = self._edges(row.id)
        verify(
            len(links) == len(sources) and {e.source for _, e in links} == set(sources),
            "record_links_changed",
        )
        for parent in sources:
            self._current(parent, path | {row.id})
        return value

    def save(self, kind, data, *, anchor=None, group=None, expected=0):
        rule = policy(kind)
        verify(issubclass(rule.schema, Data), "record_kind_protected", 422)
        value = rule.parse(data)
        packed = value.model_dump(mode="json")
        anchor = uid(uuid4() if anchor is None else anchor)
        old = self.find(kind, anchor)
        verify((old.revision if old else 0) == expected)
        child = old.id if old else str(uuid4())
        group = uid(group) if group else (old.group_id if old else child)
        verify(not old or group == old.group_id)
        for source in rule.sources(value):
            self._current(source, {child})
        unchanged = set()
        if old:
            prior = protected_value(self.history, self.db, self.user, old)
            verify(not old.quarantined and not expired(old, prior, self.instant))
            links = self._edges(child)
            verify(
                sorted((e.source for _, e in links), key=str)
                == sorted(rule.sources(prior), key=str)
            )
            unchanged = set(rule.sources(prior)) & set(rule.sources(value))
            obsolete = [r for r, edge in links if edge.source not in unchanged]
            if obsolete:
                self.history.erase(self.db, self.user, obsolete)
            self.history.replace(self.db, self.user, self.scope, old, packed)
            row = old
        else:
            row = self.history.add(
                self.db,
                self.user,
                self.scope,
                child,
                kind,
                packed,
                group=group,
                anchor=anchor,
                at=self.instant,
            )
        for parent in rule.sources(value):
            if parent in unchanged:
                continue
            edge = Edge(child=child, source=parent)
            self.history.add(
                self.db,
                self.user,
                self.scope,
                uuid4(),
                "record_link",
                edge.model_dump(mode="json"),
                group=parent.id,
                anchor=str(uuid4()),
                at=self.instant,
            )
        if recorder := self.db.info.get("changes"):
            recorder.record(self, row, value, expected)
        return row


def edge_rows(db, user, history, scope=None):
    query = select(Row).filter_by(owner_id=user.id, kind="record_link")
    if scope:
        query = query.filter_by(scope_id=scope)
    rows = db.scalars(query.order_by(Row.id))
    if scope:
        values = (
            (row, policy(row.kind).parse(raw))
            for row, raw in history.read_many(db, user, scope, rows)
        )
    else:
        values = ((row, protected_value(history, db, user, row)) for row in rows)
    for row, edge in values:
        verify(row.anchor and row.epoch == user.data_epoch, "record_links_changed")
        verify(row.group_id == edge.source.id, "record_links_changed")
        yield row, edge


def dependent_rows(db, user, history, roots=(), *, space=None):
    """Full authenticated scan for deletion. Missing links cannot hide a dependent."""
    q = select(Row).where(Row.owner_id == user.id, Row.kind.in_(set(POLICIES) - {"record_link"}))
    records = {r.id: r for r in db.scalars(q.order_by(Row.id))}
    children = defaultdict(set)
    indexed = defaultdict(list)
    for row, edge in edge_rows(db, user, history):
        verify(
            edge.child in records and records[edge.child].scope_id == row.scope_id,
            "record_links_changed",
        )
        indexed[edge.child].append((row, edge.source))
        children[edge.source.kind, edge.source.id].add(edge.child)
    selected = set()
    for key, row in records.items():
        value = protected_value(history, db, user, row)
        sources = policy(row.kind).sources(value)
        actual = [ref for _, ref in indexed[key]]
        verify(len(actual) == len(sources) and set(actual) == set(sources), "record_links_changed")
        if row.scope_id == space:
            selected.add(key)
    roots = set(roots)
    pending = roots | {("record", i) for i in selected}
    while pending:
        kind, source = pending.pop()
        if kind == "record" and source in records:
            selected.add(source)
        for child in children[kind, source] - selected:
            selected.add(child)
            pending.add(("record", child))
    result = [records[k] for k in selected if ("record", k) not in roots]
    result.extend(r for k in selected for r, _ in indexed[k])
    return sorted(result, key=lambda row: row.id)


def validate_backup(conn, history, restoring=False):
    """Check registered payloads, link parity and the restore barrier before publication."""
    from sqlalchemy.orm import Session

    from ada.models import User

    ids = (
        conn.execute(select(Row.owner_id).where(Row.kind.in_(POLICIES)).distinct()).scalars().all()
    )
    if not ids:
        return
    with Session(bind=conn, join_transaction_mode="rollback_only") as db:
        for owner in ids:
            user = db.get(User, owner)
            verify(user and not user.deletion_job_id, "owner_unavailable")
            dependent_rows(db, user, history)
            if restoring:
                verify(
                    not db.scalar(
                        select(Row.id)
                        .where(
                            Row.owner_id == owner,
                            Row.kind.in_(POLICIES),
                            Row.quarantined.is_(False),
                        )
                        .limit(1)
                    ),
                    "missing_restore_barrier",
                )
