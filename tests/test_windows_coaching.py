"""Windows additions must not weaken the existing coaching contract."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_companion import post, setup_coach, turn
from test_features import change, put

from ada.evidence import content_hash


def arranged(h):
    cid, sid, item, path = setup_coach(h)
    f = h["app"].state.features
    f.history.vault = h["app"].state.coaching.history.vault
    h["settings"].features = "said_by,goal_coaching_v1"
    for name in ("mind", "said_by", "goal_coaching_v1"):
        put(h, change(h, sid, name))
    return cid, sid, item, path


def annotate(h, cid, sid, rid, text, origin="typed", revision=3):
    data = dict(
        scope_id=sid,
        conversation_id=cid,
        expected_revision=revision,
        attempt=1,
        epoch=0,
        operation_id=str(uuid4()),
        offsets="unicode_scalar",
        content_hash=content_hash(text),
        spans=[dict(start=0, end=len(text), origin=origin)],
    )
    r = h["client"].put(f"/v1/requests/{rid}/said-by", json=data, headers=h["a"])
    assert r.status_code == 200, r.text


def test_new_enrollment_requires_attribution_before_reservation_and_feedback(harness):
    h = harness
    cid, sid, _, _ = arranged(h)
    words = "I have ten minutes free."
    rid, _ = turn(h, cid, words)
    assert not post(h, cid, rid).json()["reservation_id"]
    annotate(h, cid, sid, rid, words, "pasted")
    assert not post(h, cid, rid).json()["reservation_id"]
    rid, answer = turn(h, cid, words)
    annotate(h, cid, sid, rid, words)
    with ThreadPoolExecutor(2) as pool:
        offers = list(pool.map(lambda _: post(h, cid, rid).json()["reservation_id"], range(2)))
    assert len([i for i in offers if i]) == 1
    reservation = next(i for i in offers if i)
    operations = [str(uuid4()), str(uuid4())]
    with ThreadPoolExecutor(2) as pool:
        shown = list(
            pool.map(
                lambda op: post(h, cid, rid, reservation, operation_id=op).json()["offer"],
                operations,
            )
        )
    assert len([i for i in shown if i]) == 1
    assert "geometry" not in answer["response"]
    assert not post(h, cid, rid, reservation).json()["offer"]
    path = f"/v1/requests/{rid}/delivery"
    params = dict(scope_id=sid, issued=operations[next(i for i, o in enumerate(shown) if o)])
    assert h["client"].get(path, params=params).status_code == 401
    assert h["client"].get(path, params=params, headers=h["b"]).status_code == 404
    assert (
        h["client"].get(path, params=params | dict(issued=str(uuid4())), headers=h["a"]).status_code
        == 404
    )
    display = h["client"].get(path, params=params, headers=h["a"])
    assert display.status_code == 200, display.text
    event = f"/v1/scopes/{sid}/decisions/{display.json()}"
    body = dict(operation_id=str(uuid4()), action="rendered", epoch=0, expected_revision=3)
    assert h["client"].post(event, json=body, headers=h["a"]).status_code == 200
    assert h["client"].get(path, params=params, headers=h["a"]).status_code == 404
    assert (
        h["client"]
        .post(event, json=body | dict(operation_id=str(uuid4())), headers=h["a"])
        .status_code
        == 409
    )


def test_revocation_between_reserve_and_present(harness):
    h = harness
    cid, sid, _, _ = arranged(h)
    rid, _ = turn(h, cid)
    annotate(h, cid, sid, rid, "I have ten minutes free.")
    reservation = post(h, cid, rid).json()["reservation_id"]
    assert reservation
    put(h, change(h, sid, "goal_coaching_v1", False))
    assert not post(h, cid, rid, reservation).json()["offer"]
    put(h, change(h, sid, "goal_coaching_v1", True))
    assert not post(h, cid, rid, reservation).json()["offer"]


@pytest.mark.parametrize(
    "word", ["five", "ten", "fifteen", "twenty", "a few", "7", "8", "9", "11", "12"]
)
def test_openings_and_confusable_reported_speech(word):
    from ada.companion import signal

    item = SimpleNamespace(fields={"description": "Review geometry"}, due_at=None)
    for form in [
        f"i have {word} minutes free.",
        f"i have got {word} minutes available",
        f"i’ve got {word} mins free!",
        f"i've got {word} minutes free",
    ]:
        assert signal(form, item, 0) == "free_time"
    for other in [
        f"my colleague has {word} minutes free",
        f'"i have {word} minutes free."',
        f"pasted: i have {word} minutes free",
        f"i had {word} minutes free",
    ]:
        assert not signal(other, item, 0)
