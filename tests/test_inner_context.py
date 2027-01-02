import json
from uuid import uuid4

from conftest import make_conversation, send
from test_features import change, put, setup, space
from test_retrieval import conversation_scope

from ada.feature_generation import ContextLine, compose
from ada.models import Request, now_ms
from ada.personality import IDENTITY_PROMPT_VERSION
from ada.records import CreativePiece, Records, ShelfItem
from ada.retrieval import message_cost


def test_context_is_a_small_leftover_and_never_drops_evidence():
    messages = [
        {"role": "system", "content": "pinned"},
        {"role": "user", "content": "D1 " + "α" * 700},
        {"role": "assistant", "content": "recent"},
        {"role": "user", "content": "windmills"},
    ]
    extra = [ContextLine("opinion", "windmill " * 40, str(i)) for i in range(15)]
    expanded = compose(messages, extra, 6000)
    assert expanded[:-2] == messages[:-1] and expanded[-1] == messages[-1]
    assert 1500 < message_cost(expanded[-2]) <= 3000
    assert compose(messages, extra, sum(map(message_cost, messages)) + 100) == messages


def test_new_desktop_chat_can_start_with_identity_without_an_upgrade(harness):
    h = harness
    client = h["client"]
    setup(h, "shelf,trace,status")
    existing, personality = make_conversation(h)
    before = send(h, existing, "An older exchange.").json()
    sid = space(h)
    caps = client.get("/v1/capabilities", headers=h["a"]).json()
    assert caps.get("new_chat_prompt_version") == IDENTITY_PROMPT_VERSION
    body = dict(
        personality_id=personality,
        title="Paper",
        scope_id=sid,
        prompt_version=IDENTITY_PROMPT_VERSION,
    )

    def create(who, **fields):
        return client.post("/v1/conversations", headers=h[who], json=body | fields)

    assert create("b").status_code == 404
    for other in ("ada-optional-v1", "arbitrary"):
        assert create("a", prompt_version=other).status_code == 422
    row = create("a").json()
    assert row["scope_id"] == sid and row["prompt_version"] == IDENTITY_PROMPT_VERSION
    assert row["revision"] == 0
    assert send(h, row["id"], "Opening exchange").status_code == 200
    assert "she/her" in h["provider"].calls[-1][0]["content"]
    prior = client.get(f"/v1/conversations/{existing}", headers=h["a"]).json()
    assert prior["prompt_version"] == "ada-baseline-v4"
    assert send(h, existing, "An older exchange.", before["request_id"]).json() == before


def test_ordinary_advice_and_why_lose_revoked_creations(harness):
    h = harness
    setup(h, "shelf,trace,status")
    cid, sid = conversation_scope(h)
    f = h["app"].state.features
    f.chat.upgrade_prompt(h["a_id"], cid, target=IDENTITY_PROMPT_VERSION)

    def seed(scope, title):
        with f.locked(None, scope, owner=h["a_id"]) as (db, user):
            s = Records(f.history, db, user, scope)
            return s.save(
                "shelf_item",
                ShelfItem(
                    event_at=now_ms(),
                    edition=1,
                    audience="general",
                    piece=CreativePiece(
                        medium="story",
                        title=title,
                        purpose="An imagined journey",
                        body="A small vessel searched the ocean for a place to rest.",
                        invented=["vessel"],
                    ),
                ),
            ).id

    seed(space(h), "Windmills aboard an airship")
    seed(sid, "Spinning wool")
    local = seed(sid, "Windmills at dawn")
    rid = str(uuid4())

    def why():
        return (
            h["client"]
            .get(f"/v1/requests/{rid}/why", headers=h["a"], params={"scope_id": sid})
            .json()["notes"]
        )

    def ask(r):
        assert send(h, cid, "Explain windmills", r).status_code == 200
        with h["sessions"]() as db:
            messages = db.get(Request, (h["a_id"], r)).messages
        return (
            json.loads(messages[-2]["content"])["items"]
            if "ada-option-v1" in messages[-2]["content"]
            else []
        )

    items = ask(rid)
    assert len(items) == 1 and "Windmills at dawn" in items[0]["value"]
    assert items[0]["value"] in why()
    put(h, change(h, sid, "shelf", False))
    assert not ask(str(uuid4())) and not why()
    put(h, change(h, sid, "shelf"))
    assert why()
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        s = Records(f.history, db, user, sid)
        f.history.erase(db, user, [s.by_id(local)])
    assert not ask(str(uuid4())) and not why()


def test_background_memory_capability_is_scoped_and_never_a_save_receipt(harness):
    from test_night_memory import enroll
    from test_shared_reading import post, session

    h = harness
    cid, sid, f, _ = session(h)
    f.chat.upgrade_prompt(h["a_id"], cid, target=IDENTITY_PROMPT_VERSION)
    rid = post(h, cid, sid, "Good morning.")
    assert f.readings.wait(h["a_id"], rid, 15)

    def capability():
        assert send(h, cid, "Which details can you remember?").status_code == 200
        messages = h["provider"].calls[-1]
        if "ada-option-v1" not in messages[-2]["content"]:
            return []
        rows = json.loads(messages[-2]["content"])["items"]
        return [item for item in rows if item.get("source") == "inner/auto_memory/server"]

    [status] = capability()
    assert "after a reply" in status["value"]
    assert "Good morning" not in status["value"]
    enroll(h, cid, sid, False)
    assert not capability()
    enroll(h, cid, sid)
    assert capability()
    put(h, change(h, sid, "auto_memory", False))
    assert not capability()
