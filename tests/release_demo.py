"""An invented owner's acceptance tour. Only callable from the validation tests."""

import os
import socket
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
import test_coaching
import test_connected
import test_temporary
from alembic import command as migrations
from alembic.config import Config
from conftest import ROOT, RecordingProvider, send
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_coach_feedback import offer, send_feedback
from test_coach_purge import bound, confirm, review
from test_coaching import command
from test_companion import setup_coach
from test_history import TestVault
from test_journal import grant
from test_modes import choose
from test_study import act, create
from test_temporary import CANARY, check_dump
from test_temporary import connect as calendar
from test_workspace import CLIENT

from ada import workspace
from ada.api import create_app
from ada.auth import create_user
from ada.config import Settings
from ada.db import connect
from ada.providers import ProviderError
from ada.work_models import WorkItem


def guard(*_):
    raise PermissionError("No external connection in the synthetic demo")


@contextmanager
def owner(folder, mp):
    url = "sqlite:///" + (folder / ("sample-" + uuid4().hex + ".db")).as_posix()
    mp.setenv("ADA_DATABASE_URL", url)
    migrations.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    engine, sessions = connect(url)
    try:
        settings = Settings(
            _env_file=None, database_url=url, provider="fake", consolidation_worker_enabled=False
        )
        provider = RecordingProvider()
        app = create_app(settings, provider, sessions)
        fixture = dict(
            app=app, sessions=sessions, provider=provider, settings=settings, backend="sqlite"
        )
        for key, name in [("a", "Fictional learner"), ("b", "Separate example")]:
            uid, credential = create_user(sessions, name)
            fixture[key + "_id"] = uid
            fixture[key] = {"Authorization": "Bearer " + credential}
        with TestClient(app) as client:
            yield fixture | dict(client=client)
    finally:
        engine.dispose()


def scenes(h, folder, mp, result):
    shared = TestVault()
    mp.setattr(test_coaching, "TestVault", lambda: shared)
    mp.setattr(test_connected, "TestVault", lambda: shared)
    a = h["a"]
    c = h["client"]
    cid, scope, item, path = setup_coach(h)
    assert c.get(path, headers=h["b"]).status_code == 404
    first = offer(h, cid)
    assert first["tactic"] == "step"
    assert send_feedback(h, path, first, "unhelpful").status_code == 200
    other = offer(h, cid, "I am stuck on geometry.")
    assert other["tactic"] == "question"
    result["coaching"] = "A small step did not help. ADA tried a question and kept the goal."
    hold = command(scope, action="not_today", expected_revision=1, settings=None)
    assert c.put(path, headers=a, json=hold).status_code == 200
    assert not offer(h, cid, "Help me with my goal.")
    result["refusal"] = "Not today suppressed another offer."
    prefix = f"/v1/scopes/{scope}"
    service = h["app"].state
    h["settings"].study_enabled = True
    service.study.history = service.coaching.history
    lesson = prefix + "/study"
    c.put(lesson + "/access", headers=a, json=grant()).raise_for_status()
    b, _ = create(h, scope, "A square has 4 sides.", "4")
    card = c.post(lesson + "/cards", headers=a, json=b).json()
    source = c.post(lesson + "/practice", headers=a, json=act(card, "source")).json()["citation"]
    assert source["quote_hash"] == b["quote_hash"] and source["quote"] == "A square has 4 sides."
    result["evidence"] = "The square lesson matched the uploaded text and exact chunk hash."

    # Skip browser launch and callback sockets. Keep the real owner-bound
    # store, identity, scope checks and fake HTTP token and tool exchanges.
    def enrollment(store, owner_id):
        return store.enroll(owner_id, "calendar", CLIENT, guard, "Fixture", lambda: True)

    def authorize(client, opener, scopes, transport):
        assert client == CLIENT and opener is guard and scopes == workspace.grant_scopes("calendar")
        return workspace._post(transport, workspace.TOKEN_URL, {})

    with mp.context() as oauth:
        oauth.setattr(test_temporary, "enroll", enrollment)
        oauth.setattr(workspace, "authorize", authorize)
        p, _, mock, _, query = calendar(h, folder)
    response = c.post(p + "/calendar/read", headers=a, json=query)
    assert response.status_code == 200 and CANARY in response.text
    assert response.headers["cache-control"] == "no-store"
    assert c.post(p + "/calendar/read", headers=a, json=query).status_code in (409, 410)
    assert len(mock.calls) == 1 and mock.calls[0]["name"] == "list_events"
    check_dump(h)
    result["calendar"] = (
        "One fake list request. Temporary result consumed, marker absent from SQLite."
    )
    key = str(uuid4())
    h["provider"].error = ProviderError("provider_timeout")
    assert send(h, cid, "Another example", key).status_code == 502
    h["provider"].error = None
    recovered = send(h, cid, "Another example", key)
    assert recovered.status_code == 200 and recovered.json()["attempt"] == 2
    assert send(h, cid, "Another example", key).json() == recovered.json()
    result["recovery"] = (
        "A simulated provider timeout recovered on the same request. Completed replay matched."
    )
    h["settings"].outreach_enabled = True
    service.outreach.history = service.coaching.history
    mode = prefix + "/outreach/mode"
    quiet = c.put(mode, headers=a, json=choose(selected="public")).json()
    assert quiet["effective"] == "public" and not quiet["speech_allowed"]
    stopped = c.put(
        mode, headers=a, json=choose(enabled=False, selected="public", expected_revision=1)
    ).json()
    assert not stopped["enabled"] and not stopped["speech_allowed"]
    result["privacy"] = "Public mode prevented an opener. The outreach switch turned off."
    stop = command(scope, action="stop", expected_revision=2, settings=None)
    c.put(path, headers=a, json=stop).raise_for_status()
    preview = review(h, path, bound(scope, expected_revision=3)).json()
    assert confirm(h, path, preview).json()["revision"] == 0
    with h["sessions"]() as db:
        goal = db.get(WorkItem, (h["a_id"], item))
        assert goal.revision == 1 and goal.status == "planned"
    result["deletion"] = "Reviewed removal erased coaching history and preserved the original goal."


def run():
    from test_managed_backup import (
        test_delete_restore_preserves_unrelated_goal_and_journal as restore,
    )

    if not __debug__:
        raise RuntimeError("Validation assertions required")
    result = {}
    with TemporaryDirectory(prefix="ada-demo-") as temp, pytest.MonkeyPatch.context() as mp:
        root = Path(temp)
        mp.chdir(root)
        for name in list(os.environ):
            if name.startswith("ADA_"):
                mp.delenv(name)
        attempts = []

        def blocked(*args, **kwargs):
            attempts.append(True)
            guard()

        for name in (
            "create_connection",
            "getaddrinfo",
            "gethostbyname",
            "gethostbyname_ex",
            "gethostbyaddr",
            "getnameinfo",
        ):
            mp.setattr(socket, name, blocked)
        # CPython on Windows connects an internal loopback pair to wake asyncio.
        # Limit this exception to the standard library's own socketpair frame.
        original = socket.socket.connect

        def connect_local(sock, address):
            if (
                os.name == "nt"
                and sys._getframe(1).f_code is getattr(socket.socketpair, "__code__", None)
                and address[0] in ("127.0.0.1", "::1")
            ):
                return original(sock, address)
            blocked()

        mp.setattr(socket.socket, "connect", connect_local)
        for name in ("connect_ex", "sendto"):
            mp.setattr(socket.socket, name, blocked)
        with pytest.raises(ValidationError):
            Settings(_env_file=None, provider="cloud")
        result["isolation"] = "Remote provider refused. Python network and DNS calls denied."
        with owner(root, mp) as h:
            scenes(h, root, mp, result)
        with owner(root, mp) as clean:
            restore(clean, root, mp)
        result["restore"] = (
            "Encrypted fixture recovered against a current ledger. Erased person absent."
        )
        assert not attempts
    assert not root.exists()
    result["cleanup"] = "Temporary databases, fake credentials, files and archive removed."
    return result
