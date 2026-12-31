"""Signed-in unreviewed commands are never upgraded by completion or replay."""

import hashlib
import io
import threading
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from test_memory import add, note, scope
from test_proposals import extract, pin
from test_speech_http import device
from test_streaming import submit, wait_state
from test_work import setup

from ada.models import Event, Request, SourceVersion
from ada.providers import Completion


class Echo:
    id, model = "fixture", "speech"

    def __init__(self):
        self.messages = []
        self.started = threading.Event()
        self.release = threading.Event()

    def stream(self, messages, cancel):
        self.messages.append(messages)
        yield "Hello."
        self.started.set()
        self.release.wait(5)
        yield Completion("Hello.", self.model, 5, 3)


def ready(h):
    cid, area = setup(h)
    app = h["app"].state
    app.chat.provider = Echo()
    h["settings"].hands_free_enabled = True
    h["a"] = device(h)
    return cid, area, app.chat.provider


def ask(h, cid, body, headers=None):
    return h["client"].post(
        f"/v1/conversations/{cid}/hands-free",
        headers=h["a"] if headers is None else headers,
        json=body,
    )


def reserve(h, area, lease=None, headers=None):
    return h["client"].post(
        f"/v1/scopes/{area}/wake-lease",
        headers=headers or h["a"],
        json=lease or dict(lease_id=str(uuid4()), device_id=str(uuid4()), data_epoch=0),
    )


def body(area):
    rid = str(uuid4())
    return dict(
        request_id=rid,
        transcript_id=rid,
        lease_id=str(uuid4()),
        device_id=str(uuid4()),
        scope_id=area,
        data_epoch=0,
        version="ada-hands-free-v1",
        engine_id="sherpa.zipformer.en.v1",
        engine_version="1.13.8",
        model_sha256="3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3",
        language="en-US",
        duration_ms=1250,
        origin="android_wake",
        transcript="I prefer Python.",
        content="I prefer Python.",
    )


PARAKEET = "b6678f0e972a038eb45f0f891c3a6be4a810131570e1d4b4702112a7b5aacfbb"


def lease(b):
    return {k: b[k] for k in ("lease_id", "device_id", "data_epoch")}


def test_invariants_and_lease_winner(harness):
    h = harness
    cid, area, p = ready(h)
    b = body(area)
    h["settings"].hands_free_enabled = False
    assert reserve(h, area).status_code == 409
    h["settings"].hands_free_enabled = True
    assert ask(h, cid, b, {}).status_code == 401
    assert reserve(h, area, headers=device(h, "b")).status_code == 404
    assert reserve(h, area, lease(b) | dict(data_epoch=1)).status_code == 410
    assert ask(h, cid, b).status_code == 409
    for _ in range(2):
        assert reserve(h, area, lease(b)).json()["lease_id"] == b["lease_id"]
    other = device(h)
    assert reserve(h, area, headers=other).status_code == 409
    assert ask(h, cid, b, other).status_code == 409
    assert ask(h, cid, b | dict(scope_id=scope(h))).status_code in (404, 409)
    for changes in [
        dict(review="approve"),
        dict(content="Something else"),
        dict(transcript_id=str(uuid4())),
        dict(data_epoch=True),
        dict(engine_version="none"),
        dict(duration_ms=0),
        dict(origin="tool"),
        dict(model_sha256="0" * 64),
        dict(model_sha256=PARAKEET),
        dict(engine_id="sherpa.parakeet.tdt.v2"),
        dict(content="x" * 4001, transcript="x" * 4001),
    ]:
        assert ask(h, cid, b | changes).status_code == 422
    service = h["app"].state.hands_free
    service.clock = lambda: 10**15
    assert ask(h, cid, b).status_code == 409
    assert not p.messages


@pytest.mark.parametrize(
    "engine", [{}, dict(engine_id="sherpa.parakeet.tdt.v2", model_sha256=PARAKEET)]
)
def test_unreviewed_from_first_write_recovery_and_later_exact_endorsement(harness, engine):
    h = harness
    cid, area, p = ready(h)
    b = body(area) | engine
    rid = b["request_id"]
    assert reserve(h, area, lease(b)).status_code == 200
    try:
        first = ask(h, cid, b)
        assert first.status_code == 202
        assert first.json()["result"]["input_trust"] == "spoken_unreviewed"
        assert p.started.wait(3)
        with h["sessions"]() as db:
            row = db.get(Request, (h["a_id"], rid))
            assert row.spoken_input["transcript_id"] == rid
            event = db.scalar(select(Event).where(Event.request_id == rid, Event.role == "user"))
            assert event.trust_class == "spoken_unreviewed"
            src = event.id
            v = db.get(SourceVersion, src)
            assert v.trust_class == event.trust_class
        assert ask(h, cid, b | dict(origin="windows_wake")).status_code == 409
        assert ask(h, cid, b | dict(duration_ms=888)).status_code == 409
        assert submit(h, cid, rid, content=b["content"])[1].status_code == 409
    finally:
        p.release.set()
    result = wait_state(h, rid, "completed")["result"]
    assert result["input_trust"] == "spoken_unreviewed"
    assert ask(h, cid, b).json()["result"] == result and len(p.messages) == 1
    assert (
        h["client"].get(f"/v1/requests/{rid}/retrieval", headers=h["a"]).json()["input_trust"]
        == "spoken_unreviewed"
    )
    assert h["client"].get(f"/v1/requests/{rid}", headers=h["a"]).json() == result

    def get():
        return h["client"].get(f"/v1/source-versions/{src}", headers=h["a"]).json()

    ss = get()
    assert ss["trust_class"] == "spoken_unreviewed" and add(h, area, ss).status_code == 422
    assert extract(h, area, dict(extraction_id=str(uuid4()), sources=[pin(ss)])).status_code == 422
    path = f"/v1/scopes/{area}/spoken-endorsements"

    def endorse(headers, **kw):
        return h["client"].post(path, headers=headers, json=e | kw)

    e = dict(
        operation_id=str(uuid4()),
        source_version_id=src,
        expected_hash=hashlib.sha256(b["content"].encode()).hexdigest(),
        data_epoch=0,
        review="confirm",
    )
    assert endorse(h["b"]).status_code in (403, 404)
    assert endorse(h["a"], expected_hash="a" * 64).status_code == 409
    assert endorse(h["a"], data_epoch=2).status_code == 410
    new = endorse(h["a"])
    assert new.status_code == 200 and new.json() == endorse(h["a"]).json()
    assert new.json()["trust_class"] == "user_explicit" and new.json()["id"] != src
    assert get() == ss
    with h["sessions"]() as db:
        assert db.get(SourceVersion, new.json()["id"]).endorses_id == src
    assert add(h, area, new.json()).status_code == 201
    with pytest.raises(RuntimeError, match="spoken"):
        command.downgrade(h["config"], "0023")


def test_does_not_seed_future_user_history_or_release_two_wakes(harness):
    h = harness
    cid, area, p = ready(h)
    b = body(area)
    p.release.set()
    assert reserve(h, area, lease(b)).status_code == 200
    assert ask(h, cid, b).status_code == 202
    wait_state(h, b["request_id"], "completed")
    dup = str(uuid4())
    assert ask(h, cid, b | dict(request_id=dup, transcript_id=dup)).status_code == 409
    rid, _ = submit(h, cid)
    wait_state(h, rid, "completed")
    assert len(p.messages) == 2 and all(
        b["content"] not in item["content"] for item in p.messages[1]
    )
    assert (
        h["client"]
        .get(f"/v1/requests/{b['request_id']}/long-voice-input", headers=h["a"])
        .status_code
        == 404
    )


def test_spoken_follow_up_hears_earlier_speech_but_a_typed_turn_never_does(harness):
    h = harness
    cid, area, p = ready(h)
    p.release.set()
    service = h["app"].state.hands_free

    def speak(words, conversation=cid):
        service.leases.clear()
        b = body(area) | dict(content=words, transcript=words)
        assert reserve(h, area, lease(b)).status_code == 200
        assert ask(h, conversation, b).status_code == 202
        assert wait_state(h, b["request_id"], "completed")["result"]["input_trust"] == (
            "spoken_unreviewed"
        )
        return b["request_id"]

    speak("Tell me about bees")
    follow = speak("How long do they live")
    turns = [(m["role"], m["content"]) for m in p.messages[-1] if m["role"] != "system"]
    assert turns == [
        ("user", "Tell me about bees"),
        ("assistant", "Hello."),
        ("user", "How long do they live"),
    ]
    rid, _ = submit(h, cid)
    wait_state(h, rid, "completed")
    assert not any("bees" in m["content"] or "live" in m["content"] for m in p.messages[-1])
    with h["sessions"]() as db:
        answer = db.scalar(
            select(Event.id).where(Event.request_id == follow, Event.role == "assistant")
        )
    source = h["client"].get(f"/v1/source-versions/{answer}", headers=h["a"]).json()
    refused = extract(h, area, dict(extraction_id=str(uuid4()), sources=[pin(source)]))
    assert refused.status_code == 422


def test_populated_upgrade_keeps_0023_evidence(harness):
    h = harness
    cid, area = setup(h)
    original = note(h, area)
    command.downgrade(h["config"], "0023")
    command.upgrade(h["config"], "head")
    command.check(h["config"])
    with h["sessions"]() as db:
        assert db.scalar(text("select version_num from alembic_version")) == "0025"
        assert "spoken_input" in {
            r["name"] for r in inspect(db.connection()).get_columns("requests")
        }
        assert db.get(SourceVersion, original["id"]).trust_class == "user_explicit"
    assert add(h, area, original).status_code == 201


def test_0024_offline_ddl(monkeypatch):
    monkeypatch.setenv("ADA_DATABASE_URL", "postgresql+psycopg://unused/unused")
    out = io.StringIO()
    config = Config(str(Path("alembic.ini").resolve()), output_buffer=out)
    command.upgrade(config, "0023:0024", sql=True)
    assert "spoken_unreviewed" in out.getvalue() and "DROP TABLE" not in out.getvalue()


def test_mail_calendar_actions_and_no_speech_never_reach_chat(harness):
    h = harness
    cid, area, p = ready(h)
    b = body(area)
    assert reserve(h, area, lease(b)).status_code == 200
    for content in (
        "Check Gmail",
        "read my email",
        "my calendar",
        "send a message",
        "delete that file",
        "yes",
        "go",
        "  ",
    ):
        assert ask(h, cid, b | dict(content=content, transcript=content)).status_code == 422
    assert not p.messages
    with h["sessions"]() as db:
        assert not db.scalar(select(Event.id))


def test_unreviewed_lease_race_and_revocation(harness):
    from concurrent.futures import ThreadPoolExecutor

    h = harness
    cid, area, p = ready(h)
    devices = [h["a"], device(h)]
    messages = [body(area), body(area)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(
            pool.map(lambda i: reserve(h, area, lease(messages[i]), devices[i]).status_code, [0, 1])
        )
    assert sorted(codes) == [200, 409]
    i = codes.index(200)
    auth = h["app"].state.security
    auth.revoke(h["a_id"], auth.authenticate(devices[i]["Authorization"].split()[1]).credential_id)
    assert ask(h, cid, messages[i], devices[i]).status_code == 401
    assert not p.messages


def test_pair_not_pinnable_and_restore(harness, tmp_path):
    import json
    import sqlite3
    import zipfile

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from test_work import body as work

    from ada.operations import unpack
    from ada.recovery_policy import SUPPORTED_TABLES
    from ada.service import public_request

    h = harness
    cid, area, p = ready(h)
    b = body(area)
    p.release.set()
    assert reserve(h, area, lease(b)).status_code == 200
    assert ask(h, cid, b).status_code == 202
    rid = b["request_id"]
    wait_state(h, rid, "completed")
    with h["sessions"]() as db:
        ids = db.scalars(select(Event.id).where(Event.request_id == rid)).all()
        assert len(ids) == 2
        for source in ids:
            row = h["client"].get(f"/v1/source-versions/{source}", headers=h["a"]).json()
            data = work()
            data["fields"].update(kind="goal", pins=[pin(row)])
            resp = h["client"].post(
                f"/v1/scopes/{area}/work/{uuid4()}/preview", headers=h["a"], json=data
            )
            assert resp.status_code == 422 and resp.json()["detail"] == "source_not_user_evidence"
        if h["backend"] != "sqlite":
            return
        path = tmp_path / "recovered.db"
        target = sqlite3.connect(path)
        try:
            db.connection().connection.driver_connection.backup(target)
        finally:
            target.close()
    restored = create_engine(f"sqlite:///{path}")
    try:
        with Session(restored) as db:
            item = db.get(Request, (h["a_id"], rid))
            assert public_request(item)["input_trust"] == "spoken_unreviewed"
            assert item.spoken_input["transcript_id"] == rid
            assert {db.get(SourceVersion, i).trust_class for i in ids} == {
                "spoken_unreviewed",
                "model_generated",
            }
    finally:
        restored.dispose()
    for head in ("0023", "0024"):
        dump = b"synthetic"
        info = {
            "head": head,
            "format": "ada-postgres-backup-v9",
            "tables": dict.fromkeys(SUPPORTED_TABLES[head], {}),
            "snapshot_at": 1,
            "dump_sha256": hashlib.sha256(dump).hexdigest(),
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("manifest.json", json.dumps(info))
            z.writestr("database.dump", dump)
        assert unpack(buf.getvalue()) == (info, dump)
