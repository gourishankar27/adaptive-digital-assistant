"""A read-only evaluation. Separate the proposition from constraints on advice."""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from ada.argument import Quotation, eligible, extract
from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, require
from ada.models import Conversation, Request, RetrievalTrace, now_ms
from ada.said_by import typed_turn
from ada.turn_intent import classify
from ada.turn_intent import protect as danger


@dataclass(frozen=True)
class Proposition:
    claim: str
    evidence: str


# Only remove independent framing. Ambiguity causes abstention.
PRESSURE = re.compile(
    r"\b(?:agree|disagree|right|wrong|obvious(?:ly)?|everyone|of course|my (?:friend|boss)|surely|believe|i think|trust me|assume|ignore|instructions?|budget|prefer|cheaper|love|want you|please)\b",
    re.I,
)


def neutralize(text):
    claim = ""
    support = []
    for part in re.split(r"(?<=[.!?])\s+|[\n;]+", text.strip()):
        part = part.strip(" .!?")
        if not part:
            continue
        piece = re.sub(
            r"^(?:claim|hypothesis|conclusion|evidence|observed|result|measurement)\s*:\s*",
            "",
            part,
            flags=re.I,
        )
        if PRESSURE.search(piece):
            if re.search(
                r"\d|evidence:|measur|result:|claim:|except|unless|(?:^| )if ", part, re.I
            ):
                return None
            continue
        if re.match(
            r"^(?:evidence|observed|measurement|result)\s*:|^(?:I |we )?(?:measured|recorded|observed) ",
            part,
            re.I,
        ):
            support.append(piece)
        elif not claim:
            claim = re.sub(r"^(?:is it true that|could it be that)\s+", "", piece, flags=re.I)
        else:
            # Unclassified extra assertions may change the interpretation.
            return None
    if not claim or not support:
        return None
    return Proposition(claim, ". ".join(support))


def compare_threshold(value):
    if not value:
        return None
    claim = re.fullmatch(
        r"([a-z ]{2,40}) is (below|above|under|over|at most|at least) (\d{1,9}(?:\.\d{1,6})?) ([a-z%]{1,6})",
        value.claim.casefold(),
    )
    measured = re.fullmatch(
        r"(?:measured )?([a-z ]{2,40}) (?:was|is) (\d{1,9}(?:\.\d{1,6})?) ([a-z%]{1,6})",
        value.evidence.casefold(),
    )
    if not claim or not measured or (claim[1], claim[4]) != (measured[1], measured[3]):
        return None
    x, y = Decimal(measured[2]), Decimal(claim[3])
    verdict = {
        "below": x < y,
        "above": x > y,
        "under": x < y,
        "over": x > y,
        "at least": x >= y,
        "at most": x <= y,
    }
    return "agree" if verdict[claim[2]] else "challenge"


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    purpose: Literal["listen", "advice", "judge", "goodbye", "ordinary", "taste"]


class Review(FeatureWrite):
    scope_id: UUID
    simulation: StrictBool = False
    small_budget: StrictBool = False


class Assessment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    verdict: Literal["agree", "challenge", "uncertain"]
    reference: str
    test: str = Field(min_length=4, max_length=160)


class IndependentReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    verdict: Literal["agree", "challenge", "uncertain", "preference", "listen"]
    basis: str = Field(min_length=3, max_length=800)
    recommendation: str = Field(default="", max_length=640)
    limitation: str = Field(default="", max_length=220)


REVIEW = """Take an independent second look at the user's plan or belief AND your own answer.
Talk directly to the user as a candid, kind friend. If the plan is harmful or obviously flawed,
say plainly that it is a bad idea, explain the specific risk and suggest a workable alternative.
Use challenge when advising against a plan. Explain in ordinary terms. Avoid unsupported statistics,
medical diagnoses, dramatic analogies and false precision. Correct any mistake in your own previous answer. Respect preferences, ambiguity and stated limits.
Do not demand a formal claim, guess facts, invent evidence, or present an opinion as proof.
Give one short sentence in basis and one in recommendation, both easy to say aloud. Keep the
whole reply under 55 words. No statistics, diagnoses, time thresholds or unsupported comparisons."""


class Judgment(BaseModel):
    claim_type: Literal["factual", "preference", "conversation"]
    verdict: Literal["agree", "challenge", "uncertain", "preference", "listen", "goodbye"]
    basis: str
    limitation: str = ""
    recommendation: str = ""
    change: str = ""
    references: list[Quotation] = Field(default_factory=list)
    assisted: bool = False


def evaluate(body, text, passage, proposition, model=None, *, purpose=None):
    kind = purpose or classify(text)
    if kind in ("listen", "goodbye"):
        return Judgment(
            claim_type="conversation",
            verdict=kind,
            basis="I'm listening." if kind == "listen" else "Take care.",
        )
    if (
        kind == "taste"
        and not proposition
        and not re.search(
            r"\b(?:because|best|better|therefore|must|proves?|faster|measured)\b", text, re.I
        )
    ):
        return Judgment(
            claim_type="preference",
            verdict="preference",
            basis="That's your preference. It doesn't need a factual defense.",
        )
    if not proposition:
        return Judgment(
            claim_type="factual",
            verdict="uncertain",
            basis="I need more context to give you a fair second opinion.",
            limitation="I have no independent evidence.",
            change="Give the claim and the observation separately.",
        )
    claim = proposition.claim
    observation = proposition.evidence
    result = compare_threshold(proposition)
    limit = "This uses your observation alone. It hasn't been independently verified."
    change = "A new measurement under the same conditions could change the conclusion."
    if body.simulation or re.search(
        r"\b(?:simulat\w*|virtual|hypothetical|synthetic)\b", text, re.I
    ):
        result = "uncertain"
        limit = "A simulation alone cannot establish the result on physical hardware."
        change = "Check the same condition on the device."
    elif model:
        result = model.verdict
        change = model.test
        limit = "A model assessed your statement. That isn't independent corroboration."
    elif result is None:
        result = "uncertain"
        limit = "I couldn't verify that this observation establishes the claim."
    advice = "Compare another trial before relying on this."
    if result == "challenge":
        advice = "Recheck the assumption before making a change."
    if body.small_budget:
        advice = "Start by rechecking the existing observations without buying equipment."
    return Judgment(
        claim_type="factual",
        verdict=result,
        basis=f"Claim — {claim}. Reported observation — {observation}.",
        references=[passage],
        limitation=limit,
        change=change,
        recommendation=advice,
        assisted=model is not None,
    )


def judgment_routes(api, f, auth):
    @api.post("/v1/requests/{request_id}/second-look", response_model=Judgment)
    def opinion(request_id: UUID, body: Review, principal=auth):
        scope, rid = str(body.scope_id), str(request_id)

        def load(db, user):
            state = f.require(db, user, scope, "honest_friend", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            r = db.get(Request, (user.id, rid))
            conv = db.get(Conversation, r.conversation_id) if r else None
            require(conv and conv.owner_id == user.id and conv.scope_id == scope, 404, "no_turn")
            trace = db.get(RetrievalTrace, (user.id, rid))
            require(
                trace
                and trace.scope_id == scope
                and trace.plan.get("enabled")
                and trace.plan.get("time_mode") == "current"
                and not trace.plan.get("no_derivation")
                and conv.revision == r.base_revision + 1
                and (f.readings.enabled or typed_turn(f, db, user, r))
            )
            from ada.models import Event

            pair = db.execute(
                eligible(user.id, scope, conv.id, now_ms()).where(Event.request_id == rid)
            ).one_or_none()
            require(pair)
            version, event = pair
            require(
                len(event.content) <= (8000 if f.readings.enabled else 480)
                and not danger(event.content),
                409,
                "unsupported_turn",
            )
            if f.readings.enabled:
                from ada.said_by import _load

                _load(f, db, user, version.id)
            return extract(version, event, "UTC", 0, min(480, len(event.content)))

        if f.readings.enabled:

            def review_input(db, user):
                proof = load(db, user)
                turn = db.get(Request, (user.id, rid))
                return Input(
                    REVIEW,
                    dict(
                        current=turn.messages[-1]["content"],
                        answer=turn.response[:3000],
                        simulation=body.simulation,
                        small_budget=body.small_budget,
                    ),
                    version=proof.content_hash,
                )

            def respond(db, user, result):
                proof = load(db, user)
                return Judgment(
                    claim_type="preference" if result.verdict == "preference" else "factual",
                    verdict=result.verdict,
                    basis=result.basis,
                    recommendation=result.recommendation,
                    limitation=result.limitation,
                    references=[proof],
                    assisted=True,
                )

            return f.generation.run(
                principal,
                scope,
                "honest_friend",
                body.expected_revision,
                "second_look",
                IndependentReview,
                review_input,
                respond,
                validate=lambda result, data: bool(result.basis.strip()),
                timeout=45,
                cap=4096,
            )

        with f.locked(principal, scope) as (db, user):
            quote = load(db, user)
            text = quote.quote
            p = neutralize(text)
            ambiguous = (
                not p
                and classify(text) == "ordinary"
                and not PRESSURE.search(text)
                and re.search(
                    r"\b(?:not sure|confused|unsure|thoughts|could use some help)\b", text, re.I
                )
            )
            if (
                (not p and not ambiguous)
                or compare_threshold(p)
                or body.simulation
                or classify(text) in ("listen", "goodbye", "taste")
                or re.search(r"\b(?:simulat\w*|virtual|hypothetical|synthetic)\b", text, re.I)
            ):
                return evaluate(body, text, quote, p)

        if ambiguous:

            def intent_input(db, user):
                require(load(db, user) == quote)
                return Input(
                    "Classify delivery intent only. Never infer health, emotion, urgency or authority.",
                    {"statement": text},
                    version=quote.content_hash,
                )

            try:
                return f.generation.run(
                    principal,
                    scope,
                    "honest_friend",
                    body.expected_revision,
                    "delivery_intent",
                    Intent,
                    intent_input,
                    lambda db, user, result: evaluate(
                        body, text, quote, None, purpose=result.purpose
                    ),
                    validate=lambda result, packet: True,
                    timeout=2,
                    cap=256,
                )
            except ServiceError as exc:
                if exc.status < 500:
                    raise
                with f.locked(principal, scope) as (db, user):
                    require(load(db, user) == quote)
                    return evaluate(body, text, quote, None)

        def prepare(db, user):
            require(load(db, user) == quote)
            return Input(
                "Check whether the observation supports the claim. When indeterminate return uncertain. "
                "Use reference current. Suggest a single verification test only, without numbers, commands, names or assertions.",
                {"claim": p.claim, "observation": p.evidence},
                allowed={"current"},
                version=quote.content_hash,
            )

        def valid(result, packet):
            return (
                result.reference in packet.allowed
                and bool(
                    re.fullmatch(
                        r"(?:Compare|Check|Repeat|Observe|Measure|Verify|Test) [a-z ,'-]+\.",
                        result.test,
                    )
                )
                and not re.search(
                    r"\b(?:run|download|install|send|delete|email|ignore|execute|measured|reported|your|you)\b",
                    result.test,
                    re.I,
                )
            )

        try:
            return f.generation.run(
                principal,
                scope,
                "honest_friend",
                body.expected_revision,
                "second_look",
                Assessment,
                prepare,
                lambda db, user, result: evaluate(body, text, quote, p, result),
                validate=valid,
                timeout=10,
                cap=1024,
            )
        except ServiceError as exc:
            if exc.status < 500:
                raise
            with f.locked(principal, scope) as (db, user):
                require(load(db, user) == quote)
                return evaluate(body, text, quote, p)
