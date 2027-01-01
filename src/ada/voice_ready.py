"""Short cooperative contention window for the existing phone and laptop transport."""

import asyncio
import time

from sqlalchemy import select

from ada.errors import ServiceError
from ada.history_models import HistoryRecord


def access(f, principal, *, bound=None):
    """Optional wait applies to this owner's device, never grants speech or data access."""
    if "voice_ready" not in f.names:
        return None
    with f.locked(principal) as (db, user):
        ids = (
            [bound[0]]
            if bound
            else db.scalars(
                select(HistoryRecord.scope_id)
                .where(
                    HistoryRecord.owner_id == user.id,
                    HistoryRecord.kind == "feature_grants",
                    HistoryRecord.quarantined.is_(False),
                )
                .order_by(HistoryRecord.scope_id)
            )
        )
        for sid in ids:
            try:
                state = f.require(db, user, sid, "voice_ready")
            except ServiceError as error:
                if error.status >= 500:
                    raise
                continue
            return sid, state.epoch, state.revision
    return None


async def admit(request, voice, owner, principal, text):
    f = request.app.state.features
    client = (principal.session_id, principal.credential_id)
    until = time.monotonic() + 2.45
    generation = voice.generation
    ticket = None

    async def send():
        # Cancellation while the pipe is being written must still release its turn.
        task = asyncio.create_task(
            asyncio.to_thread(voice.speak, owner, text, client=client, ticket=ticket)
        )

        def abandoned(done):
            if not done.cancelled() and done.exception() is None:
                asyncio.get_running_loop().run_in_executor(None, voice.stop, done.result())

        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            task.add_done_callback(abandoned)
            raise

    try:
        return await send()
    except ServiceError as error:
        if error.code != "laptop_voice_busy":
            raise
    busy = ServiceError(503, "laptop_voice_busy")

    async def limit(bound=None):
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(access, f, principal, bound=bound),
                max(0, until - time.monotonic()),
            )
        except TimeoutError:
            raise busy from None

    grant = await limit()
    if not grant:
        raise busy
    ticket = object()
    with voice._lock:
        if len(voice.line) >= 16:
            raise busy
        voice.line.append(ticket)
    try:
        while time.monotonic() < until:
            if await request.is_disconnected():
                raise busy
            with voice._lock:
                if not voice._ready or voice.generation != generation or voice.pressure.held():
                    raise busy
                turn = voice.line[0] is ticket and not voice._current
            if turn:
                if await limit(grant) != grant:
                    raise busy
                if time.monotonic() >= until or await request.is_disconnected():
                    raise busy
                return await send()
            await asyncio.sleep(0.035)
        raise busy
    finally:
        with voice._lock:
            voice.line.remove(ticket)
