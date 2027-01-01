"""Default-deny hidden facts even with the feature off or restored under quarantine."""

from contextlib import contextmanager

from sqlalchemy import event, inspect, select, true
from sqlalchemy.orm import with_loader_criteria

from ada.errors import ServiceError
from ada.history_models import HistoryRecord as Row
from ada.models import Claim, Request, SourceVersion, User
from ada.proposal_models import MemoryProposal
from ada.search import normalize


def visible(owner, identity, kind, column=Row.group_id):
    return (
        ~select(Row.id)
        .where(Row.owner_id == owner, Row.kind == kind, column == identity)
        .correlate_except(Row)
        .exists()
    )


def predates_history(db):
    """Allow replay only on known upgrade layouts predating private history.

    Never infer an old database from a missing table or a disabled feature.
    Keep the check within one transaction so an upgrade immediately restores
    the normal guards, even when the session itself is reused.
    """
    txn = db.get_transaction()
    previous = db.info.get("history_layout")
    if txn is not None and previous is not None and previous[0] is txn:
        return previous[1]
    conn = db.connection()
    schema = inspect(conn)
    legacy = not schema.has_table(Row.__tablename__)
    if legacy:
        revision = conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
        if revision not in ("0018", "0019", "0020", "0021", "0022") or any(
            schema.has_table(name) for name in ("history_keys", "history_erasures")
        ):
            raise ServiceError(503, "history_unavailable")
    db.info["history_layout"] = (db.get_transaction(), legacy)
    return legacy


def current_turn(db, request):
    return predates_history(db) or not db.scalar(
        select(Row.id)
        .filter_by(owner_id=request.owner_id, kind="memory_turn", group_id=request.id)
        .limit(1)
    )


def address(store, subject, predicate, value):
    return store.address("memory_block", [normalize(x) for x in (subject, predicate, value)])


def check_new(db, item):
    if not db.scalar(
        select(Row.id)
        .filter_by(owner_id=item.owner_id, scope_id=item.scope_id, kind="memory_block")
        .limit(1)
    ):
        return
    from ada.history import History
    from ada.records import Records

    history = db.info.get("private_store") or History()
    records = Records(history, db, db.get(User, item.owner_id), item.scope_id)
    k = address(records, item.subject, item.predicate, item.value)
    if records.find("memory_block", k) or records.find("memory_hidden", item.id):
        raise ServiceError(409, "memory_excluded")


@contextmanager
def recovery(db):
    """Only for an authorized impact preview, deletion, or recovery."""
    before = db.info.get("private_recovery", False)
    db.info["private_recovery"] = True
    try:
        yield
    finally:
        db.info["private_recovery"] = before


def install(factory):
    claim_filter = with_loader_criteria(
        Claim, visible(Claim.owner_id, Claim.id, "memory_hidden", Row.anchor), include_aliases=True
    )
    source_filter = with_loader_criteria(
        SourceVersion,
        visible(SourceVersion.owner_id, SourceVersion.id, "memory_source"),
        include_aliases=True,
    )
    proposal_filter = with_loader_criteria(
        MemoryProposal,
        visible(MemoryProposal.owner_id, MemoryProposal.id, "memory_proposal"),
        include_aliases=True,
    )

    @event.listens_for(factory, "do_orm_execute")
    def restrict(state):
        if (
            state.is_select
            and state.is_orm_statement
            and not state.session.info.get("private_recovery")
        ):
            if (
                state.bind_mapper
                and state.bind_mapper.class_ in (Claim, SourceVersion, MemoryProposal)
                and predates_history(state.session)
            ):
                return
            # Raw backup, integrity and deletion reads deliberately operate on Core tables.
            state.statement = state.statement.options(claim_filter, proposal_filter)
            if state.bind_mapper and state.bind_mapper.class_ is SourceVersion:
                state.statement = state.statement.options(source_filter)

    @event.listens_for(factory, "before_flush")
    def validate(db, context, instances):
        if not db.info.get("private_recovery"):
            for item in db.new:
                if isinstance(item, Claim):
                    check_new(db, item)


def history_condition(db=None):
    if db is not None and predates_history(db):
        return true()
    return visible(Request.owner_id, Request.id, "memory_turn")
