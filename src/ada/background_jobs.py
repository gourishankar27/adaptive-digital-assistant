"""Adapters for approved records. Selection returns opaque cursors, never sessions."""

from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import select

from ada.background import Task
from ada.errors import ServiceError
from ada.features import require
from ada.idle_work import Unit
from ada.models import RetrievalTrace
from ada.records import DAY, Records


@contextmanager
def reservation(f, owner, sid, unit, window):
    ticket = f.idle.claim(owner, sid, unit, window)
    try:
        yield ticket
    except Exception:
        try:
            f.idle.abandon(ticket, "cancelled" if ticket.cancel.is_set() else "failed")
        except ServiceError:
            pass
        raise
    finally:
        f.idle._remove(ticket)


def generate(
    f, owner, sid, unit, window, route, schema, prepare, publish, *, validate, creative=False
):
    with reservation(f, owner, sid, unit, window) as ticket:

        def finish(db, user, result):
            return f.idle.finish_in(db, user, ticket, lambda db, user: publish(db, user, result))

        return f.generation.run(
            None,
            sid,
            unit.feature,
            unit.revision,
            route,
            schema,
            prepare,
            finish,
            validate=validate,
            owner=owner,
            background=True,
            automatic=True,
            cancel=ticket.cancel,
            creative=creative,
        )


def register(runner):
    from ada import memory_checks, night_memory, opinions, recall_trial, style_methods

    f = runner.f

    def memory(s, state):
        _, batch = night_memory.select_batch(f, s)
        if batch:
            owner, sid = s.user.id, s.scope
            return Task(
                "memory",
                "night_memory",
                batch.checkpoint,
                lambda w: f.nights.run(None, sid, owner=owner, window=w),
            )

    def check(s, state):
        for row, _, _ in recall_trial.active(s):
            address = s.address(recall_trial.R, [row.id, s.instant // DAY])
            if not s.find(recall_trial.R, address):
                owner, sid, key = s.user.id, s.scope, row.id
                return Task(
                    "tests",
                    "memory_test",
                    address,
                    lambda w: f.trials.run(None, sid, key, owner=owner, window=w),
                )

    def repairs(s, state):
        owner, sid = s.user.id, s.scope
        _, item, cursor = memory_checks.cursor(s, state)
        if item and not cursor and item.cutoff // DAY >= s.instant // DAY:
            return
        key = s.address("idle_run", ["repair", cursor, s.instant // DAY, state.revision])

        def execute(w):
            job = Unit("repair", "memory_checks", key, w.start, w.end, state.revision)

            def current(db, user):
                return Records(f.history, db, user, sid, instant=f.idle.clock())

            def prep(db, user):
                current_cursor = memory_checks.cursor(current(db, user), state)[2]
                require(current_cursor == cursor)
                return cursor

            return f.idle.run(
                owner,
                sid,
                job,
                w,
                prepare=prep,
                produce=lambda ticket, cancel: ticket,
                publish=lambda db, user, ticket: memory_checks.scan(
                    current(db, user), state, ticket
                ),
            )

        return Task("repair", "memory_checks", key, execute, model=False)

    def forget(s, state):
        from ada.forget import ForgetAction
        from ada.memory_visibility import recovery

        if not f.forget.publish:
            return
        for row in s.db.scalars(s._rows("memory_hidden").filter_by(quarantined=False)):
            if s.open(row).until > s.instant:
                continue
            owner, sid, key = s.user.id, s.scope, row.anchor
            operation = s.address("idle_run", ["expiry", row.id, row.revision])

            def execute(w):
                job = Unit("repair", "forget", operation, w.start, w.end, state.revision)
                with reservation(f, owner, sid, job, w) as ticket, f.forget.publish:
                    with f.locked(None, sid, owner=owner) as (db, user), recovery(db):

                        def erase(db, user):
                            store = Records(f.history, db, user, sid, instant=f.idle.clock())
                            hidden = store.find("memory_hidden", key)
                            require(hidden and store.open(hidden).until <= store.instant)
                            body = ForgetAction(
                                operation_id=operation,
                                epoch=state.epoch,
                                expected_revision=state.revision,
                                action="erase",
                            )
                            return f.forget.review(store, key, body, automatic=True)

                        f.idle.finish_in(db, user, ticket, erase)
                    f.forget.write_floor()

            return Task("repair", "forget", operation, execute, model=False)

    def style(s, state):
        cue = next(iter(f.methods.board(s.db, s.user, s.scope, state).proposals()), None)
        if cue:
            cue = cue[0]
            owner, sid = s.user.id, s.scope
            body = style_methods.Action(
                action="propose",
                target=cue.id,
                stamp=cue.stamp,
                operation_id=uuid4(),
                epoch=state.epoch,
                expected_revision=state.revision,
            )

            def execute(w):
                unit = Unit("creative", "style", str(cue.stamp), w.start, w.end, state.revision)
                return f.methods.run(None, sid, body, scheduled=(owner, unit, w))

            return Task("creative", "style", str(cue.stamp), execute)

    def views(s, state):
        if f.readings.enabled:
            from ada.reading_effects import reflection_task

            return reflection_task(f, s, state)
        # Compatibility with old, explicitly marked arguments when replaying fixtures.
        q = (
            select(RetrievalTrace.request_id)
            .filter_by(owner_id=s.user.id, scope_id=s.scope)
            .order_by(RetrievalTrace.created_at.desc())
            .limit(24)
        )
        for key in s.db.scalars(q):
            try:
                draft, _ = f.positions.draft(s, "argument", key)
            except ServiceError:
                continue
            if not draft.duplicate:
                owner, sid = s.user.id, s.scope
                body = opinions.Action(
                    action="consider",
                    target=draft.id,
                    stamp=draft.stamp,
                    operation_id=uuid4(),
                    epoch=state.epoch,
                    expected_revision=state.revision,
                )

                def execute(w):
                    job = Unit(
                        "creative", "opinions", str(draft.stamp), w.start, w.end, state.revision
                    )
                    return f.positions.act(None, sid, body, scheduled=(owner, job, w))

                return Task("creative", "opinions", str(draft.stamp), execute)

    def expired_records(s, state):
        from sqlalchemy import or_

        from ada.history_models import HistoryRecord as Row
        from ada.records import POLICIES

        if not f.forget.publish or not f.forget.write_floor:
            return
        due = or_(
            *[
                (Row.kind == k) & (Row.created_at + rule.days * DAY <= s.instant)
                for k, rule in POLICIES.items()
                if rule.days is not None
            ]
        )
        if not s.db.scalar(
            select(Row.id)
            .where(
                Row.owner_id == s.user.id, Row.scope_id == s.scope, Row.quarantined.is_(False), due
            )
            .limit(1)
        ):
            return
        owner, sid = s.user.id, s.scope
        key = s.address("idle_run", ["retention", s.instant // DAY])
        if old := s.find("idle_run", s.address("idle_run", ["repair", "background", key])):
            if s.open(old).status == "completed":
                return

        def execute(w):
            job = Unit("repair", "background", key, w.start, w.end, state.revision)
            with reservation(f, owner, sid, job, w) as ticket, f.forget.publish:
                with f.locked(None, sid, owner=owner) as (db, user):

                    def compact(db, user):
                        return f.idle.compact_in(
                            db,
                            user,
                            sid,
                            limit=50,
                            confirm=lambda: f.forget.write_floor(prepare=True),
                        )

                    f.idle.finish_in(db, user, ticket, compact)
                f.forget.write_floor()

        return Task("repair", "background", key, execute, model=False)

    runner.providers.update(
        forget=forget,
        background=expired_records,
        memory_checks=repairs,
        night_memory=memory,
        memory_test=check,
        style=style,
        opinions=views,
    )
