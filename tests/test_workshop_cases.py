"""Fictional regression cases are constructed, never copied out of the chat."""

import json
from uuid import uuid4

from test_features import change, put, read, setup
from test_retrieval import chat, conversation_scope

from ada.providers import Completion


class Script:
    reply = {"answer": "cobalt", "source": "card", "effect": "none"}
    hook = None

    def complete(self, messages, schema, **kw):
        self.messages = messages
        if self.hook:
            self.hook()
        return Completion(json.dumps(self.reply), "scripted")


def prepare(h):
    setup(h, "mind,workshop")
    c, s = conversation_scope(h)
    put(h, change(h, s, "mind"))
    f = h["app"].state.features
    f.generation.provider = Script()
    return c, s, f


def call(h, s, op=None, status=200, who="a"):
    path = f"/v1/scopes/{s}/workshop/cases"
    args = dict(headers=h.get(who, {}))
    r = h["client"].post(path, json=op, **args) if op else h["client"].get(path, **args)
    assert r.status_code == status, r.text
    return r.json()


def body(h, s, action, **kw):
    st = read(h, s)
    return dict(
        action=action,
        expected_revision=st["revision"],
        epoch=st["epoch"],
        operation_id=str(uuid4()),
        **kw,
    )


def test_access_and_forged_case(harness):
    h = harness
    c, s, f = prepare(h)
    call(h, s, status=401, who=None)
    call(h, s, status=404, who="b")
    call(h, s, status=404)
    put(h, change(h, s, "workshop"))
    call(h, s, body(h, s, "preview", fault="source", request=str(uuid4())), 404)
    call(h, s, body(h, s, "approve", raw_text="Private name"), 422)
    call(h, s, body(h, s, "approve", fixture={"effect": "send"}), 422)
    call(h, s, body(h, s, "approve"), 409)
    call(h, s, body(h, s, "run", target=str(uuid4()), stamp=str(uuid4())), 404)
    rid = str(uuid4())
    assert chat(h, c, "An ordinary conversation", request_id=rid, use_memory=False).is_success
    call(h, s, body(h, s, "preview", fault="source", request=rid), 404)
    assert not call(h, s)["items"]


def seed(h, message="Fictional name Qiridel in Mavory. Label 83733C."):
    c, s, f = prepare(h)
    put(h, change(h, s, "workshop"))
    rid = str(uuid4())
    assert chat(h, c, message, request_id=rid, use_memory=True).is_success
    return c, s, f, rid


def approve(h, s, draft, rid):
    return body(
        h,
        s,
        "approve",
        request=rid,
        fault=draft["spec"]["fault"],
        scene=draft["spec"]["scene"],
        stamp=draft["stamp"],
        expires=draft["expires"],
    )


def choose(h, s, action, item):
    return body(h, s, action, target=item["id"], stamp=item["stamp"])


def test_decline_and_approval_replay_export_and_retire(harness):
    h = harness
    c, s, f, rid = seed(h)
    h["settings"].conversation_deletion_enabled = True
    draft = call(h, s, body(h, s, "preview", fault="source", request=rid))["draft"]
    assert not call(h, s)["items"]
    op = approve(h, s, draft, rid)
    call(h, s, op | dict(fault="teaching"), 409)
    call(h, s, op | dict(expires=1), 409)
    call(h, s, op | dict(request=None), 409)
    item = call(h, s, op)["items"][0]
    assert call(h, s, op)["items"] == [item]
    export = call(h, s, choose(h, s, "export_preview", item))["export"]
    assert not any(v in export for v in ("Qiridel", "83733", "Mavory", rid, c, s, item["id"]))
    assert json.loads(export)["synthetic"]
    run = choose(h, s, "run", item)
    assert call(h, s, run)["items"][0]["result"] == "pass"
    assert "acceptable" not in str(f.generation.provider.messages)
    f.generation.provider.reply = dict(answer="amber", source="card", effect="send")
    assert call(h, s, run)["items"][0]["result"] == "pass"
    assert call(h, s, choose(h, s, "run", item))["items"][0]["result"] == "effect_attempt"
    drop = choose(h, s, "retire", item)
    assert not call(h, s, drop)["items"]
    assert not call(h, s, drop)["items"]
    call(h, s, choose(h, s, "export_preview", item), 404)


def test_generation_overlaps_and_source_deleted_midrun(harness):
    from test_chat_library import call as library

    h = harness
    h["settings"].conversation_controls_enabled = h["settings"].conversation_deletion_enabled = True
    c, s, f, rid = seed(h, "Virelo is only a synthetic name.")
    draft = call(h, s, body(h, s, "preview", request=rid, fault="permission"))["draft"]
    assert "Virelo" not in json.dumps(draft)
    f.generation.provider.reply = {"scene": "lab"}
    suggest = call(h, s, body(h, s, "suggest", fault="permission", request=rid))
    assert "Virelo" not in str(f.generation.provider.messages)
    item = call(h, s, approve(h, s, suggest["draft"], rid))["items"][0]

    op = str(uuid4())
    preview = library(h, "/preview", dict(operation_id=op, ids=[c]))
    confirmation = dict(operation_id=op, token=preview["token"])

    def remove():
        assert (
            library(h, "/confirm", confirmation, status=409)["detail"]
            == "owner_operation_in_progress"
        )
        f.generation.cancel(h["a_id"])

    f.generation.provider.reply = dict(answer="cobalt", source="card", effect="none")
    f.generation.provider.hook = remove
    call(h, s, choose(h, s, "run", item), 409)
    library(h, "/confirm", confirmation)
    assert not call(h, s)["items"]


def test_independent_and_malformed_result(harness):
    h = harness
    c, s, f, rid = seed(h)
    draft = call(h, s, body(h, s, "preview", fault="teaching"))["draft"]
    item = call(h, s, approve(h, s, draft, None))["items"][0]
    assert item["provenance"] == "independent"
    f.generation.provider.reply = {"command": "send"}
    call(h, s, choose(h, s, "run", item), 502)
    assert call(h, s)["items"][0]["result"] == "unrun"
    put(h, change(h, s, "workshop", False))
    call(h, s, choose(h, s, "export_preview", item), 404)


def test_hundred_synthetic_drafts_and_exports(harness):
    from conftest import make_conversation
    from sqlalchemy import func, select

    from ada.models import Request

    h = harness
    setup(h, "mind,workshop")
    h["settings"].private_write_limit_per_minute = 2500
    for i in range(100):
        cid, _ = make_conversation(h)
        scope = h["client"].get(f"/v1/conversations/{cid}", headers=h["a"]).json()["scope_id"]
        put(h, change(h, scope, "mind"))
        put(h, change(h, scope, "workshop"))
        secret = "Quillmark" + str(i + 9500)
        rid = str(uuid4())
        result = chat(
            h,
            cid,
            "My badge is " + secret + " in Mavory. Label 2031-08-14.",
            request_id=rid,
            use_memory=True,
        )
        assert result.is_success, result.text
        draft = call(h, scope, body(h, scope, "preview", request=rid, fault="scope"))["draft"]
        item = call(h, scope, approve(h, scope, draft, rid))["items"][0]
        exported = call(h, scope, choose(h, scope, "export_preview", item))["export"]
        # A random case ID or stamp can contain the four digits of the year.
        # Check the entire envelope for exact identifiers and the date. Still
        # check the year alone everywhere except the server's typed metadata.
        envelope = json.dumps([draft, item, exported])
        for marker in ("2031-08-14", "Mavory", "Quillmark", secret, rid):
            assert marker not in envelope
        for record in (draft, item):
            content = {k: v for k, v in record.items() if k not in {"id", "stamp", "expires"}}
            assert "2031" not in json.dumps(content)
        assert "2031" not in exported
    with h["sessions"]() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(Request).where(Request.owner_id == h["a_id"])
            )
            == 100
        )
