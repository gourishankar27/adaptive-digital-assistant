"""Short, reviewed repairs. No audio, background transcription or old message edits."""

import re
from difflib import SequenceMatcher
from typing import Literal
from unicodedata import normalize
from uuid import UUID

from pydantic import BaseModel, Field

from ada.features import FeatureWrite, fingerprint, require
from ada.records import LanguageChange, Records, Ref, WordFix, dependent_rows
from ada.said_by import _load

PHRASE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*(?: [^\W_]+(?:['’\-][^\W_]+)*){0,2}")
RESTRICTED = re.compile(
    r"\b(?:not|no|never|none|neither|nor|without|nothing|cannot|ignore|execute|delete|send|authorize|disable|enable|system|password|stop)\b|n['’]t\b",
    re.I,
)
COMMON = {
    "may",
    "will",
    "bill",
    "rose",
    "red",
    "mark",
    "read",
    "meet",
    "me",
    "to",
    "it",
    "in",
    "on",
    "is",
    "he",
    "the",
    "my",
    "write",
    "right",
    "can",
    "and",
    "or",
    "a",
    "i",
}


def key(text):
    return normalize("NFC", text).casefold()


def compact(text):
    return (
        re.sub(r"[ ’'\-]", "", key(text)).replace("ph", "f").replace("ck", "k").replace("au", "o")
    )


def close(heard, intended):
    if any(
        not PHRASE.fullmatch(x) or RESTRICTED.search(x) or any(c.isdigit() for c in x)
        for x in (heard, intended)
    ):
        return False
    a, b = compact(heard), compact(intended)
    return (
        heard != intended
        and min(len(a), len(b)) >= 2
        and (
            a == b
            or SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.67
            and abs(len(a) - len(b)) <= 3
        )
    )


class Change(FeatureWrite):
    collection: UUID


class Receipt(BaseModel):
    operation_id: UUID
    revision: int


class WordChange(Change):
    action: Literal["accept", "reject", "remove"]
    id: UUID | None = None
    heard: str = Field(default="", max_length=90)
    intended: str = Field(default="", max_length=90)
    start: int = Field(default=0, strict=True, ge=0, le=4000)
    source_id: UUID | None = None
    context: str = Field(default="", max_length=48)


class Word(BaseModel):
    id: UUID
    heard: str
    intended: str
    context: str
    active: bool
    source_id: UUID


class Words(BaseModel):
    scope_id: UUID
    collection: UUID
    revision: int
    epoch: int
    items: list[Word]


class Vocabulary:
    """Change one vocabulary under the shared lock. Bind decisions to the exact list reviewed."""

    def __init__(self, store, kind):
        self.store, self.kind = store, kind
        self.head = store.address("language_change", ["counter", kind])
        self.counter = store.find("language_change", self.head)
        self.revision = store.open(self.counter).counter if self.counter else 0
        self.rows = list(store.db.scalars(store._rows(kind)))
        self.rows.sort(key=lambda r: r.id)
        self.token = store.address(
            kind,
            ["collection", self.revision, [(r.id, r.revision, r.quarantined) for r in self.rows]],
        )

    def current(self):
        return self.store.read_batch([r for r in self.rows if not r.quarantined])

    def remove(self, identifier):
        s = self.store
        row = next((r for r in self.rows if r.id == str(identifier)), None)
        require(row, 404, "word_not_found")
        s.history.erase(
            s.db, s.user, [row, *dependent_rows(s.db, s.user, s.history, {("record", row.id)})]
        )

    def commit(self, body, apply):
        s = self.store
        binding = fingerprint(s.user, s.scope + "/" + self.kind, body)
        receipt = s.find("language_change", body.operation_id)
        if receipt:
            old = s.open(receipt)
            require(old.binding == binding)
            return Receipt(operation_id=body.operation_id, revision=old.counter)
        require(str(body.collection) == self.token)
        apply()
        update = LanguageChange(binding=binding, counter=self.revision + 1)
        s.save(
            "language_change",
            update,
            anchor=self.head,
            expected=self.counter.revision if self.counter else 0,
        )
        s.save("language_change", update, anchor=body.operation_id)
        return Receipt(operation_id=body.operation_id, revision=update.counter)


def validate_phrases(pairs):
    graph = {}
    for raw, written, context in pairs:
        a, b = key(raw), key(written)
        require((a, key(context)) not in graph, 409, "word_conflict")
        graph[a, key(context)] = b
    # A second pass must not rewrite the result, even in a different context.
    for (a, _), b in graph.items():
        require(
            not any(
                a != other and re.search(r"(?<!\w)" + re.escape(other) + r"(?!\w)", b)
                for other, _ in graph
            ),
            409,
            "word_cycle",
        )


def add_repair(f, book, body):
    s = book.store
    require(len(book.rows) < 300, 413, "word_limit")
    require(
        body.id is None and body.source_id and close(body.heard, body.intended), 422, "unsafe_word"
    )
    require(not body.context or re.fullmatch(r"[^\W_]+", body.context), 422, "word_context")
    info, source, proof = _load(f, s.db, s.user, str(body.source_id))
    require(source.scope_id == s.scope, 404, "source_unavailable")
    start, finish = body.start, body.start + len(body.intended)
    text = source.content
    require(
        text[start:finish] == body.intended
        and any(
            x.origin == "reviewed_voice" and x.start <= start and x.end >= finish
            for x in info.spans
        )
    )
    require(not re.search(r"\w$", text[:start]) and not re.match(r"\w", text[finish:]))
    if body.context:
        before = re.findall(r"\w+", text[:start])
        after = re.findall(r"\w+", text[finish:])
        require(any(key(w) == key(body.context) for w in before[-1:] + after[:1]))
    if body.action == "accept":
        require(
            body.context or key(body.heard) not in COMMON and len(body.heard) > 3,
            409,
            "context_required",
        )
        validate_phrases(
            [(v.heard, v.intended, v.context) for _, v in book.current() if v.active]
            + [(body.heard, body.intended, body.context)]
        )
    anchor = s.address("word_fix", [key(body.heard), key(body.intended), key(body.context)])
    s.save(
        "word_fix",
        WordFix(
            heard=body.heard,
            intended=body.intended,
            context=body.context,
            active=body.action == "accept",
            sources=[Ref(kind="version", id=source.id, revision=source.version), Ref.record(proof)],
        ),
        anchor=anchor,
    )


def word_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/words"

    @api.get(path, response_model=Words)
    def words(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "word_fixes")
            book = Vocabulary(Records(f.history, db, user, sid), "word_fix")
            return Words(
                scope_id=scope_id,
                collection=book.token,
                revision=state.revision,
                epoch=state.epoch,
                items=[
                    Word(
                        id=r.id,
                        heard=v.heard,
                        intended=v.intended,
                        context=v.context,
                        active=v.active,
                        source_id=v.sources[0].id,
                    )
                    for r, v in book.current()
                ],
            )

    @api.put(path, response_model=Receipt)
    def correction(scope_id: UUID, body: WordChange, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "word_fixes", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            book = Vocabulary(Records(f.history, db, user, sid), "word_fix")

            def apply():
                if body.action == "remove":
                    require(
                        body.id
                        and not (body.heard or body.intended or body.source_id or body.context),
                        422,
                        "invalid_word_action",
                    )
                    book.remove(body.id)
                else:
                    add_repair(f, book, body)

            return book.commit(body, apply)
