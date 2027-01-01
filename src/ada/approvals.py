"""Distinguish an actual owner decision from a research record awaiting synthesis."""

from sqlalchemy import func, or_, select

from ada.agent_models import AgentRun, AgentStep
from ada.web_policy import VERSION


def awaiting_owner(db, owner):
    # A read-only research lookup uses the same outer status while its result
    # awaits review. Ignore only a known settled protocol state with a real step
    # and no undecided step. Unknown protocol states still veto interruption.
    steps = select(AgentStep.id).where(
        AgentStep.owner_id == AgentRun.owner_id,
        AgentStep.run_id == AgentRun.id,
        AgentStep.scope_id == AgentRun.scope_id,
    )
    state = func.coalesce(AgentRun.protocol_snapshot["state"].as_string(), "")
    return bool(
        db.scalar(
            select(AgentRun.id)
            .where(
                AgentRun.owner_id == owner,
                AgentRun.status == "pending_approval",
                or_(
                    AgentRun.protocol_version != VERSION,
                    state.not_in(("ready", "blocked")),
                    ~steps.exists(),
                    steps.where(AgentStep.status.in_(("pending_approval", "executing"))).exists(),
                ),
            )
            .limit(1)
        )
    )
