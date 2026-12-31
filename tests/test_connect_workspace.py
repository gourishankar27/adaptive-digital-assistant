"""The operator sign-in helper: friendly prompts, no secrets printed, always signed out."""

import importlib.util
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from ada.google_account import GoogleError

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "connect_workspace.py"
OWNER = str(uuid4())


@pytest.fixture
def script(monkeypatch):
    spec = importlib.util.spec_from_file_location("connect_workspace", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "interactive", lambda: True)
    monkeypatch.setattr(module, "getpass", lambda _: "synthetic password")
    monkeypatch.setattr(module, "load_client", lambda path: {"client_id": path})
    return module


class Ada:
    def __init__(self, login=200):
        self.login, self.epoch, self.paths = login, 3, []

    def __call__(self, request):
        path = request.url.path
        self.paths.append(path)
        if path == "/v1/auth/login":
            assert json.loads(request.content)["password"] == "synthetic password"
            return httpx.Response(self.login, json={"access_token": "synthetic-token"})
        assert request.headers["authorization"] == "Bearer synthetic-token"
        if path == "/v1/me":
            return httpx.Response(200, json={"id": OWNER, "data_epoch": self.epoch})
        return httpx.Response(200, json={"status": "signed_out"})


class Store:
    def __init__(self, error=None, confirmed=True):
        self.error, self.confirmed, self.calls = error, confirmed, []

    def enroll(self, owner, purpose, client, open_url, label, current, *, expected_email):
        if self.error:
            raise GoogleError(self.error)
        self.calls.append((owner, purpose, client["client_id"], label, current(), expected_email))

    def disconnect(self, owner, purpose):
        self.calls.append((owner, purpose))
        return self.confirmed


def run(script, monkeypatch, answers, *args, ada=None, store=None):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    ada, store = ada or Ada(), store or Store()
    code = script.main(list(args), store=store, transport=httpx.MockTransport(ada))
    return code, ada, store


CONNECT = ["owner", '"C:/invented/client.json"', "fixture@example.invalid", "Personal"]


def test_connects_with_an_ordinary_sign_in_and_signs_out(script, monkeypatch, capsys):
    code, ada, store = run(script, monkeypatch, CONNECT, "connect", "calendar")
    assert code == 0
    assert store.calls == [
        (OWNER, "calendar", "C:/invented/client.json", "Personal", True, "fixture@example.invalid")
    ]
    assert ada.paths[0] == "/v1/auth/login" and ada.paths[-1] == "/v1/auth/logout"
    shown = capsys.readouterr().out
    assert "Connected." in shown
    assert not any(secret in shown for secret in ("synthetic", "fixture@", OWNER))


def test_explains_failures_and_still_signs_out(script, monkeypatch, capsys):
    store = Store(error="google_identity_unverified")
    code, ada, _ = run(script, monkeypatch, CONNECT, "connect", "calendar", store=store)
    assert code == 1 and ada.paths[-1] == "/v1/auth/logout"
    assert "different Google account" in capsys.readouterr().out
    code, ada, store = run(script, monkeypatch, CONNECT, "connect", "calendar", ada=Ada(login=401))
    assert code == 1 and not store.calls and ada.paths == ["/v1/auth/login"]
    assert "did not accept" in capsys.readouterr().out


def test_disconnect_needs_the_word_and_reports_an_unconfirmed_revocation(
    script, monkeypatch, capsys
):
    code, _, store = run(script, monkeypatch, ["owner", "no"], "disconnect", "calendar")
    assert code == 1 and not store.calls and "Nothing changed" in capsys.readouterr().out
    store = Store(confirmed=False)
    code, _, _ = run(
        script, monkeypatch, ["owner", "REMOVE"], "disconnect", "calendar", store=store
    )
    assert code == 1 and store.calls == [(OWNER, "calendar")]
    assert "myaccount.google.com" in capsys.readouterr().out


def test_names_the_missing_private_folder(script, monkeypatch, capsys):
    monkeypatch.delenv("ADA_WORKSPACE_ROOT", raising=False)
    assert script.main(["connect", "calendar"]) == 1
    assert "ADA_WORKSPACE_ROOT" in capsys.readouterr().out
