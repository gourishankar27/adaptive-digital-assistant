"""Owner-operated Google sign-in, limited to read-only scopes and kept on this laptop.

The refresh credential is encrypted for the current Windows user. It never enters
the database, a log, a model prompt or an API response.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from ada.host_security import (
    HostError,
    atomic_json,
    no_redirect,
    private_directory,
    protect,
    unprotect,
)

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPES = (
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly",
)
PURPOSE = b"ADA-google-account-v1"
FORMAT = "ada-google-account-v1"
SIGN_IN_SECONDS = 300


class GoogleError(Exception):
    """Only fixed codes; provider text, tokens and private content never enter it."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def default_root():
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise GoogleError("google_windows_required")
    return Path(root) / "ADA/google"


def load_client(path):
    """Read the desktop client file downloaded from Google Cloud."""
    try:
        path = Path(path)
        if path.stat().st_size > 16384:
            raise ValueError
        client = json.loads(path.read_bytes())["installed"]
        client_id, secret = client["client_id"], client.get("client_secret", "")
        if not isinstance(client_id, str) or not isinstance(secret, str):
            raise ValueError
        if not client_id.endswith(".apps.googleusercontent.com"):
            raise ValueError
        return {"client_id": client_id, "client_secret": secret}
    except (OSError, ValueError, KeyError, TypeError):
        raise GoogleError("google_desktop_client_file_required") from None


class AccountStore:
    """One encrypted credential file. Tests inject the cipher; production uses DPAPI."""

    def __init__(self, root=None, encrypt=None, decrypt=None, prepare=private_directory):
        self.root = Path(root) if root else default_root()
        self.path = self.root / "account.json"
        self.encrypt = encrypt or (lambda data: protect(data, PURPOSE))
        self.decrypt = decrypt or (lambda data: unprotect(data, PURPOSE))
        self.prepare = prepare

    def ready(self):
        """Find storage problems before asking the owner to sign in."""
        try:
            self.prepare(self.root)
            if self.decrypt(self.encrypt(b"probe")) != b"probe":
                raise OSError
        except (HostError, OSError, subprocess.SubprocessError):
            raise GoogleError("google_storage_unavailable") from None

    def save(self, account):
        try:
            sealed = self.encrypt(json.dumps({"format": FORMAT, **account}).encode("utf-8"))
            atomic_json(
                self.path, {"format": FORMAT, "sealed": base64.b64encode(sealed).decode("ascii")}
            )
        except (HostError, OSError):
            raise GoogleError("google_storage_unavailable") from None

    def load(self):
        try:
            no_redirect(self.path)
            if not self.path.is_file():
                raise GoogleError("google_not_connected")
            envelope = json.loads(self.path.read_bytes())
            account = json.loads(self.decrypt(base64.b64decode(envelope["sealed"], validate=True)))
            if account["format"] != FORMAT or not account["refresh_token"]:
                raise ValueError
            require_read_only(account["scopes"])
            return account
        except (HostError, OSError, ValueError, KeyError, TypeError):
            raise GoogleError("google_storage_unavailable") from None

    def delete(self):
        try:
            no_redirect(self.path)
            self.path.unlink(missing_ok=True)
        except (HostError, OSError):
            raise GoogleError("google_storage_unavailable") from None


def require_read_only(scopes):
    """The grant must be exactly the read-only set: nothing missing, nothing extra."""
    granted = set(scopes)
    if granted - set(SCOPES):
        raise GoogleError("google_unexpected_permission")
    if set(SCOPES) - granted:
        raise GoogleError("google_permission_missing")


def _post(transport, url, data):
    try:
        with httpx.Client(
            timeout=15, transport=transport, trust_env=False, follow_redirects=False
        ) as client:
            response = client.post(url, data=data)
        body = response.json() if response.content else {}
        if not isinstance(body, dict):
            raise ValueError
        return response.status_code, body
    except (httpx.HTTPError, ValueError):
        raise GoogleError("google_unavailable") from None


def revoke(token, transport=None):
    status, _ = _post(transport, REVOKE_URL, {"token": token})
    return status == 200


class _Callback(HTTPServer):
    allow_reuse_address = False

    def __init__(self, state):
        super().__init__(("127.0.0.1", 0), _CallbackHandler)
        self.state, self.code, self.error = state, None, None


class _CallbackHandler(BaseHTTPRequestHandler):
    timeout = 2  # Browsers can open spare connections that never send a request.

    def log_message(self, *_):
        """The request line contains the one-time code."""

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        state = query.get("state", [""])[0]
        if url.path != "/" or not hmac.compare_digest(
            state.encode("utf-8"), self.server.state.encode("ascii")
        ):
            self.send_error(404)
            return
        if "code" in query:
            self.server.code = query["code"][0]
            text = "ADA received the sign-in. Return to the terminal to see the result."
        else:
            self.server.error = "google_sign_in_declined"
            text = "The sign-in was not completed. You can close this page."
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def connect(client, store, open_url, transport=None, wait_seconds=SIGN_IN_SECONDS):
    """Run one browser sign-in and save it only when the grant is read-only."""
    store.ready()
    status, body = authorize(client, open_url, SCOPES, transport, wait_seconds)
    refresh, scope = body.get("refresh_token"), body.get("scope")
    if status != 200 or not isinstance(refresh, str) or not refresh or not isinstance(scope, str):
        raise GoogleError("google_sign_in_failed")
    try:
        require_read_only(scope.split())
        store.save({**client, "refresh_token": refresh, "scopes": sorted(scope.split())})
    except GoogleError:
        try:
            revoke(refresh, transport)
        except GoogleError:
            pass
        raise


def authorize(client, open_url, scopes, transport=None, wait_seconds=SIGN_IN_SECONDS):
    """Exchange an isolated desktop PKCE callback. Each caller checks its exact scope set."""
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
    with _Callback(state) as server:
        redirect = f"http://127.0.0.1:{server.server_port}"
        open_url(
            AUTHORIZE_URL
            + "?"
            + urlencode(
                {
                    "client_id": client["client_id"],
                    "redirect_uri": redirect,
                    "response_type": "code",
                    "scope": " ".join(scopes),
                    "code_challenge": challenge.rstrip(b"=").decode("ascii"),
                    "code_challenge_method": "S256",
                    "state": state,
                    "prompt": "consent",
                    "access_type": "offline",
                }
            )
        )
        deadline = time.monotonic() + wait_seconds
        while server.code is None and server.error is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise GoogleError("google_sign_in_timeout")
            server.timeout = min(remaining, 1)
            server.handle_request()
        if server.error:
            raise GoogleError(server.error)
        code = server.code
    return _post(
        transport,
        TOKEN_URL,
        {
            **client,
            "code": code,
            "code_verifier": verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect,
        },
    )


def disconnect(store, transport=None):
    """Always remove the local credential. Return whether Google confirmed the revocation."""
    try:
        account = store.load()
    except GoogleError as error:
        if error.code == "google_not_connected":
            raise
        store.delete()
        return False
    try:
        return revoke(account["refresh_token"], transport)
    except GoogleError:
        return False
    finally:
        store.delete()


class GoogleAccount:
    """Short-lived access held only in memory and renewed from the encrypted credential."""

    def __init__(self, store, transport=None, clock=time.monotonic):
        self.store, self.transport, self.clock = store, transport, clock
        self._lock, self._token, self._expires = threading.Lock(), None, 0

    def access_token(self, rejected=None):
        with self._lock:
            if self._token and self._token != rejected and self.clock() < self._expires:
                return self._token
            self._token = None
            account = self.store.load()
            status, body = _post(
                self.transport,
                TOKEN_URL,
                {
                    "client_id": account["client_id"],
                    "client_secret": account["client_secret"],
                    "refresh_token": account["refresh_token"],
                    "grant_type": "refresh_token",
                },
            )
            if status in (400, 401):
                raise GoogleError("google_sign_in_expired")
            token, seconds = body.get("access_token"), body.get("expires_in")
            if status != 200 or not isinstance(token, str) or not token:
                raise GoogleError("google_unavailable")
            if isinstance(body.get("scope"), str):
                require_read_only(body["scope"].split())
            if not isinstance(seconds, int) or isinstance(seconds, bool):
                seconds = 0
            self._token, self._expires = token, self.clock() + max(0, seconds - 60)
            return token
