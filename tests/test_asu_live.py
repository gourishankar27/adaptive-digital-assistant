"""Opt in explicitly to run through real ASU models with invented data only."""

import base64
import hashlib
import os
import time
from uuid import uuid4

import pytest
from conftest import make_conversation
from fastapi.testclient import TestClient
from test_consolidation import enqueue, job
from test_frame import data, prepare
from test_long_voice import body as long_body
from test_long_voice import post as long_post
from test_memory import note, scope
from test_proposals import detail, extract, pin
from test_streaming import status, submit
from test_voice import post as voice_post
from test_voice import voice_body

from ada.api import create_app
from ada.config import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("ADA_ASU_PROBE") != "1", reason="Opt-in synthetic ASU integration"
)


@pytest.fixture
def remote(harness):
    if harness["backend"] != "sqlite":
        pytest.skip("Run the synthetic HTTP examples once on disposable SQLite")
    cfg = Settings(
        provider="asu",
        database_url=harness["settings"].database_url,
        consolidation_worker_enabled=False,
        deletion_worker_enabled=False,
        scheduler_enabled=False,
        reflection_enabled=False,
        embedding_enabled=False,
        one_shot=True,
    )
    app = create_app(cfg, sessions=harness["sessions"])
    with TestClient(app) as client:
        yield harness | {"app": app, "settings": cfg, "client": client}


@pytest.mark.parametrize("path", ["typed", "reviewed", "long"])
def test_live_ordinary_turns_and_replay(remote, path):
    cid, _ = make_conversation(remote)
    words = "What is 4 times 8? Answer with just the number."

    def start():
        if path == "typed":
            return submit(remote, cid, rid=rid, content=words)[1]
        if path == "reviewed":
            return voice_post(remote, cid, body)
        return long_post(remote, cid, body)

    if path == "long":
        body = long_body()
        body.update(
            content=words, reviewed_text=words + " " + body["reviewed_text"], context_end=len(words)
        )
    else:
        body = voice_body(content=words)
    rid = body["request_id"]
    assert start().status_code == 202
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        row = status(remote, rid).json()
        if row["stream_state"] != "running":
            break
        time.sleep(0.25)
    assert row["stream_state"] == "completed"
    result = row["result"]
    assert result["provider"] == "asu" and result["model"] == remote["settings"].asu_model
    assert "32" in result["response"]
    assert status(remote, rid, "b").status_code == 404
    assert start().status_code in (200, 202)
    assert status(remote, rid).json()["attempt"] == 1


def test_live_extraction_remains_a_proposal(remote):
    area = scope(remote)
    item = note(remote, area, "Synthetic Mira prefers tea.")
    request = {"extraction_id": str(uuid4()), "sources": [pin(item)]}
    r = extract(remote, area, request)
    assert r.status_code == 201
    assert r.json()["extractor_version"] == "selected-sources-v2"
    ids = r.json()["proposal_ids"]
    assert ids and all(detail(remote, p).json()["status"] == "pending" for p in ids)


def test_live_summary_uses_owned_source(remote):
    area = scope(remote)
    item = note(remote, area, "Synthetic Mira discussed tea.")
    request = {"job_id": str(uuid4()), "kind": "episode", "sources": [pin(item)]}
    assert enqueue(remote, area, request).status_code == 201
    assert remote["app"].state.consolidation.run_once()
    assert job(remote, request["job_id"]).json()["status"] == "completed"
    assert job(remote, request["job_id"], "b").status_code == 404


def test_live_native_vision_in_authenticated_flow(remote):
    send, opening, frames = prepare(remote)
    opening["processor"] = "asu"
    payload = data(opening, send("open", opening))
    payload["question"] = "Which color fills the picture? One word only."
    r = send("frame", payload)
    assert r.status_code == 200 and frames.current is None
    assert r.json()["basis"] == "asu" and r.json()["uncertain"]
    assert "blue" in r.json()["answer"].lower()
    assert send("frame", payload).status_code in (404, 410)


@pytest.mark.parametrize(
    "tiles, question, expected",
    [
        ("R...B.", "Which color is in the top left? One color word.", "red"),
        (".Y.B..", "Which color square is lower down? One color word.", "blue"),
        ("B.R.RB", "How many red squares? One digit only.", "2"),
        (".Y..B.", "Is the blue square above or below the yellow square? One word.", "below"),
        (
            "Y....Y",
            "Where is the yellow square? Say left, right or ambiguous if multiple.",
            "ambiguous",
        ),
        ("......", "Read the number. Say absent if there is no number.", "absent"),
    ],
)
def test_live_reviewed_frame_transfer(remote, tiles, question, expected):
    """Additional layouts through the authenticated frame size and question bounds."""
    colors = {"R": (220, 16, 16), "B": (20, 50, 240), "Y": (255, 220, 0)}
    pixels = bytearray([255]) * (216 * 144 * 3)
    for i, mark in enumerate(tiles):
        if mark in colors:
            x, y = 12 + i % 3 * 72, 12 + i // 3 * 72
            for row in range(y, y + 48):
                start = (row * 216 + x) * 3
                pixels[start : start + 144] = bytes(colors[mark]) * 48
    send, opening, frames = prepare(remote)
    opening.update(
        processor="asu", width=216, height=144, sha256=hashlib.sha256(pixels).hexdigest()
    )
    payload = data(opening, send("open", opening))
    payload.update(question=question, rgb=base64.b64encode(pixels).decode())
    result = send("frame", payload)
    assert result.status_code == 200 and frames.current is None
    assert result.json()["basis"] == "asu" and result.json()["uncertain"]
    assert result.json()["answer"].strip().rstrip(".").lower() == expected
