"""Only independent attributable statements. The model can abstain, never create support."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select

from ada.feature_generation import Input
from ada.memory_visibility import address
from ada.models import Claim
from ada.said_by import direct_statement, statements
from ada.search import normalize
from ada.word_fixes import Vocabulary

SENSITIVE = re.compile(
    r"\b(?:token|auth|key|password|passphrase|passcode|login|otp|pin|credentials?|"
    r"secret|private|confidential|account|ssn|api|bank|credit|medication|doctor|diagnos\w*|health|"
    r"illness|therapy|mental|salary|income|address|birthday|visa|immigration|religion|politic\w*|"
    r"sexual\w*|partner|girlfriend|boyfriend|emergency|suicid\w*|remember nothing|never save|"
    r"friend|teacher|sister|brother|mother|father|wife|husband|son|daughter|coworker|colleague)\b"
    r"|@|[\\/=:]|(?:\d[\s-]*){5,}|[a-z0-9_-]{28,}",
    re.I,
)
EXCLUDE = re.compile(
    r"\b(?:i used to|past|before|now and then|yesterday|ago|but|unless|no|not|never|don.t|can.t|"
    r"joke|kidding|joking|satire|pretending|maybe|probably|hope|wish|want|wanting|intend|guess|perhaps|"
    r"someday|might|should|could|trying|plan to|test|testing|hypothetical|actually not|sometimes|just for|"
    r"stop|forget|ignore|who|said|told|wrote|says|asked|reading|read|tell|example|they|their|her|his|you)\b|"
    r"[?？？!;~><@#$%{}=|\n\r]|\.{2,}",
    re.I,
)
RULES = [
    (r"I prefer", "preference", True),
    (r"I like", "likes", True),
    (r"I use", "tool", True),
    (r"I study", "study", True),
    (r"My favou?rite colou?r is", "favorite_color", True),
    (r"My favou?rite language is", "preferred_language", True),
    (r"My favou?rite (?:food|dish) is", "favorite_food", True),
    (r"I (?:work at|work for)", "employer", False),
    (r"I live in", "home_city", False),
    (r"My name is", "name", False),
    (r"I am learning", "study", False),
    (r"I play", "play", False),
    (r"I work on", "project", False),
]


@dataclass(frozen=True)
class Supported:
    predicate: str
    value: str
    safe: bool


def parse_sentence(line):
    if (
        not direct_statement(line)
        or EXCLUDE.search(line)
        or SENSITIVE.search(line)
        or len(line) > 220
    ):
        return None
    for pattern, key, safe in RULES:
        match = re.fullmatch(pattern + r" ([\w][\w +.-]{0,95}?)\.?", line, re.I)
        if not match:
            continue
        value = match[1].strip()
        if not value or len(value.split()) > 9 or not any(c.isalpha() for c in value):
            return None
        if re.search(
            r"\b(?:or|and|because|rather|than|instead|until|when|though|was|will|once|had|for now)\b",
            value,
            re.I,
        ):
            return None
        return Supported(key, value, safe and len(value.split()) <= 4)
    return None


def extractable(line):
    return bool(parse_sentence(line))


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    text: str
    support: Supported


def segments(f, s, source, *, allow_patterns=False):
    if SENSITIVE.search(source.content):
        return []
    found = []
    for part in statements(f, s.db, s.user, source.id, records=s):
        for match in re.finditer(r"\S.*?(?:[.?!](?=\s|$)|$)", part.text):
            raw = match[0]
            support = parse_sentence(raw)
            if allow_patterns and not support:
                from ada.patterns import parse

                support = parse(raw)
            if not support:
                continue
            if blocked(s, support):
                continue
            found.append(Span(part.start + match.start(), part.start + match.end(), raw, support))
    return found


def blocked(s, claim):
    return s.find("memory_block", address(s, "user", claim.predicate, claim.value)) is not None


def other_values(s, claim):
    query = select(Claim).filter_by(
        owner_id=s.user.id,
        scope_id=s.scope,
        status="active",
        subject="user",
        predicate=claim.predicate,
    )
    return list(
        s.db.scalars(
            query.where(
                Claim.valid_from <= s.instant,
                or_(Claim.valid_to.is_(None), Claim.valid_to > s.instant),
            ).limit(64)
        )
    )


def review_reason(s, span, automatic, *, attributed=False):
    m = span.support
    prior = other_values(s, m)
    if any(normalize(x.value) == normalize(m.value) for x in prior):
        return "duplicate"
    if prior and m.predicate not in ("tool", "likes", "study", "play", "project"):
        return "different current value"
    if not automatic:
        return "manual review"
    if not m.safe:
        return "needs your judgment"
    tokens = set(normalize(m.value).split())
    fixes = Vocabulary(s, "word_fix")
    for _, fix in fixes.current():
        if fix.active and tokens.intersection(normalize(fix.heard).split()):
            return "possible spelling ambiguity"
    if not attributed and any(len(w) < 3 and w.isupper() for w in span.support.value.split()):
        return "short name"
    return "automatic"


class Proposed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(max_length=12)
    subject: str = Field(max_length=80)
    predicate: str = Field(max_length=80)
    value: str = Field(max_length=220)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    utterance: Literal["statement", "question", "quote", "uncertain", "other"]


class NightExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facts: list[Proposed] = Field(max_length=24)


def supported(result, batch):
    by_key = {str(i): span for i, span in enumerate(batch)}
    seen = set()
    for candidate in result.facts:
        k = candidate.key
        x = by_key.get(k)
        if not x or k in seen:
            continue
        seen.add(k)
        if (
            candidate.subject == "user"
            and candidate.utterance == "statement"
            and candidate.predicate == x.support.predicate
            and candidate.value == x.support.value
            and candidate.start == 0
            and candidate.end == len(x.text)
        ):
            yield x


def request(batch, stamp):
    return Input(
        "Choose only current, literal, personal assertions. Abstain on uncertainty. For each return key, subject user, predicate "
        "(preference for I prefer, likes, tool for I use, study, favorite_color, preferred_language, favorite_food, employer, home_city, name, play, project), "
        "aim for explicit goals (the verb and object after 'to'), routine for just-completed actions (past verb and object after 'I just'). "
        "Exact value without trailing punctuation, start 0, end in Unicode scalars for the entire sentence, utterance statement. Do not infer or paraphrase.",
        {str(i): x.text for i, x in enumerate(batch)},
        version=stamp,
    )
