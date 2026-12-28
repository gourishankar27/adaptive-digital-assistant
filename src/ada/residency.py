"""One worker's admission and optional local model release on ordered shutdown."""

from contextlib import contextmanager
from ipaddress import ip_address
from threading import Condition
from urllib.parse import urlsplit

import httpx


class GenerationCapacity:
    """Bounded slots. A waiting foreground handoff wins over opportunistic jobs."""

    def __init__(self, maximum):
        self._cond = Condition()
        self._value = self.maximum = maximum
        self.foreground_waiters = 0
        self._releasing = False

    def acquire(self, blocking=True, timeout=None):
        with self._cond:
            if not blocking:
                if self.foreground_waiters or not self._value:
                    return False
            else:
                self.foreground_waiters += 1
                self._cond.notify_all()
                try:
                    if not self._cond.wait_for(lambda: self._value > 0, timeout):
                        return False
                finally:
                    self.foreground_waiters -= 1
            self._value -= 1
            return True

    def release(self):
        with self._cond:
            if self._releasing or self._value >= self.maximum:
                raise ValueError("No generation lease to release")
            self._value += 1
            self._cond.notify_all()

    @contextmanager
    def reserve_idle(self):
        with self._cond:
            free = self._value == self.maximum and not self.foreground_waiters
            if free:
                self._value = 0
                self._releasing = True
        try:
            yield free
        finally:
            if free:
                with self._cond:
                    self._releasing = False
                    self._value = self.maximum
                    self._cond.notify_all()


def release_idle(settings, capacity, transport=None):
    """Internal shutdown hook for an operator-designated exclusive worker."""
    if not settings.ollama_release_on_shutdown:
        return "disabled"
    try:
        parsed = urlsplit(settings.ollama_url)
        if (
            settings.provider != "ollama"
            or parsed.scheme not in {"http", "https"}
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
            or parsed.password is not None
            or not ip_address(parsed.hostname).is_loopback
        ):
            return "unsupported"
    except (TypeError, ValueError):
        return "unsupported"
    model = settings.ollama_model
    with capacity.reserve_idle() as available:
        if not available:
            return "busy"
        try:
            with httpx.Client(
                base_url=settings.ollama_url,
                transport=transport,
                timeout=2,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                loaded = client.get("/api/ps").raise_for_status().json()["models"]
                if not isinstance(loaded, list):
                    return "unavailable"
                matches = [m for m in loaded if m.get("name") == model]
                if not matches:
                    return "idle"
                if len(matches) != 1 or matches[0].get("remote_host"):
                    return "unsupported"
                response = client.post(
                    "/api/generate", json={"model": model, "keep_alive": 0, "stream": False}
                )
                data = response.raise_for_status().json()
                if (
                    data.get("model") == model
                    and data.get("done") is True
                    and data.get("done_reason") == "unload"
                ):
                    return "released"
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
            pass
    return "unavailable"
