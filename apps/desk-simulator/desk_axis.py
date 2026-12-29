"""Pure virtual yaw. Only the local UI may arm an in-memory session."""

from dataclasses import dataclass, fields


@dataclass(frozen=True, slots=True, repr=False)
class Frame:
    session: object
    seq: int
    issued_ms: int
    expires_ms: int
    yaw: int
    cue: str = "neutral"
    version: int = 1


@dataclass(frozen=True, slots=True, repr=False)
class Context:
    mode: str = "auto"
    delivery: bool = False
    private_space: bool = False
    focus: bool = False
    guests: bool = False
    quiet: bool = False
    call: bool = False
    shared: bool = False
    sensitive: bool = False
    expressions: bool = False
    noisy: bool = False

    def permitted(self):
        return (
            type(self.mode) is str
            and self.mode == "home"
            and all(type(getattr(self, f.name)) is bool for f in fields(self) if f.name != "mode")
            and self.private_space
            and self.delivery
            and not (
                self.focus
                or self.guests
                or self.quiet
                or self.call
                or self.shared
                or self.sensitive
            )
        )


def counter(value):
    return type(value) is int and 0 <= value < 2**63


class Axis:
    """Use on one event loop. Never interpret input as instructions or code."""

    def __init__(self):
        self.angle = 0.0
        self._context = Context()
        self._time = 0
        self.faulted = False
        self.starts = 0
        self.last_age = None
        self._hold("disabled")

    def _hold(self, reason):
        self._key = None
        self.seq = 0
        self.reason = reason
        self.cue = "neutral"
        self.moving = False
        self._until = None
        self._from = self._to = self.angle
        return False

    @property
    def armed(self):
        return self._key is not None

    def _clock(self, now):
        if not counter(now) or now < self._time:
            return self._hold("clock")
        self._time = now
        return True

    @property
    def permitted(self):
        return self._context.permitted()

    def set_context(self, value):
        allowed = type(value) is Context and value.permitted()
        self._context = value if allowed else Context()
        self._hold("disabled" if allowed else "policy")

    def arm(self, now):
        if not self.permitted:
            self._hold("policy")
            return None
        if self.faulted or self.armed or not self._clock(now):
            return None
        self._key = object()
        self._since = now
        self._pulse = now
        self.reason = "ready"
        return self._key

    def stop(self):
        self._hold("stopped")

    def ambiguous(self):
        self._hold("ambiguous")

    def disconnect(self):
        self.faulted = True
        self._hold("disconnect")

    def sensor(self):
        self.faulted = True
        self._hold("sensor")

    def restart(self):
        # Preserve the pose and any local interlock, discard all authority.
        self._hold("restart")

    def recover(self):
        self.faulted = False
        self._hold("disabled")

    def beat(self, session, now):
        if not self._live(now):
            return False
        if session is not self._key:
            return self._hold("session")
        self._pulse = now
        return True

    def _live(self, now):
        if not self.armed or not self._clock(now):
            return False
        if not self.permitted:
            return self._hold("policy")
        if self._until is not None and now >= self._until:
            return self._hold("expired")
        if now - self._pulse >= 300:
            return self._hold("heartbeat")
        return True

    def receive(self, packet, now):
        if not self._live(now):
            return False
        if type(packet) is not Frame:
            return self._hold("invalid")
        if packet.session is not self._key:
            return self._hold("session")
        if (
            not counter(packet.version)
            or packet.version != 1
            or not counter(packet.seq)
            or not 1 <= packet.seq <= 2147483647
            or not counter(packet.issued_ms)
            or not counter(packet.expires_ms)
            or type(packet.yaw) is not int
            or abs(packet.yaw) > 35
            or type(packet.cue) is not str
            or packet.cue not in ("neutral", "acknowledge", "rest")
        ):
            return self._hold("invalid")
        if packet.seq != self.seq + 1:
            return self._hold("sequence")
        if not (
            self._since <= packet.issued_ms <= now < packet.expires_ms
            and now - packet.issued_ms < 250
            and packet.expires_ms - packet.issued_ms <= 2200
        ):
            return self._hold("stale")
        if self.moving:
            return self._hold("busy")
        self.cue = (
            packet.cue if self._context.expressions and not self._context.noisy else "neutral"
        )
        self.seq = packet.seq
        self.last_age = now - packet.issued_ms
        self._until = packet.expires_ms
        self._from = self.angle
        self._to = packet.yaw
        travel = abs(self._to - self.angle)
        self._duration = max(400, round(travel * 22))
        self._start = now
        self.moving = travel > 2
        self.reason = "attentive" if self.moving else "settled"
        self.starts += int(self.moving)
        return True

    def tick(self, now):
        if not self._live(now) or not self.moving:
            return
        t = (now - self._start) / self._duration
        if t >= 1:
            self.angle = float(self._to)
            self.moving = False
            self.reason = "settled"
            return
        # Quintic ease has zero speed and acceleration at both ends.
        fraction = t * t * t * (10 + t * (-15 + 6 * t))
        self.angle = self._from + (self._to - self._from) * fraction
