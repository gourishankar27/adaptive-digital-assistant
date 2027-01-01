from uuid import uuid4

from test_companion import turn
from test_features import change, put, read, setup, space
from test_forget import act
from test_memory import add, note
from test_retrieval import conversation_scope
from test_windows_coaching import annotate

from ada.providers import Completion
from ada.recall import exploratory, reference


def start(h):
    setup(h, "forget,memory_changes,said_by,sureness,recall,recall_sleep,recall_link")
    cid, sid = conversation_scope(h)
    h["settings"].conversation_deletion_enabled = True
    for key in (
        "mind",
        "said_by",
        "forget",
        "memory_changes",
        "sureness",
        "recall",
        "recall_sleep",
        "recall_link",
    ):
        put(h, change(h, sid, key))
    return cid, sid


def key(h, sid, i=0, value="Python"):
    return add(
        h,
        sid,
        note(h, sid, f"I prefer {value}."),
        predicate="preferred_language" if not i else f"code_{i}",
        value=value,
    ).json()["id"]


def endpoint(sid, k):
    return f"/v1/scopes/{sid}/memory/{k}/recall"


def detail(h, sid, k, who="a", status=200):
    r = h["client"].get(endpoint(sid, k), headers=h.get(who, {}))
    assert r.status_code == status, r.text
    return r.json()


def command(h, sid, **items):
    st = read(h, sid)
    return dict(
        operation_id=str(uuid4()), expected_revision=st["revision"], epoch=st["epoch"], **items
    )


def do(h, sid, k, what, *, status=200, b=None):
    body = b or command(h, sid, action=what, stamp=detail(h, sid, k)["stamp"])
    r = h["client"].post(endpoint(sid, k), json=body, headers=h["a"])
    assert r.status_code == status, r.text
    return r.json(), body


def test_overflow_is_visible_and_prior_pin_expires(harness):
    h = harness
    cid, sid = start(h)
    k = key(h, sid)
    detail(h, sid, k, None, 401)
    detail(h, sid, k, "b", 404)
    detail(h, space(h), k, status=404)
    state, submitted = do(h, sid, k, "pin")
    assert state["pinned"] and do(h, sid, k, "pin", b=submitted)[0] == state
    do(h, sid, k, "pin", b=submitted | dict(operation_id=str(uuid4())), status=409)
    large = key(h, sid, 1, "界" * 140)
    do(h, sid, large, "pin", status=409)
    for i in range(2, 13):
        latest = do(h, sid, key(h, sid, i, "v" + str(i)), "pin")[0]
    assert latest["count"] == 12 and latest["size"] <= 400
    do(h, sid, key(h, sid, 13), "pin", status=409)
    act(h, sid, k)
    detail(h, sid, k, status=404)
    assert detail(h, sid, large)["count"] == 11


def test_no_positive_feedback_and_dormant_reference(harness):
    h = harness
    cid, sid = start(h)
    k = key(h, sid)
    do(h, sid, k, "sleep")
    h["provider"].complete = lambda _: Completion("I prefer Python [M1].", "fixture")
    q = "What programming language do I prefer?"
    rid, result = turn(h, cid, q)
    annotate(h, cid, sid, rid, q, revision=read(h, sid)["revision"])
    assert result["citations"][0]["claim_id"] == k
    assert detail(h, sid, k)["sleeping"]
    q = "I prefer Python."
    rid, _ = turn(h, cid, q)
    annotate(h, cid, sid, rid, q, revision=read(h, sid)["revision"])
    assert detail(h, sid, k)["uses"] == 1 and not detail(h, sid, k)["sleeping"]
    put(h, change(h, sid, "recall", False))
    detail(h, sid, k, status=404)


def test_connection_is_optional_exploratory_only(harness):
    h = harness
    cid, sid = start(h)
    k = key(h, sid, 2, "robot motion")
    h["provider"].complete = lambda _: Completion("An open ended idea.", "fixture")

    def request(text):
        rid, _ = turn(h, cid, text)
        annotate(h, cid, sid, rid, text, revision=read(h, sid)["revision"])

        def post():
            return (
                h["client"]
                .post(
                    f"/v1/scopes/{sid}/recall/{rid}/connection",
                    headers=h["a"],
                    json=command(h, sid),
                )
                .json()
            )

        return post

    assert not request("What do I know about robot motion?")()["fact"]
    connect = request("Let's brainstorm possible robot experiments for fun.")
    assert connect()["fact"]["id"] == k
    assert connect()["fact"] is None
    assert h["client"].get("/v1/claims/" + k, headers=h["a"]).status_code == 200


def test_reference_gate():
    assert exploratory("Let's brainstorm ways to study robots")
    for i in range(100):
        assert not reference(f"ADA said I prefer violet #{i}.", "violet")
    for q in (
        "When was that?",
        "What do I prefer?",
        "Quote that",
        "My plan as of 2025-10-18",
        "I'm stuck with a deadline",
    ):
        assert not exploratory(q)
    for q in (
        "I do not prefer violet.",
        "What if I liked violet?",
        "Test my violet memory",
        "I want to try violet.",
        "I used to prefer violet.",
        "I prefer ultraviolet.",
    ):
        assert not reference(q, "violet")
    assert reference("I prefer violet.", "violet")


def test_semantic_exploration_exact_parity_and_fallback(harness):
    from test_semantic_retrieval import SyntheticEmbeddingProvider, rebuild

    from ada.models import Conversation
    from ada.recall import ordering
    from ada.retrieval import plan_query, retrieve

    h = harness
    cid, sid = start(h)
    a = key(h, sid, 1, "train")
    b = key(h, sid, 2, "train simulation")
    svc = h["app"].state.chat.semantic
    svc.settings.embedding_enabled = True
    svc.settings.embedding_digest = "a" * 64
    svc.settings.embedding_dimensions = 3
    svc.namespace = "b" * 64
    svc.settings.embedding_min_similarity = 0.9
    svc.provider = SyntheticEmbeddingProvider(h)
    assert rebuild(h, sid).status_code == 200
    do(h, sid, a, "sleep")
    do(h, sid, b, "pin")
    for text, explore, semantic in [
        ("Let's brainstorm train ideas.", True, True),
        ("What train do I prefer?", False, True),
        ("Let's brainstorm as of 2024-03-01", False, True),
        ("Let's brainstorm train ideas.", True, False),
    ]:
        prep = svc.prepare(text) if semantic else None
        with h["sessions"]() as db:
            conv = db.get(Conversation, cid)
            order = ordering(h["app"].state.features, db, conv, text)
            assert bool(order) == explore
            plan = plan_query(text)

            def ids(fn):
                return [
                    x["claim_id"]
                    for x in retrieve(
                        db, h["a_id"], sid, plan, semantic=svc, prepared=prep, recall_order=fn
                    )["selected"]
                ]

            old = ids(None)
            new = ids(order)
            assert set(old) == set(new)
            if explore and semantic:
                assert new == [b, a]
            else:
                assert new == old


def test_pin_note_only_after_upgrade_then_unpin(harness):
    h = harness
    cid, sid = start(h)
    k = key(h, sid)
    do(h, sid, k, "pin")
    path = f"/v1/conversations/{cid}/feature-prompt"
    state = h["client"].get(path, headers=h["a"]).json()
    packet = dict(
        operation_id=str(uuid4()), epoch=state["epoch"], expected_revision=state["revision"]
    )
    assert h["client"].put(path, json=packet, headers=h["a"]).status_code == 200
    q = "What programming language do I prefer?"
    turn(h, cid, q)
    assert "Owner pins" in str(h["provider"].calls[-1])
    do(h, sid, k, "unpin")
    turn(h, cid, q)
    assert "Owner pins" not in str(h["provider"].calls[-1])
