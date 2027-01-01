"""Bounded structured summarization; no new provider dependencies or chat prompt."""

import json
import threading
import time

import httpx

from ada.agent_provider import _agent_logging, strict_object
from ada.consolidation import MAX_OUTPUT_BYTES
from ada.providers import Completion, ProviderError


class OllamaConsolidator:
    id = "ollama"

    def __init__(self, settings, transport=None):
        self.settings, self.transport, self.model = settings, transport, settings.ollama_model

    def complete(self, messages, schema, *, cancel=None, timeout=60, temperature=0):
        previous = getattr(_agent_logging, "active", False)
        _agent_logging.active = True
        try:
            return self._complete(messages, schema, cancel, timeout, temperature)
        finally:
            _agent_logging.active = previous

    def _complete(self, messages, schema, cancel, timeout, temperature):
        started = time.monotonic()
        timeout = min(60, self.settings.timeout_seconds, timeout)
        done = threading.Event()
        watcher = None

        def check():
            if cancel is not None and cancel.is_set():
                raise ProviderError("provider_cancelled")
            if time.monotonic() - started >= timeout:
                raise ProviderError("provider_timeout")

        def interrupt(response):
            while not done.wait(0.025):
                try:
                    check()
                except ProviderError:
                    try:
                        response.close()
                    except Exception:
                        pass
                    return

        check()
        try:
            with httpx.Client(
                base_url=self.settings.ollama_url,
                timeout=httpx.Timeout(timeout, connect=min(timeout, 5)),
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                with client.stream(
                    "POST",
                    "/api/chat",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "format": schema,
                        "stream": False,
                        "think": False,
                        "keep_alive": self.settings.ollama_keep_alive,
                        "options": {
                            "temperature": temperature,
                            "num_ctx": self.settings.structured_context_tokens,
                            "num_predict": 2048,
                        },
                    },
                ) as response:
                    check()
                    if cancel is not None:
                        watcher = threading.Thread(target=interrupt, args=(response,), daemon=True)
                        watcher.start()
                    if response.status_code == 404:
                        raise ProviderError("model_not_found")
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes(chunk_size=4096):
                        check()
                        body.extend(chunk)
                        if len(body) > 65536 or time.monotonic() - started > timeout:
                            raise ProviderError("provider_timeout")
                check()
                data = json.loads(
                    body,
                    object_pairs_hook=strict_object,
                    parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")),
                )
            message = data["message"]
            value = message["content"]
            if (
                data.get("done") is not True
                or data.get("model") != self.model
                or message.get("tool_calls")
                or message.get("thinking")
                or message.get("role") != "assistant"
                or not isinstance(value, str)
                or not value.strip()
                or len(value.encode("utf-8")) > MAX_OUTPUT_BYTES
            ):
                raise ProviderError("provider_unavailable")
            return Completion(value, self.model)
        except httpx.TimeoutException:
            raise ProviderError("provider_timeout") from None
        except (httpx.HTTPError, ValueError, TypeError, KeyError, UnicodeError):
            check()
            raise ProviderError("provider_unavailable") from None
        finally:
            done.set()
            if watcher:
                watcher.join(1)
