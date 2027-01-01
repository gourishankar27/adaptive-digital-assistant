"""ADA's voice for the owner's phone: Breeze speaks here and the sound leaves while it is being made.

Breeze runs in its own container without a network, through ops/speech-runtime/breeze_voice.py.
The words and the sound stay in memory. They are never logged or stored.
"""

import asyncio
import json
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from queue import Empty, SimpleQueue
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.background import BackgroundTask

from ada.errors import ServiceError
from ada.evidence import validate_text
from ada.web_broker import docker_environment

PROTOCOL = "ada-laptop-voice-v1"
MEDIA = "application/vnd.ada.speech"
RATE = 24_000
FAILED = object()
NEEDED = ("voice/breeze_voice.py", "voice/voice.wav", "small/voice.pt", "small/reader.pt")


class SpeechInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=12_000, repr=False)

    @field_validator("text")
    @classmethod
    def words(cls, value):
        if not validate_text(value).strip():
            raise ValueError("text cannot be blank")
        return value


class LaptopVoiceOutput(BaseModel):
    version: Literal["ada-laptop-voice-v1"] = PROTOCOL
    state: Literal["off", "starting", "ready"]


class Talk:
    """One text that is being spoken."""

    def __init__(self, owner, process):
        self.owner, self.process = owner, process
        self.sound, self.stopped = SimpleQueue(), False


class LaptopVoice:
    """Keeps one Breeze ready while the phone uses it. It speaks one text at a time."""

    def __init__(self, folder, *, command=None, idle=3600, loading=240, hang=15, retry=30):
        self.folder = Path(folder) if folder else None
        self._command = command
        self.idle, self.loading, self.hang, self.retry = idle, loading, hang, retry
        self._lock = threading.Lock()  # The fields below. Never held while waiting.
        self._pipe = threading.Lock()  # One order at a time, in the same order as _talks.
        self._process = self._name = self._timer = None
        self._ready = self._closed = False
        self._not_before = 0.0
        self._talks = deque()

    def available(self):
        return self.folder is not None and all((self.folder / part).is_file() for part in NEEDED)

    def state(self):
        with self._lock:
            return "ready" if self._ready else "starting" if self._process else "off"

    def command(self, name):
        if self._command:
            return self._command
        folder = self.folder.resolve()
        return [
            *("docker", "run", "--interactive", "--rm", "--pull=never", "--name", name),
            *("--gpus=all", "--network=none", "--log-driver=none", "--cap-drop=ALL"),
            *("--security-opt=no-new-privileges", "--shm-size=2g", "--env=HF_HUB_OFFLINE=1"),
            "--env=TORCHINDUCTOR_CACHE_DIR=/cache/inductor",
            *("--volume", f"{folder}/cache:/cache", "--volume", f"{folder}:/breeze:ro"),
            "ada-breeze",
            *("python", "/breeze/voice/breeze_voice.py"),
        ]

    def prepare(self):
        """Start Breeze unless it runs. It needs about a minute, so this does not wait for it."""
        if not self.available():
            raise ServiceError(503, "laptop_voice_unavailable")
        with self._lock:
            if self._process:
                if self._ready:
                    self._watch(self.idle)
            elif not self._closed and time.monotonic() >= self._not_before:
                self._not_before = time.monotonic() + self.retry
                self._name = f"ada-phone-breeze-{time.time_ns()}"
                try:
                    self._process = subprocess.Popen(
                        self.command(self._name),
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        env=docker_environment(),
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except OSError:
                    return "off"
                threading.Thread(target=self._read, args=(self._process,), daemon=True).start()
                self._watch(self.loading)
        return self.state()

    def _watch(self, seconds):
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(seconds, self._unused, (self._process,))
        self._timer.daemon = True
        self._timer.start()

    def _unused(self, process):
        """Nobody used Breeze for a while, or it did not become ready in time."""
        with self._lock:
            if self._process is not process:
                return
            if self._ready and self._talks:
                self._watch(self.idle)
                return
        self._end(process)

    def _read(self, process):
        """Hand out what Breeze sends. breeze_voice.py describes the frames."""
        try:
            while len(head := process.stdout.read(5)) == 5:
                data = process.stdout.read(int.from_bytes(head[1:], "little"))
                kind = head[:1]
                with self._lock:
                    if self._process is not process:
                        return
                    if kind == b"R":
                        if data != str(RATE).encode():
                            return
                        self._ready = True
                        self._watch(self.idle)
                    elif kind == b"A" and self._talks:
                        if not self._talks[0].stopped:
                            self._talks[0].sound.put(data)
                    elif kind in (b"E", b"X") and self._talks:
                        talk = self._talks.popleft()
                        talk.sound.put(None if kind == b"E" and not talk.stopped else FAILED)
        except (OSError, ValueError):
            pass  # The pipe closed.
        finally:
            self._end(process)

    def _end(self, process):
        with self._lock:
            if self._process is not process:
                return
            name, self._process, self._ready = self._name, None, False
            self._timer.cancel()
            while self._talks:
                self._talks.popleft().sound.put(FAILED)
        threading.Thread(target=self._clean, args=(process, name), daemon=True).start()

    def _clean(self, process, name):
        """Breeze ends by itself when its input closes. Remove the container if it does not."""
        try:
            # The raw file, because closing the buffered one waits for a write that is stuck.
            process.stdin.raw.close()
        except OSError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if not self._command:
                try:
                    subprocess.run(
                        ["docker", "rm", "--force", name],
                        env=docker_environment(),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=15,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
            process.kill()
            process.wait()

    def _order(self, process, **order):
        process.stdin.write(json.dumps(order).encode() + b"\n")
        process.stdin.flush()

    def speak(self, owner, text):
        """Begin to speak. An owner's new text replaces the one before it."""
        if self.prepare() != "ready":
            raise ServiceError(503, "laptop_voice_not_ready")
        with self._pipe:
            with self._lock:
                if not self._ready:
                    raise ServiceError(503, "laptop_voice_not_ready")
                process = self._process
                playing = [talk for talk in self._talks if not talk.stopped]
                if any(talk.owner != owner for talk in playing):
                    raise ServiceError(503, "laptop_voice_busy")
                for earlier in playing:
                    earlier.stopped = True
                talk = Talk(owner, process)
                self._talks.append(talk)
            try:
                if playing:
                    self._order(process, stop=True)
                self._order(process, say=text)
            except (OSError, ValueError):
                self._end(process)
                raise ServiceError(503, "laptop_voice_not_ready") from None
        return talk

    def next(self, talk):
        """The next sound, or None after the last. Raises when Breeze failed or hangs."""
        try:
            sound = talk.sound.get(timeout=self.hang)
        except Empty:
            self._end(talk.process)
            sound = FAILED
        if sound is FAILED:
            raise ServiceError(503, "laptop_voice_stopped")
        return sound

    def stop(self, talk):
        with self._pipe:
            with self._lock:
                if talk.stopped or talk not in self._talks:
                    return
                talk.stopped = True
            try:
                self._order(talk.process, stop=True)
            except (OSError, ValueError):
                self._end(talk.process)

    def close(self):
        with self._lock:
            self._closed, process = True, self._process
        if process:
            self._end(process)


def laptop_voice_router(voice, current_user, error_responses):
    router = APIRouter(prefix="/v1/laptop-voice", tags=["laptop voice"])
    private = Depends(current_user)

    @router.post("/prepare", response_model=LaptopVoiceOutput, responses=error_responses(401, 503))
    def prepare(owner: str = private):
        """Start the voice if it is not running and say whether it can speak."""
        return {"state": voice.prepare()}

    @router.post(
        "/speech",
        response_class=StreamingResponse,
        description="Frames of one letter, a 4-byte little-endian length and the data, sent while "
        "the sound is being made. A is signed 16-bit little-endian PCM, mono, 24 kHz. E is the end. "
        "A body without E means that the voice failed.",
        responses={
            200: {"content": {MEDIA: {"schema": {"type": "string", "format": "binary"}}}},
            **error_responses(401, 422, 503),
        },
    )
    def speech(body: SpeechInput, request: Request, owner: str = private):
        talk = voice.speak(owner, body.text)
        principal = request.scope["ada.principal"]
        security = request.app.state.security

        def piece(check):
            sound = voice.next(talk)
            if check and not security.current(principal):
                raise ServiceError(401, "invalid_token")
            kind, data = (b"E", b"") if sound is None else (b"A", sound)
            return kind + len(data).to_bytes(4, "little") + data

        async def sound():
            checked = time.monotonic()
            try:
                while not await request.is_disconnected():
                    check = time.monotonic() - checked > 1
                    frame = await asyncio.to_thread(piece, check)
                    if check:
                        checked = time.monotonic()
                    yield frame
                    if frame[:1] == b"E":
                        return
            except ServiceError:
                pass  # The phone sees that the end is missing.
            finally:
                asyncio.get_running_loop().run_in_executor(None, voice.stop, talk)

        return StreamingResponse(
            sound(),
            media_type=MEDIA,
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
            background=BackgroundTask(voice.stop, talk),
        )

    return router
