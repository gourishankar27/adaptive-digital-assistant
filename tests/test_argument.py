from datetime import datetime
from uuid import uuid4

from sqlalchemy import select
from test_companion import turn
from test_study import create, post, ready

from ada.models import Event, SourceVersion


def inputs(h):
    cid, scope, p, s = ready(h)
    h["settings"].debate = True
    rid, _ = turn(h, cid, "🙂 Test the prototype before buying parts.")
    path = p + "/evidence"
    q = dict(conversation_id=cid, timezone="Asia/Tokyo", query="prototype")
    return p, path, q, rid, s


def test_exact_quote_never_trust_client_text_dates_or_cross_scope(harness):
    h = harness
    p, path, q, rid, s = inputs(h)
    assert post(h, path, q, None).status_code == 401
    assert post(h, path, q, "b").status_code == 404
    assert post(h, path, q | dict(timezone="../Test")).status_code == 422
    h["settings"].debate = False
    assert post(h, path, q).status_code == 409
    h["settings"].debate = True
    source = post(h, path, q).json()["items"][0]
    assert source["request_id"] == rid and source["timezone"] == "Asia/Tokyo"
    assert datetime.fromisoformat(source["date"]).utcoffset().total_seconds() == 9 * 3600
    pin = dict(version_id=source["version_id"], content_hash=source["content_hash"], start=2, end=6)
    b = dict(
        conversation_id=q["conversation_id"],
        timezone="America/New_York",
        decision="Buy today",
        tradeoff="cost",
    )

    def ask(**kw):
        return post(h, p + "/argument", b | kw)

    assert not ask().json()["challenge"]
    assert ask(challenge=pin).json()["challenge"]["quote"] == "Test"
    for change in [
        dict(quote="made up"),
        dict(end=9999),
        dict(content_hash="1" * 64),
        dict(start=-1),
    ]:
        assert ask(challenge=pin | change).status_code in (409, 422)
    assert ask(challenge=pin, support=pin).status_code == 409
    with h["sessions"].begin() as db:
        event = db.scalar(select(Event).filter_by(request_id=rid, role="assistant"))
        v = db.get(SourceVersion, event.id)
        fake = pin | dict(version_id=v.id, content_hash=v.content_hash, start=0, end=1)
    assert ask(challenge=fake).status_code == 409
    op = dict(
        operation_id=str(uuid4()),
        review="confirm",
        expected_epoch=0,
        conversation_id=q["conversation_id"],
        version_id=pin["version_id"],
    )
    assert post(h, p + "/withdraw", op | dict(expected_epoch=2)).status_code == 410
    post(h, p + "/withdraw", op).raise_for_status()
    assert not post(h, path, q).json()["items"]
    assert ask(challenge=pin).status_code == 409
    with h["sessions"].begin() as db:
        assert db.get(SourceVersion, pin["version_id"]).content[2:6] == "Test"


def test_untrusted_or_future_evidence_never_becomes_owner_quote(harness):
    h = harness
    p, path, q, rid, s = inputs(h)
    source = post(h, path, q).json()["items"][0]
    s.clock = lambda: 0
    assert not post(h, path, q).json()["items"]
    from ada.models import now_ms

    s.clock = now_ms
    with h["sessions"].begin() as db:
        v = db.get(SourceVersion, source["version_id"])
        v.trust_class = "spoken_unreviewed"
    assert not post(h, path, q).json()["items"]
    b, v = create(h, p.split("/")[3])
    assert post(h, p + "/cards", b | dict(timezone="../bad")).status_code == 422
