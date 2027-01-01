"""Presentation controls over an ordinary chat stream and its already selected context."""

import re
import unicodedata
from uuid import UUID

from pydantic import Field
from sqlalchemy import select

from ada.agent_models import AgentRun
from ada.feature_generation import ContextLine
from ada.features import require
from ada.models import RetrievalTrace, now_ms
from ada.stream_contracts import CancelInput

EFFECT = re.compile(
    r"\b(send|delete|open|write|save|launch|schedule|remind|create|approve|confirm|cancel|pay|post|buy|start|run|stop|move|email|download|install)\b",
    re.I,
)
VERBATIM = re.compile(
    r"\b(?:repeat|again|verbatim|exact(?:ly)?|quote|copy|recite|code|same (?:answer|instructions|text)|read back)\b",
    re.I,
)
SPECIAL = re.compile(
    r'(?m)^\s*(?:>|#|def |from \w+ import |class |SELECT |import )|[\x60{}"“”‘’]|\[[A-Z]\d+\]|\b(?:for|while|if)\s*\(|://|=>|:=|;'
)


class JoinInput(CancelInput):
    scope_id: UUID
    epoch: int = Field(ge=0, strict=True)
    expected_revision: int = Field(ge=0, strict=True)


def authorize(f, db, user, b, conv, request, row):
    scope = str(b.scope_id)
    require(conv and conv.scope_id == scope, 404, "conversation_not_found")
    state = f.require(db, user, scope, "talk_flow", revision=b.expected_revision)
    trace = db.get(RetrievalTrace, (user.id, request.id))
    require(
        state.epoch == b.epoch
        and request.attempt == 1
        and request.status == "running"
        and conv.revision == request.base_revision
        and row.state == "running"
        and not row.provisional
        and not row.cancel_receipt
        and not request.spoken_input
        and 0 <= now_ms() - request.started_at <= 20000
        and trace
        and trace.scope_id == scope
        and trace.plan.get("enabled")
        and trace.plan.get("time_mode") == "current"
        and not trace.plan.get("no_derivation")
        and not EFFECT.search(request.messages[-1]["content"])
        and not db.scalar(
            select(AgentRun.id).filter_by(owner_id=user.id, status="pending_approval").limit(1)
        ),
        409,
        "join_unavailable",
    )


def normalize(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def similarity(left, right):
    def grams(text):
        text = normalize(text)
        return {text[i : i + 3] for i in range(len(text) - 2)}

    a, b = grams(left), grams(right)
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0


def hint(messages):
    """A future wording hint only. Never regenerate, copy text, or expand retrieval."""
    current = messages[-1]["content"]
    if VERBATIM.search(current) or SPECIAL.search(current):
        return []
    prior = [
        (messages[i - 1]["content"], m["content"])
        for i, m in enumerate(messages[:-1])
        if i > 0 and m["role"] == "assistant" and messages[i - 1]["role"] == "user"
    ][-4:]
    if len(prior) < 2:
        return []
    prompt, reply = prior[-1]
    if (
        len(reply) <= 80
        or SPECIAL.search(reply)
        or VERBATIM.search(prompt)
        or normalize(current) == normalize(prompt)
    ):
        return []
    for old, answer in reversed(prior[:-1]):
        if len(answer) <= 80 or SPECIAL.search(answer) or VERBATIM.search(old):
            continue
        if normalize(old) in (normalize(prompt), normalize(current)):
            continue
        if similarity(reply, answer) >= 0.85:
            return [
                ContextLine(
                    "style",
                    "Recent explanations overlapped. If appropriate, try a different explanation without changing facts.",
                    "flow/v1",
                )
            ]
    return []
