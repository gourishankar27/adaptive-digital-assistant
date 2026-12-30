"""Review only synthetic conversations and imported files in the test owner's spaces."""

from conftest import send
from sqlalchemy import create_engine, func, select
from test_agents import CalculatorAgent, create
from test_chat_library import call, enable, uid
from test_document_api import upload

from ada.agent_models import AgentApproval, AgentReceipt, AgentRun, AgentStep
from ada.chat_models import ChatRemoval
from ada.chat_removal import recover_conversations
from ada.models import DocumentChunk, DocumentSearch, DocumentUpload, Scope, Source, SourceVersion
from ada.operations import deletion_ledger


def space(h):
    response = h["client"].post("/v1/scopes", headers=h["a"], json={"name": "Synthetic folder"})
    assert response.status_code == 201
    return response.json()["id"]


def review(h, **target):
    return call(h, "/preview", dict(operation_id=uid(), **target))


def confirm(h, plan, status=200):
    return call(h, "/confirm", {k: plan[k] for k in ("operation_id", "token")}, status=status)


def test_stale_and_foreign_space_reviews_are_fenced(harness):
    h = harness
    enable(h)
    sid = space(h)
    body = dict(operation_id=uid(), space_id=sid)
    call(h, "/preview", body, "b", 404)
    call(h, "/preview", dict(body, ids=[uid()]), status=422)
    old = review(h, space_id=sid)
    assert old["space"]["name"] == "Synthetic folder" and not old["ids"]
    confirm(h, old, 403)
    h["settings"].conversation_deletion_enabled = True
    normal = call(h, "/new", dict(operation_id=uid(), scope_id=sid, mode="normal"))
    confirm(h, old, 409)
    private = call(h, "/new", dict(operation_id=uid(), scope_id=sid, mode="private"))
    assert send(h, normal["id"], "synthetic question").status_code == 200
    call(h, "/private", dict(id=private["id"], request_id=uid(), content="sample", revision=0))
    assert upload(h, sid, b"test only").status_code == 201
    plan = review(h, space_id=sid)
    assert set(plan["ids"]) == {normal["id"], private["id"]}
    assert len(plan["document_versions"]) == 1
    assert not plan["blockers"]
    change = confirm(h, plan)
    assert change == confirm(h, plan)
    assert change["spaces"] == [sid]
    assert len(change["documents"]) == 1
    assert call(h, "/changes", who="b")["changes"] == []
    with h["sessions"]() as db:
        assert db.get(Scope, sid) is None
        assert db.scalar(select(func.count()).select_from(Scope)) == 1
    call(h, "/preview", dict(operation_id=uid(), space_id=sid), status=404)


def test_document_versions_are_reviewed_and_old_import_cannot_reappear(harness):
    h = harness
    enable(h)
    h["settings"].conversation_deletion_enabled = True
    sid, source, first = space(h), uid(), uid()
    assert upload(h, sid, b"one", source_id=source, upload_id=first).status_code == 201
    call(h, "/preview", dict(operation_id=uid(), document_id=source), "b", 404)
    old = review(h, document_id=source)
    assert upload(h, sid, b"two", source_id=source).status_code == 201
    confirm(h, old, 409)
    plan = review(h, document_id=source)
    assert sorted(x["version"] for x in plan["document_versions"]) == [1, 2]
    assert not plan["ids"] and not plan["blockers"]
    if h["backend"] == "sqlite":
        with h["sessions"]() as db:
            snapshot = db.connection().connection.driver_connection.serialize()
    change = confirm(h, plan)
    assert change["documents"] == [source] and not change["spaces"]
    with h["sessions"]() as db:
        assert db.get(Scope, sid)
        for model in (DocumentUpload, DocumentChunk, DocumentSearch, SourceVersion, Source):
            assert not db.scalar(select(model).where(model.scope_id == sid))
        assert "example.md" not in str(db.scalar(select(ChatRemoval)).decisions)
    assert upload(h, sid, b"one", source_id=source, upload_id=first).status_code == 410
    assert upload(h, sid, b"one", upload_id=first).status_code == 410
    assert upload(h, sid, b"new", source_id=source).status_code == 410
    assert confirm(h, review(h, space_id=sid))["spaces"] == [sid]
    if h["backend"] == "sqlite":
        with h["sessions"]() as db:
            ledger = deletion_ledger(db.connection())
        with create_engine("sqlite://").begin() as target:
            target.connection.driver_connection.deserialize(snapshot)
            assert target.scalar(select(Scope.id).filter_by(id=sid))
            recover_conversations(target, h["app"].state.private_history.history, ledger)
            assert not target.scalar(select(Scope.id).filter_by(id=sid))
            assert not target.scalar(select(DocumentUpload.id).filter_by(scope_id=sid))


def test_space_with_shared_group_blocks_without_affecting_group(harness):
    h = harness
    enable(h)
    h["settings"].conversation_deletion_enabled = True
    group = call(h, "/groups", dict(name="Test", shared=True, operation_id=uid()))
    plan = review(h, space_id=group["scope_id"])
    assert "linked_chat_groups" in plan["blockers"]
    confirm(h, plan, 409)
    assert call(h, "/search")["groups"] == [group]


def test_delete_empty_and_legacy_chats_while_preserving_private_space(harness):
    h = harness
    legacy, _ = enable(h)
    h["settings"].conversation_deletion_enabled = True
    assert send(h, legacy, "Synthetic test text").status_code == 200
    new = call(h, "/new", dict(operation_id=uid(), mode="normal", title="Synthetic new chat"))
    row = next(x for x in call(h, "/search")["items"] if x["id"] == new["id"])
    assert row["space"] == "Synthetic new chat"
    for cid in (new["id"], legacy):
        plan = review(h, ids=[cid])
        assert not plan["blockers"]
        assert confirm(h, plan)["ids"] == [cid]
    assert not call(h, "/search")["items"]
    plan = review(h, space_id=new["scope_id"])
    assert plan["space"]["name"] == "Saved space" and not plan["ids"]
    assert confirm(h, plan)["spaces"] == [new["scope_id"]]


def test_adaptive_delivery_is_per_turn_and_replay_stays_frozen(harness):
    h = harness
    cid, _ = enable(h)
    h["settings"].adaptive_tone = True
    rid = uid()
    reply = send(h, cid, "I'm overwhelmed. Just the next step.", rid)
    assert reply.status_code == 200
    assert "Adaptive delivery" in h["provider"].calls[-1][0]["content"]
    assert "I'm overwhelmed. Just the next step." not in h["provider"].calls[-1][0]["content"]
    assert h["provider"].calls[-1][-1]["content"] == "I'm overwhelmed. Just the next step."
    h["settings"].adaptive_tone = False
    assert send(h, cid, "I'm overwhelmed. Just the next step.", rid).json() == reply.json()
    assert len(h["provider"].calls) == 1
    assert send(h, cid, "Give me detail now").status_code == 200
    assert "Adaptive delivery" not in h["provider"].calls[-1][0]["content"]


def test_tool_history_needs_explicit_review_no_late_approval_or_replay(harness):
    h = harness
    cid, _ = enable(h)
    h["settings"].conversation_deletion_enabled = True
    service = h["app"].state.agents
    service.provider = provider = CalculatorAgent(h)
    task = dict(
        run_id=uid(),
        task="Use calculator on 3 + 4",
        protocol_version="ada-agent-v1",
        allowed_tools=["calculator"],
    )
    run = create(h, cid, task).json()
    step = run["steps"][0]
    path = f"/v1/agent-runs/{run['id']}/steps/{step['id']}/approve"
    approval = dict(
        approval_id=uid(), **{k: step[k] for k in ("preview_hash", "argument_hash", "tool_version")}
    )
    assert "linked_agent_runs" in review(h, ids=[cid])["blockers"]
    old = review(h, ids=[cid], include_tool_history=True)
    assert old["counts"]["agent_runs"] == 1 and not old["blockers"]
    assert h["client"].post(path, headers=h["a"], json=approval).is_success
    confirm(h, old, 409)
    separate = call(h, "/new", dict(operation_id=uid(), mode="normal"))
    other = create(h, separate["id"], task | dict(run_id=uid())).json()
    preview = review(h, ids=[cid], include_tool_history=True)
    assert preview["counts"]["agent_receipts"] == 1 and not preview["blockers"]
    if h["backend"] == "sqlite":
        with h["sessions"]() as db:
            snapshot = db.connection().connection.driver_connection.serialize()
    confirm(h, preview)
    with h["sessions"]() as db:
        assert db.get(AgentRun, (h["a_id"], other["id"]))
        assert not db.get(AgentRun, (h["a_id"], run["id"]))
        for table in (AgentStep, AgentApproval, AgentReceipt):
            assert not db.scalar(select(table).filter_by(run_id=run["id"]))
        ledger = deletion_ledger(db.connection())
        assert task["task"] not in str(ledger)
    if h["backend"] == "sqlite":
        with create_engine("sqlite://").begin() as target:
            target.connection.driver_connection.deserialize(snapshot)
            recover_conversations(target, h["app"].state.private_history.history, ledger)
            assert not target.scalar(select(AgentRun.id).filter_by(id=run["id"]))
    assert create(h, separate["id"], task).status_code == 410
    assert h["client"].post(path, headers=h["a"], json=approval).status_code == 404
    assert len(provider.calls) == 3
    sid = separate["scope_id"]
    with h["sessions"].begin() as db:
        db.get(AgentRun, (h["a_id"], other["id"])).status = "running"
    active = review(h, space_id=sid, include_tool_history=True)
    assert "active_tool" in active["blockers"]
    confirm(h, active, 409)
    with h["sessions"].begin() as db:
        db.get(AgentRun, (h["a_id"], other["id"])).status = "pending_approval"
    confirm(h, review(h, space_id=sid, include_tool_history=True))
    assert len(provider.calls) == 3
