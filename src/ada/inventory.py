"""Explicit private-content closure for the installed feature inventory."""

from ada import (  # noqa: F401
    agent_models,
    chat_models,
    consolidation_models,
    curiosity_models,
    edge_models,
    embedding_models,
    entity_models,
    expression_models,
    history_models,
    learning_models,
    login_models,
    long_voice,
    proposal_models,
    reflection_models,
    schedule_models,
    security_models,
    stream_models,
    voice_models,
    work_models,
)
from ada.errors import ServiceError
from ada.models import Base

CONTENT_TABLES = (
    "chat_groups",
    "chat_entries",
    "chat_operations",
    "history_keys",
    "history_records",
    "long_voice_inputs",
    "edge_devices",
    "edge_proposals",
    "agent_approvals",
    "agent_receipts",
    "agent_runs",
    "agent_steps",
    "claim_entity_links",
    "claim_search",
    "claim_support",
    "claims",
    "consolidation_jobs",
    "consolidation_sources",
    "conversation_prompt_changes",
    "conversations",
    "curiosity_policies",
    "curiosity_questions",
    "curiosity_receipts",
    "document_chunks",
    "document_search",
    "document_uploads",
    "embedding_entries",
    "entities",
    "entity_aliases",
    "entity_merges",
    "entity_operations",
    "entity_self_links",
    "episode_contexts",
    "episodes",
    "events",
    "expression_bindings",
    "expression_preferences",
    "expression_receipts",
    "expression_sessions",
    "interaction_observations",
    "interaction_proposals",
    "learned_preferences",
    "learning_enrollments",
    "learning_receipts",
    "memory_extractions",
    "memory_proposals",
    "memory_reviews",
    "personalities",
    "reflection_artifacts",
    "reflection_policies",
    "reflection_receipts",
    "reflection_runs",
    "requests",
    "retrieval_traces",
    "schedule_consents",
    "schedule_inbox",
    "schedule_occurrences",
    "schedule_receipts",
    "schedules",
    "scopes",
    "source_versions",
    "sources",
    "stream_attempts",
    "stream_events",
    "voice_inputs",
    "work_briefs",
    "work_items",
    "work_receipts",
    "work_revisions",
)

SECURITY_METADATA_TABLES = frozenset(
    {
        "history_erasures",
        "chat_removals",
        "device_credentials",
        "deletion_previews",
        "deletion_jobs",
        "deleted_requests",
        "password_credentials",
        "login_sessions",
    }
)


def content_tables():
    from ada.records import POLICIES

    if any(
        not name
        or len(name) > 40
        or not rule.purpose
        or not 0 < rule.limit <= 131072
        or rule.backup not in {"quarantine", "guard"}
        for name, rule in POLICIES.items()
    ):
        raise ServiceError(503, "deletion_inventory_unavailable")
    actual = {t.name for t in Base.metadata.tables.values() if "owner_id" in t.c}
    if actual != set(CONTENT_TABLES) | SECURITY_METADATA_TABLES:
        raise ServiceError(503, "deletion_inventory_unavailable")
    return [t for t in reversed(Base.metadata.sorted_tables) if t.name in CONTENT_TABLES]
