"""Attribution is a ceiling on learning. Legacy chat does not require it."""

from uuid import uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import select
from test_curiosity import scope_for
from test_features import change, put, setup

from ada.evidence import content_hash
from ada.models import Event, Request, SourceVersion

EXAMPLE = "I like mint 🌱. A newspaper quoted me. I tried cafe\u0301."


def plan(h, text=EXAMPLE):
    setup(h, "said_by")
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    approval = change(h, sid, "said_by")
    put(h, approval)
    rid = str(uuid4())
    assert send(h, cid, text, rid).status_code == 200
    with h["sessions"]() as db:
        key = db.scalar(select(Event.id).filter_by(owner_id=h["a_id"], role="user", request_id=rid))
    body = dict(
        operation_id=str(uuid4()),
        expected_revision=1,
        epoch=approval["epoch"],
        content_hash=content_hash(text),
        scope_id=sid,
        conversation_id=cid,
        attempt=1,
        offsets="unicode_scalar",
        spans=[dict(start=0, end=len(text), origin="typed")],
    )
    return body, f"/v1/requests/{rid}/said-by", f"/v1/source-versions/{key}/said-by"


def test_invalid_map_is_not_permission(harness):
    h = harness
    data, url, detail = plan(h)

    def put_map(body, who="a"):
        return h["client"].put(url, json=body, headers=h[who])

    assert h["client"].put(url, json=data).status_code == 401
    assert put_map(data, "b").status_code == 404
    assert h["client"].get(detail, headers=h["a"]).status_code == 404
    for override in (
        dict(content_hash="0" * 64),
        dict(attempt=2),
        dict(expected_revision=0),
        dict(epoch=7),
        dict(scope_id=str(uuid4())),
        dict(conversation_id=str(uuid4())),
        dict(offsets="utf16"),
        dict(spans=[]),
        dict(spans=data["spans"] * 2),
        *(
            dict(spans=[dict(start=a, end=b, origin=kind)])
            for a, b, kind in (
                (1, len(EXAMPLE), "typed"),
                (0, len(EXAMPLE) - 1, "typed"),
                (0, len(EXAMPLE) + 1, "typed"),
                (-1, 1, "typed"),
                (0, len(EXAMPLE), "press"),
                (False, len(EXAMPLE), "typed"),
            )
        ),
    ):
        assert put_map(data | override).status_code in (404, 409, 422)
    assert h["client"].get(detail, headers=h["a"]).status_code == 404
    with h["sessions"].begin() as db:
        row = db.get(Request, (h["a_id"], url.split("/")[3]))
        row.finished_at -= 180_000
    assert put_map(data).status_code == 409


def test_mixed_scalar_positions_retry_and_withdrawal(harness):
    from ada.said_by import statements

    h = harness
    data, url, detail = plan(h)
    assert h["client"].get(detail, headers=h["b"]).status_code == 404
    a = EXAMPLE.index("A newspaper")
    b = EXAMPLE.index("I tried")
    data["spans"] = [
        dict(start=0, end=a, origin="typed"),
        dict(start=a, end=b, origin="pasted"),
        dict(start=b, end=len(EXAMPLE), origin="dictated"),
    ]

    def annotate(body):
        return h["client"].put(url, json=body, headers=h["a"])

    result = annotate(data)
    assert result.status_code == 200, result.text
    assert EXAMPLE not in result.text
    assert [i["eligible"] for i in result.json()["spans"]] == [True, False, False]
    assert result.json() == annotate(data).json() == h["client"].get(detail, headers=h["a"]).json()
    assert (
        annotate(data | dict(spans=[dict(start=0, end=len(EXAMPLE), origin="typed")])).status_code
        == 409
    )
    svc = h["app"].state.features
    with svc.locked(None, data["scope_id"], owner=h["a_id"]) as (db, user):
        assert [s.text for s in statements(svc, db, user, detail.split("/")[3])] == [
            "I like mint 🌱."
        ]
    put(h, change(h, data["scope_id"], "said_by", False))
    assert h["client"].get(detail, headers=h["a"]).status_code == 404
    from ada.chat_removal import apply, inspect_selection
    from ada.history_models import HistoryRecord

    with svc.locked(None, owner=h["a_id"]) as (db, user):
        review = inspect_selection(
            db,
            user,
            dict(ids=[data["conversation_id"]], keep=[], affected=[], forget=[]),
            svc.history,
        )
        assert review["summary"]["counts"]["derived_records"] == 1
        apply(db, user, review, str(uuid4()), svc.history, 12)
        assert not db.scalar(select(HistoryRecord.id).filter_by(owner_id=user.id, kind="said_by"))
        assert not db.scalar(
            select(HistoryRecord.id).filter_by(owner_id=user.id, kind="record_link")
        )


def test_unreviewed_source_is_never_promoted(harness):
    h = harness
    data, url, detail = plan(h)
    with h["sessions"].begin() as db:
        event = db.get(Event, detail.split("/")[3])
        db.get(SourceVersion, event.id).trust_class = event.trust_class = "spoken_unreviewed"
    assert h["client"].put(url, json=data, headers=h["a"]).status_code == 409


@pytest.mark.parametrize(
    "topic",
    ["maps", "guitars", "sleep", "studying", "robots", "music", "jogging", "baking", "math", "tea"],
)
def test_third_party_text_and_examples(topic):
    from ada.said_by import direct_statement

    for raw in (
        f"I read the article “I love {topic}.”",
        f"My friend said I like {topic}.",
        f"Pasted from a site: I enjoy {topic}.",
        f'"I like {topic}."',
    ):
        assert not direct_statement(raw)
    for raw in (
        f"I love {topic}.",
        f"My favorite subject is {topic}.",
        f"I am studying {topic}.",
        f"I care about {topic}.",
    ):
        assert direct_statement(raw)
    assert not direct_statement(f"I like {topic}?")
