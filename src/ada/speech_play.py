"""Only known public speech fragments can cross the provisional boundary."""

import base64
import re
import threading
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import select

from ada.errors import ServiceError
from ada.models import Event, Request, RetrievalTrace, now_ms
from ada.speech_contracts import Binding
from ada.speech_worker import invoke
from ada.stream_models import StreamAttempt
from ada.work_contracts import WorkInput

PLAY = "laptop_playback"
TOPICS = {
    "triangle",
    "square",
    "circle",
    "rectangle",
    "polygon",
    "cube",
    "sphere",
    "hexagon",
    "kalman filter",
    "algorithm",
    "robot",
    "sensor",
    "servo",
    "loop",
    "vector",
    "matrix",
    "function",
    "variable",
    "neural network",
    "planet",
    "star",
}
# Positive disclosure grammar. Unfamiliar nouns, numbers and instructions stay on screen.
PUBLIC = set(
    """a an the is are of in on to for with from by as and or that where which can has have its
three four five six two one equal straight right angles angle sides side lines line points point vertices
corners flat closed shape shapes round curved plane polygon polygons dimensional space surface faces edges
distance center radius diameter all each also same length every any simple example like this these it
step steps set instructions solve problem sequence values numbers rows columns data input output process
uses combines measurements predictions estimates state noise uncertainty over time new information
prediction update model mathematical method estimate system control device mechanical physical environment
signals into signal current motion position feedback senses changes measures rotates turns actions repeats
until condition met block code stores value represents list objects layers learns patterns training
gas ball hot light heat energy around gravity large body object orbits emits produces
""".split()
) | set(" ".join(TOPICS).split())


def stable(text, completed):
    result = []
    cursor = 0
    while len(result) < 8:
        m = re.compile(r"\s*([A-Z][A-Za-z ]{9,198}\.)(?=\s|\Z)").match(text, cursor)
        if not m:
            break
        line = m[1]
        cursor = m.end()
        if not completed and m.end() == len(text):
            break
        if not set(line[:-1].lower().split()) <= PUBLIC or len(line.split()) < 4:
            break
        result.append(line)
    return result


class PlayRequest(Binding):
    request_id: UUID
    attempt: int = Field(ge=1, le=1000000, strict=True)
    sentence: int = Field(ge=0, le=8, strict=True)
    frame: int = Field(ge=0, lt=96, strict=True)


class PlaybackFrame(WorkInput):
    binding: PlayRequest
    voice: Literal["Bella"] = "Bella"
    rate: Literal[24000] = 24000
    pcm: str = Field(max_length=16000, repr=False)
    last: bool
    complete: bool


def changed():
    raise ServiceError(409, "speech_changed")


def permitted(service, args, body):
    owner, scope, _ = args
    rid = str(body.request_id)
    with service.locked(*args, PLAY) as (db, user, grant):
        if body.epoch != user.data_epoch:
            raise ServiceError(410, "speech_expired")
        request = db.get(Request, (owner, rid))
        trace = db.get(RetrievalTrace, (owner, rid))
        row = db.get(StreamAttempt, (owner, rid, body.attempt))
        if not request or not trace or trace.scope_id != scope:
            raise ServiceError(404, "speech_missing")
        if (
            not row
            or request.attempt != body.attempt
            or row.state not in ("running", "completed")
            or row.state != request.status
            or row.state == "running"
            and row.deadline_at < now_ms()
        ):
            changed()
        query = db.scalar(
            select(Event.content).where(
                Event.owner_id == owner,
                Event.request_id == rid,
                Event.role == "user",
                Event.trust_class == "user_explicit",
            )
        )
        prompt = re.fullmatch(
            r"(?:what is|what's|explain|define) (?:an? |the )?([a-z ]+)[?.]?",
            (query or "").lower().strip(),
        )
        if (
            not prompt
            or prompt[1] not in TOPICS
            or trace.selected
            or trace.document_selected
            or (request.learning_snapshot or {}).get("continuity")
            or sum(m.get("role") == "user" for m in request.messages) != 1
        ):
            raise ServiceError(409, "speech_wait")
        terminal = row.state == "completed"
        text = (request.response or "") if terminal else row.provisional
        lines = stable(text, terminal)
        if body.sentence >= len(lines):
            if (
                terminal
                and lines
                and body.sentence == len(lines)
                and not body.frame
                and " ".join(lines) == " ".join(text.split())
            ):
                return None, True, grant.revision, grant.sequence
            raise ServiceError(409, "speech_wait")
        complete = (
            terminal
            and body.sentence == len(lines) - 1
            and " ".join(lines) == " ".join(text.split())
        )
        return lines[body.sentence], complete, grant.revision, grant.sequence


class Playback:
    def __init__(self, service):
        self.service = service
        self.lock = threading.Lock()
        self.key = None
        self.timer = None
        self.data = bytearray()
        self.sent = -1
        self.synthesize = self.native
        self.stop = threading.Event()

    def native(self, text, stop):
        settings = self.service.settings
        payload = invoke(settings, settings.speech_pack, "synthesize", text, b"", stop)
        return bytearray(base64.b64decode(payload["pcm"], validate=True))

    def discard(self):
        self.stop.set()
        if self.timer:
            self.timer.cancel()
        self.key = None
        self.sent = -1
        self.data[:] = bytes(len(self.data))
        self.data.clear()

    def clear(self):
        with self.lock:
            self.discard()

    def expire(self):
        with self.lock:
            if threading.current_thread() is self.timer:
                self.discard()

    def frame(self, args, body):
        line, complete, revision, sequence = permitted(self.service, args, body)
        if line is None:
            return PlaybackFrame(binding=body, pcm="", last=True, complete=True)
        key = (
            *args[:2],
            args[2].digest,
            revision,
            sequence,
            body.device_id,
            body.stream_id,
            body.request_id,
            body.attempt,
            body.sentence,
            line,
        )
        if not self.lock.acquire(False):
            raise ServiceError(409, "speech_busy")
        try:
            if key != self.key:
                if body.frame:
                    changed()
                self.discard()
                self.stop = threading.Event()
                if not self.service.slot.acquire(False):
                    raise ServiceError(409, "speech_busy")
                try:
                    self.data = self.synthesize(line, self.stop)
                    if not 2 <= len(self.data) <= 1152000 or len(self.data) % 2:
                        raise ValueError()
                except Exception:
                    self.discard()
                    raise ServiceError(503, "speech_unavailable") from None
                finally:
                    self.service.slot.release()
                self.key = key
                self.timer = threading.Timer(25, self.expire)
                self.timer.daemon = True
                self.timer.start()
            if body.frame not in (self.sent, self.sent + 1) or body.frame * 12000 >= len(self.data):
                changed()
            current = permitted(self.service, args, body)
            if (current[0], *current[2:]) != (line, revision, sequence):
                changed()
            end = (body.frame + 1) * 12000
            self.sent = body.frame
            return PlaybackFrame(
                binding=body,
                pcm=base64.b64encode(self.data[end - 12000 : end]).decode(),
                last=end >= len(self.data),
                complete=end >= len(self.data) and current[1],
            )
        finally:
            self.lock.release()
