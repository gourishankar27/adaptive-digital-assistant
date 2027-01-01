"""The show must not discover even a synthetic control profile."""

import os
import secrets
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from scripts import rover_demo as rover


def test_demo_inputs_never_select_a_profile_or_call_out():
    for value in [
        "owner",
        "",
        "AdaTest41",
        "Demo.",
        "../Demo1",
        "Rover" + ("0" * 32),
        "Rover" + "F" * 32,
    ]:
        assert not rover.valid(value)
    assert rover.valid("Rover" + uuid4().hex)
    for event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system"):
        with pytest.raises(PermissionError):
            rover.offline(event, ())
    assert not rover.allowed("POST", "/v1/scopes/abc/recovery")
    assert not rover.allowed("GET", "/v1/me/features/more")
    assert not rover.allowed("PUT", "/v1/me/features")


def test_clean_seed_and_relaunch_have_independent_identities(tmp_path, monkeypatch):
    control = tmp_path / "sentinel"
    control.write_bytes(os.urandom(48))
    expected = control.read_bytes()
    monkeypatch.setenv("ADA_DATABASE_URL", "sqlite:///" + control.as_posix())
    monkeypatch.setenv("ADA_FEATURES", "backup_state")
    monkeypatch.chdir(tmp_path)
    result = set()
    for i in range(2):
        profile = "Rover" + uuid4().hex
        password = secrets.token_urlsafe(32)
        with rover.box(profile, password) as (app, sid, cid):
            assert sid not in result and cid not in result
            result.update({sid, cid})
            client = TestClient(app)
            assert client.get("/__demo__/identity").json() == dict(
                kind=rover.KIND, instance=profile
            )
            assert client.get("/v1/me/features").status_code == 401
            assert client.get("/v1/me").status_code == 401
            assert client.get("/v1/integrations").status_code == 404
            assert client.post("/v1/scopes/" + sid + "/recovery").status_code == 404
            assert (
                client.post(
                    "/v1/auth/login", json=dict(username="rover", password=password)
                ).status_code
                == 200
            )
        assert control.read_bytes() == expected and Path.cwd() == tmp_path
