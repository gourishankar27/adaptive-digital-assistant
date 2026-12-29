"""Host routing, attribution and archived extraction behavior, without a real gateway."""

import json
from threading import Event
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select
from test_asu import CHAT, VISION, config, response
from test_consolidation import enqueue, job
from test_memory import note, scope
from test_proposals import detail, extract, pin

from ada.asu import AsuAgent, AsuConsolidator, AsuExtractor, AsuProvider, AsuVision
from ada.extraction import EXTRACTOR_VERSION, LEGACY_PROMPT, extraction_messages
from ada.models import Claim
from ada.providers import ProviderError

NANO = "mistral-5-nano"


@pytest.mark.parametrize("model,effort", [(NANO, "high"), (VISION, "none")])
def test_image_route_is_independent_and_has_room_for_reasoning(model, effort):
    cfg = config(one_shot=True, **({} if model == NANO else {"asu_vision_model": model}))
    assert AsuProvider(cfg).model == CHAT and AsuAgent(cfg).model == VISION
    assert AsuExtractor(cfg).model == CHAT

    def serve(request):
        body = json.loads(request.content)
        assert body["model"] == model and body["reasoning_effort"] == effort
        if effort == "high":
            assert body["max_tokens"] >= 4096
        assert request.headers["x-obleth-boons"] == "off"
        assert "tools" not in body
        assert len(body["messages"][-1]["content"]) == 2
        return httpx.Response(200, json=response(model, "a blue rectangle"))

    vision = AsuVision(cfg, httpx.MockTransport(serve))
    assert vision.describe("AA==", "What is visible?", Event()) == "a blue rectangle"


def test_catalog_requires_the_selected_native_image_processor_only_when_enabled():
    from scripts.check_asu import check

    models = [
        {"id": CHAT, "model_type": "chat", "supports_response_schema": True},
        {
            "id": VISION,
            "model_type": "chat",
            "supports_function_calling": True,
            "supports_vision": True,
        },
    ]
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": models}))
    assert AsuProvider(config(), transport).available()
    assert check(config(), vision_cases=True, transport=transport) == 1
    assert AsuProvider(config(asu_vision_model=VISION, one_shot=True), transport).available()
    provider = AsuProvider(config(one_shot=True), transport)
    assert not provider.available()
    models.append({"id": NANO, "model_type": "chat", "supports_vision": True})
    assert provider.available()
    models[-1]["boons"] = ["vision"]
    assert not provider.available()
    models[-1]["boons"] = []
    models[-1]["boon_details"] = {"vision": {"active": True, "native": False}}
    assert not provider.available()


def test_vision_truncation_never_retries_or_changes_model():
    calls = []

    def upstream(req):
        calls.append(json.loads(req.content)["model"])
        return httpx.Response(200, json=response(NANO, None, "length"))

    v = AsuVision(config(one_shot=True), httpx.MockTransport(upstream))
    with pytest.raises(ProviderError, match="response_truncated"):
        v.describe("AA==", "Read this.", Event())
    assert calls == [NANO]


def test_asu_attributes_are_versioned_identically_in_each_extraction_path(harness):
    h = harness
    direct = h["app"].state.proposals
    queued = h["app"].state.consolidation
    s = scope(h)
    n = note(h, s, "Project Aspen uses Kotlin.")
    source = pin(n)
    candidate = {
        "subject": "Aspen",
        "predicate": "language",
        "value": "Kotlin",
        "kind": "fact",
        "support": [source],
    }
    old = extraction_messages([source])[0]["content"]
    seen = []

    def upstream(req):
        assert h["sessions"].kw["bind"].pool.checkedout() == 0
        body = json.loads(req.content)
        system, user = body["messages"]
        assert system["content"] != old and "predicate" in system["content"].lower()
        assert "Aspen" not in system["content"] and "Aspen" in user["content"]
        seen.append(system["content"])
        return httpx.Response(200, json=response(content=json.dumps({"candidates": [candidate]})))

    transport = httpx.MockTransport(upstream)
    direct.provider = AsuExtractor(config(), transport)
    queued.provider = AsuConsolidator(config(), transport)
    payload = {"extraction_id": str(uuid4()), "sources": [source]}
    r = extract(h, s, payload)
    assert r.status_code == 201
    record = r.json()
    assert record["state"] == "completed"
    assert record["extractor_version"] == "selected-sources-v2"
    body = {"job_id": str(uuid4()), "kind": "proposals", "sources": [source]}
    assert queued._policy("proposals")["content_version"] == record["extractor_version"]
    assert enqueue(h, s, body).status_code == 201 and queued.run_once()
    result = job(h, body["job_id"]).json()
    assert result["status"] == "completed" and len(seen) == 2 and seen[0] == seen[1]
    for receipt in [record, result["receipt"]]:
        (item,) = receipt["proposal_ids"]
        p = detail(h, item).json()
        assert p["extractor_version"] == record["extractor_version"]
        assert p["status"] == "pending" and p["candidate"]["predicate"] == "language"
        assert p["support"][0]["evidence"]["quote"] == n["content"]
    assert extract(h, s, payload).json() == record and len(seen) == 2
    with h["sessions"]() as db:
        assert db.scalar(select(func.count()).select_from(Claim)) == 0
    assert EXTRACTOR_VERSION == "selected-sources-v1"
    assert extraction_messages([source])[0]["content"] == old


def test_old_completed_extraction_replays_and_old_pending_work_is_fenced(harness):
    h = harness
    direct = h["app"].state.proposals
    queue = h["app"].state.consolidation
    area = scope(h)
    source = pin(note(h, area, "Synthetic trip note."))
    calls = []

    def only_legacy(req):
        system, _ = json.loads(req.content)["messages"]
        calls.append(system["content"])
        return httpx.Response(200, json=response(content='{"candidates":[]}'))

    cfg = config()
    transport = httpx.MockTransport(only_legacy)
    direct.provider = AsuExtractor(cfg, transport)
    queue.provider = AsuConsolidator(cfg, transport)
    direct.provider.extraction_prompt = queue.provider.extraction_prompt = LEGACY_PROMPT
    prior = {"extraction_id": str(uuid4()), "sources": [source]}
    old = extract(h, area, prior).json()
    assert old["state"] == "completed" and old["extractor_version"] == EXTRACTOR_VERSION
    pending = {"job_id": str(uuid4()), "kind": "proposals", "sources": [source]}
    assert enqueue(h, area, pending).status_code == 201
    prior_policy = queue._policy("proposals")
    prior_summary = queue._policy("episode")
    direct.provider = AsuExtractor(cfg, transport)
    queue.provider = AsuConsolidator(cfg, transport)
    assert queue._policy("proposals")["definition_hash"] != prior_policy["definition_hash"]
    assert queue._policy("episode") == prior_summary
    assert extract(h, area, prior).json() == old
    assert queue.run_once()
    assert job(h, pending["job_id"]).json()["status"] == "stale"
    assert calls == [extraction_messages([])[0]["content"]]
