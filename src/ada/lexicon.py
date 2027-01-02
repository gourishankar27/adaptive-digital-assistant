"""Atomic owner-authored vocabulary. A spelling, an interpretation and an action stay separate."""

import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select

from ada.errors import ServiceError
from ada.feature_generation import CONTEXT_VERSION, ContextLine
from ada.features import FeatureWrite, require
from ada.history_models import HistoryRecord
from ada.meanings import PHRASE, UNSAFE, contains, enrollment, explicit, status
from ada.models import Request, User
from ada.records import Definition, Records, Ref, TermAsked, dependent_rows
from ada.said_by import typed_turn
from ada.turn_intent import danger
from ada.word_fixes import COMMON, RESTRICTED, Change, Vocabulary, key
from ada.word_fixes import PHRASE as SPEECH


class LexiconEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    term: str = Field(min_length=1, max_length=64)
    meaning: str = Field(min_length=1, max_length=128)
    heard: str = Field(default="", max_length=90)
    context: str = Field(default="", max_length=48)


class LexiconSaved(LexiconEntry):
    id: UUID
    shared: bool
    origin: str
    active: bool


class LexiconPage(BaseModel):
    scope_id: UUID
    home_id: UUID
    epoch: int
    revision: int
    collection: UUID
    items: list[LexiconSaved]
    global_enabled: bool


class LexiconEdit(Change):
    action: Literal["add", "edit", "remove", "import", "chat"]
    shared: StrictBool = False
    id: UUID | None = None
    entries: list[LexiconEntry] = Field(max_length=300)
    approve: UUID | None = None


class LexiconResult(BaseModel):
    preview: UUID | None = None
    count: int
    affected: int = 0
    view: LexiconPage | None = None


class LexiconQuery(FeatureWrite):
    request_id: UUID


class LexiconQuestion(BaseModel):
    abbreviation: str | None = None
    decision_id: UUID | None = None


def enabled(state, name):
    return any(x.feature == name and x.effective for x in state.features)


def valid(v):
    for part in (v.term, v.heard, v.meaning, v.context):
        require(
            not part
            or (
                re.fullmatch(PHRASE, part)
                and any(c.isalpha() for c in part)
                and not UNSAFE.search(part)
                and not RESTRICTED.search(part)
            ),
            422,
            "invalid_term",
        )
    require(not contains(v.meaning, v.term) and key(v.term) not in COMMON, 422, "invalid_term")
    if v.heard:
        require(
            SPEECH.fullmatch(v.heard)
            and key(v.heard) != key(v.term)
            and (v.context or key(v.heard) not in COMMON and len(v.heard) > 2),
            422,
            "ambiguous_pronunciation",
        )


def consistent(entries):
    """Reject circular or ambiguous rewrites, including multi-hop imports."""
    seen = set()
    for v in entries:
        k = key(v.term)
        require(k not in seen, 422, "duplicate_term")
        seen.add(k)
    graph = {k: set() for k in seen}
    heard = {}
    pattern = re.compile(
        r"(?<!\w)(?:"
        + "|".join(re.escape(k) for k in sorted(seen, key=len, reverse=True))
        + r")(?!\w)"
    )
    for v in entries:
        k = key(v.term)
        graph[k].update(pattern.findall(key(v.meaning)))
        if v.heard:
            h = key(v.heard)
            require(h not in heard and h not in seen, 422, "ambiguous_pronunciation")
            heard[h] = k
    done = set()

    def visit(k, path):
        if k in done:
            return
        require(k not in path, 422, "circular_term")
        for dest in graph[k]:
            visit(dest, path | {k})
        done.add(k)

    for k in seen:
        visit(k, set())


def abbreviation(text):
    if len(text) > 280 or danger(text):
        return None
    # Limit proactive questions to an attributable request with one unidentified technical object.
    m = re.fullmatch(
        r"(?i:(?:(?:could|can) you |how (?:can|do) I |please |help me |let['’]s )?(?:tune|configure|build|diagnose|repair|debug|test|improve|calibrate|fix|simulate|model) (?:my |the )?)([A-Z]{2,8})(?i:(?: please| today| now| together| for me)?)[?.!]?",
        text.strip(),
    )
    if m and key(m[1]) not in COMMON | {
        "ada",
        "tv",
        "usb",
        "cpu",
        "gpu",
        "ram",
        "url",
        "api",
        "pdf",
        "wifi",
        "pc",
        "code",
        "server",
        "app",
        "test",
        "car",
        "bug",
        "system",
        "phone",
        "this",
        "that",
        "it",
        "now",
        "gps",
        "html",
    }:
        return m[1]
    return None


class Library:
    def __init__(self, f, db, user, sid):
        self.f, self.db, self.user, self.sid = f, db, user, sid
        self.state = state = f.require(db, user, sid, "dictionary")
        self.home = str(state.home_id)
        self.s = s = Records(f.history, db, user, sid)
        self.local = Vocabulary(s, "project_term")
        self.shared = None
        if enabled(state, "global_dictionary") and enabled(
            f.snapshot(db, user, self.home), "global_dictionary"
        ):
            self.shared = Vocabulary(Records(f.history, db, user, self.home), "owner_term")
        self.words = Vocabulary(s, "word_fix") if enabled(state, "word_fixes") else None
        self.rules = f.glossary.book(db, user, sid) if enabled(state, "corrections") else None
        self.books = [b for b in (self.local, self.shared, self.words, self.rules) if b]
        self.collection = s.address(
            "project_term", ["page", [(b.kind, b.token) for b in self.books]]
        )
        self.values = {b.kind: b.current() for b in self.books}

    def page(self):
        saved = []
        for b in (self.local, self.shared):
            if not b:
                continue
            for r, v in self.values[b.kind]:
                saved.append(
                    LexiconSaved(
                        id=r.id,
                        term=v.term,
                        meaning=v.meaning,
                        context=v.context,
                        heard=v.heard,
                        shared=b == self.shared,
                        origin=v.origin,
                        active=True,
                    )
                )
        for r, v in self.values.get("word_fix", []):
            saved.append(
                LexiconSaved(
                    id=r.id,
                    term=v.intended,
                    meaning="Dictation",
                    heard=v.heard,
                    context=v.context,
                    shared=False,
                    origin="spelling",
                    active=v.active,
                )
            )
        for r, v in self.values.get("meaning_rule", []):
            if v.state in ("sample", "declined"):
                continue
            epoch, mode = enrollment(self.db, self.user, self.sid)
            saved.append(
                LexiconSaved(
                    id=r.id,
                    term=v.term,
                    meaning=v.meaning,
                    context=v.context,
                    shared=False,
                    origin="correction",
                    active=status(v) == "active"
                    and v.reset_epoch == epoch
                    and mode not in ("off", "paused"),
                )
            )
        return LexiconPage(
            scope_id=self.sid,
            home_id=self.home,
            epoch=self.state.epoch,
            revision=self.state.revision,
            collection=self.collection,
            items=sorted(saved, key=lambda v: (key(v.term), v.shared, v.origin)),
            global_enabled=bool(self.shared),
        )

    def context(self, text):
        if danger(text) or (not self.f.readings.enabled and explicit(text)):
            return []
        local = self.values["project_term"]
        global_terms = self.values.get("owner_term", [])
        learned = []
        if self.rules:
            epoch, mode = enrollment(self.db, self.user, self.sid)
            learned = [
                (r, v)
                for r, v in self.values["meaning_rule"]
                if v.reset_epoch == epoch
                and status(v) == "active"
                and mode not in ("off", "paused")
            ]
        seen = set()
        lines = []
        for tier in (local + learned, global_terms):
            matches = {}
            for r, v in tier:
                name = key(v.term)
                if (
                    name in seen
                    or not contains(text, v.term)
                    or (v.context and not contains(text, v.context))
                ):
                    continue
                matches.setdefault(name, []).append((r, v))
            for name, items in matches.items():
                seen.add(name)
                if len({key(v.meaning) for _, v in items}) > 1:
                    lines.append(ContextLine("correction", f"Ambiguous owner term · {name}"))
                else:
                    r, v = items[0]
                    lines.append(
                        ContextLine(
                            "correction", f"Owner vocabulary · {v.term} means {v.meaning}", r.id
                        )
                    )
        unknown = abbreviation(text)
        if unknown and key(unknown) not in seen:
            lines.append(
                ContextLine("correction", f"Undefined abbreviation · {unknown}. Expansion unknown.")
            )
        return lines[:3]

    def edit(self, body):
        b = self.shared if body.shared else self.local
        require(b and (not body.shared or self.sid == self.home), 404, "unknown_term_scope")
        require(body.epoch == self.state.epoch and body.expected_revision == self.state.revision)
        action = body.action
        if body.shared:
            require(action not in ("import", "chat"), 422, "manual_only")
        entries = body.entries
        require((body.id is not None) == (action in ("edit", "remove")), 422, "term_selection")
        require(
            1 <= len(entries) <= 300
            if action == "import"
            else len(entries) == (0 if action == "remove" else 1),
            422,
            "term_count",
        )
        count = max(1, len(entries))
        origin = action if action in ("import", "chat") else "editor"
        for v in entries:
            valid(v)
        consistent(entries)
        s = b.store
        # The common receipt includes the complete reviewed body, even across replay.
        if body.approve and s.find("language_change", body.operation_id):
            # Compare a stable review fingerprint. Never bind to a newer edited list.
            b.token = str(body.collection)
            b.commit(body, lambda: require(False))
            return LexiconResult(count=count, view=self.page())
        require(str(body.collection) == self.collection)
        old = None
        remaining = []
        for r, v in self.values[b.kind]:
            if r.id == str(body.id):
                old = r
            else:
                remaining.append(v)
        require(not body.id or old, 404, "unknown_term")
        require(len(b.rows) - int(bool(old)) + len(entries) <= 300, 409, "dictionary_full")
        keys = {key(v.term) for v in entries}
        require(not any(key(v.term) in keys for v in remaining), 409, "term_conflict")
        consistent([*remaining, *entries])
        for _, v in self.values.get("meaning_rule", []):
            if not body.shared and status(v) == "active" and key(v.term) in keys:
                require(
                    all(
                        key(x.term) != key(v.term) or key(x.meaning) == key(v.meaning)
                        for x in entries
                    ),
                    409,
                    "term_conflict",
                )
        for _, v in self.values.get("word_fix", []):
            if v.active:
                require(
                    all(
                        not x.heard
                        or key(v.heard) != key(x.heard)
                        or key(v.intended) == key(x.term)
                        for x in entries
                    ),
                    409,
                    "word_conflict",
                )
        affected = (
            dependent_rows(self.db, self.user, self.s.history, {("record", old.id)}) if old else []
        )
        binding = s.address(
            b.kind,
            [
                "preview",
                body.model_dump(mode="json", exclude={"approve"}),
                sorted((r.id, r.revision) for r in affected),
            ],
        )
        if not body.approve:
            return LexiconResult(preview=binding, count=count, affected=len(affected))
        require(str(body.approve) == binding, 409, "preview_changed")

        def save():
            if action == "remove":
                b.remove(body.id)
            else:
                if affected:
                    s.history.erase(self.db, self.user, affected)
                for v in entries:
                    s.save(
                        b.kind,
                        Definition(**v.model_dump(), origin=origin),
                        anchor=old.anchor if old else None,
                        expected=old.revision if old else 0,
                    )

        b.token = self.collection
        b.commit(body, save)
        return LexiconResult(count=count, view=Library(self.f, self.db, self.user, self.sid).page())

    def question(self, body):
        sid, db, user, f = self.sid, self.db, self.user, self.f
        require(self.state.revision == body.expected_revision and self.state.epoch == body.epoch)
        request = db.get(Request, (user.id, str(body.request_id)))
        require(request, 404, "no_request")
        if not f.initiative._eligible(db, user, request, sid, self.s.instant) or not typed_turn(
            f, db, user, request
        ):
            return LexiconQuestion()
        text = request.messages[-1]["content"]
        term = abbreviation(text)
        if not term or any(line.source for line in self.context(text)):
            return LexiconQuestion()
        marker = self.s.address("asked_term", [key(term)])
        if self.s.find("asked_term", marker):
            return LexiconQuestion()
        operation = str(body.operation_id)
        ticket = f.initiative.reserve(db, user, request, sid, "correction", key(term), operation)
        if not ticket or not f.initiative.authorize(
            db, user, request, sid, "correction", ticket, operation
        ):
            return LexiconQuestion()
        self.s.save(
            "asked_term",
            TermAsked(sources=[Ref(kind="request", id=request.id, revision=request.attempt)]),
            anchor=marker,
        )
        return LexiconQuestion(
            abbreviation=term, decision_id=self.s.find("decision", request.id).id
        )


def vocabulary(f, db, user, conv, text, state):
    if enabled(state, "dictionary"):
        # Avoid decrypting counters and walking the source graph for empty books.
        # Presence alone cannot grant access. Nonempty books still need every ordinary
        # check, including both grants for a shared definition. Never cache the miss.
        if not abbreviation(text):
            local = (HistoryRecord.scope_id == conv.scope_id) & HistoryRecord.kind.in_(
                ("project_term", "meaning_rule")
            )
            if enabled(state, "global_dictionary"):
                local |= (HistoryRecord.scope_id == str(state.home_id)) & (
                    HistoryRecord.kind == "owner_term"
                )
            if (
                db.scalar(
                    select(HistoryRecord.id)
                    .where(HistoryRecord.owner_id == user.id, local)
                    .limit(1)
                )
                is None
            ):
                return []
        return Library(f, db, user, conv.scope_id).context(text)
    if enabled(state, "corrections"):
        return f.glossary.context(db, user, conv, text)
    return []


def current_context(f, db, request, conv):
    """Reconfirm sources before retries and publication. Replays of completed answers are immutable."""
    from ada.memory_visibility import current_turn

    if not current_turn(db, request):
        return False
    if not f or len(request.messages) < 2:
        return True
    content = request.messages[-2]
    if content.get("role") != "user" or CONTEXT_VERSION not in content["content"]:
        return True
    try:
        packet = json.loads(content["content"])
        if not isinstance(packet, dict) or packet.get("type") != CONTEXT_VERSION:
            return True
        checked = [r for r in packet["items"] if r["kind"] == "correction" and r.get("source")]
        advice = [
            r
            for r in packet["items"]
            if r["kind"] == "grounding" and (r.get("source") or "").startswith("age/")
        ]
        pins = [r for r in packet["items"] if (r.get("source") or "").startswith("pins/")]
        methods = [r for r in packet["items"] if (r.get("source") or "").startswith("style/")]
        flow = any(r.get("source") == "flow/v1" for r in packet["items"])
        clock = [
            r
            for r in packet["items"]
            if r["kind"] == "time" and (r.get("source") or "").startswith("clock/")
        ]
        inner = [r for r in packet["items"] if (r.get("source") or "").startswith("inner/")]
        if (
            not inner
            and not checked
            and not advice
            and not pins
            and not methods
            and not flow
            and not clock
        ):
            return True
        if conv is None:
            from ada.models import Conversation

            conv = db.get(Conversation, request.conversation_id)
        if conv is None or conv.owner_id != request.owner_id:
            return False
        user = db.get(User, request.owner_id)
        state = f.snapshot(db, user, conv.scope_id)
        if inner:
            from ada.inner_context import recheck

            if not recheck(f, db, user, conv, state, request, inner):
                return False
        if clock and (
            len(clock) != 1
            or not enabled(state, "time_sense")
            or not f.time.still_current(db, user, conv, state, clock[0])
        ):
            return False
        if flow and not enabled(state, "talk_flow"):
            return False
        if methods:
            if not enabled(state, "style"):
                return False
            expected = f.methods.context(db, user, conv, request.messages[-1]["content"], state)
            if (
                not expected
                or len(methods) != 1
                or methods[0]["source"] != expected[0].source
                or methods[0]["value"] != expected[0].value
            ):
                return False
        if pins:
            from ada.recall import current_pins

            if not current_pins(f, db, user, conv, request, pins, state):
                return False
        if advice:
            from ada.sureness import still_valid

            if not still_valid(f, db, user, conv, request, advice, state):
                return False
        if not checked:
            return True
        current = vocabulary(f, db, user, conv, request.messages[-1]["content"], state)
        return all(
            any(row.source == x["source"] and row.value == x["value"] for row in current)
            for x in checked
        )
    except (ServiceError, ValueError, TypeError, KeyError):
        return False


def lexicon_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/dictionary"

    @api.get(path, response_model=LexiconPage)
    def get_terms(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            return Library(f, db, user, sid).page()

    @api.post(path, response_model=LexiconResult)
    def edit_terms(scope_id: UUID, body: LexiconEdit, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            return Library(f, db, user, sid).edit(body)

    @api.post(path + "/clarification", response_model=LexiconQuestion)
    def clarify_term(scope_id: UUID, body: LexiconQuery, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            return Library(f, db, user, sid).question(body)
