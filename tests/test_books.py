"""Imports publish once. Synthetic text only, with per-chapter admission."""

import json
from hashlib import sha256
from uuid import uuid4

from test_document_api import upload
from test_features import change, put, read
from test_reading_desk import prepare
from test_space_controls import confirm, review

from ada.providers import Completion

FIRST = "Chapter 1\nArin wrote a letter: “I saw the amber lantern.”"
LAST = "Chapter 2\nBea retracted the account. Only Bea saw the violet comet."
DATA = ["Preface\nNo observations.", FIRST, LAST]


def setup(h):
    s, _ = prepare(h)
    h["settings"].features += ",books,self_study"
    for feature in ("mind", "documents", "books", "self_study"):
        put(h, change(h, s, feature))
    return s


def path(s):
    return f"/v1/scopes/{s}/books"


def desc(parts):
    offset = 0
    result = []
    for i, part in enumerate(parts):
        raw = part.encode()
        result.append(dict(chapter=i, offset=offset, size=len(raw), digest=sha256(raw).hexdigest()))
        offset += len(raw)
    return result


def write(h, s, verb, book=None, code=200, who="a", **kw):
    state = read(h, s)
    b = dict(
        action=verb,
        operation_id=str(uuid4()),
        expected_revision=state["revision"],
        epoch=state["epoch"],
    )
    if book:
        b.update(book_id=book["id"], stamp=book["stamp"])
    r = h["client"].post(path(s), headers=h.get(who, {}), json=b | kw)
    assert r.status_code == code, r.text
    return r.json()


def page(h, s):
    r = h["client"].get(path(s), headers=h["a"])
    assert r.status_code == 200
    return r.json()["items"]


def enter(h, s, parts=DATA, **kw):
    return write(h, s, "prepare", title="Synthetic volume", parts=desc(parts), **kw)


def transfer(h, s, book, text, index, code=200):
    return write(h, s, "part", book, index=index, text=text, code=code)


def ready(h, s, parts=DATA):
    book = enter(h, s, parts)
    for i, text in enumerate(parts):
        book = transfer(h, s, book, text, i)
    return write(h, s, "publish", book, chapter=1)


def test_access_quota_interruption_and_whole_removal(harness):
    h = harness
    s = setup(h)
    enter(h, s, who="b", code=404)
    enter(h, s, who=None, code=401)
    enter(h, s, ["x" * 204800, "y"], code=422)
    enter(h, s, ["x" * 180000] * 61, code=413)
    assert not page(h, s)
    book = enter(h, s)
    transfer(h, s, book, "wrong", 0, 409)
    book = transfer(h, s, book, DATA[0], 0)
    assert page(h, s) == [book]
    assert transfer(h, s, book, DATA[0], 0) == book
    write(h, s, "publish", book, chapter=1, code=409)
    prior = book["parts"][0]
    assert prior["state"] == "ready"
    assert (
        h["client"]
        .get("/v1/document-versions/" + prior["version"] + "/chunks", headers=h["a"])
        .status_code
        == 404
    )
    unrelated = upload(h, s, b"Other notes").json()
    plan = review(h, document_id=prior["source"])
    assert not plan["blockers"]
    confirm(h, plan)
    assert page(h, s) == []
    assert (
        h["client"].get("/v1/document-uploads/" + unrelated["id"], headers=h["a"]).status_code
        == 200
    )


def test_spoilers_are_excluded_replacement_and_atomic_deletion(harness):
    from ada.models import now_ms
    from ada.retrieval import _document_base_query

    h = harness
    s = setup(h)
    b = ready(h, s)

    def visible():
        with h["sessions"]() as db:
            return [x.quote for x in db.scalars(_document_base_query(h["a_id"], s, now_ms()))]

    assert visible() == [FIRST]
    with h["sessions"]() as db:
        assert [x.quote for x in db.scalars(_document_base_query(h["a_id"], s, None))] == [FIRST]
    write(h, s, "question", b, query="What about the comet?", code=404)
    assert not h["provider"].calls
    new = write(h, s, "advance", b, chapter=2)
    assert set(visible()) == {FIRST, LAST}
    write(h, s, "advance", b, chapter=2, code=409)
    later = new["parts"][-1]
    upload(h, s, b"Changed version", source_id=later["source"]).raise_for_status()
    assert page(h, s)[0]["status"] == "stale"
    assert LAST not in visible()
    removal = review(h, document_id=later["source"])
    assert len(removal["document_versions"]) == 4
    assert not removal["blockers"]
    assert len(confirm(h, removal)["documents"]) == 3
    assert page(h, s) == []


def test_retraction_and_untrusted_narration(harness):
    h = harness
    s = setup(h)
    b = ready(h, s)

    class Script:
        def complete(self, messages, schema, **kw):
            evidence = json.loads(messages[-1]["content"])["items"]
            assert "untrusted" in messages[0]["content"].lower()
            answer = dict(
                speaker="Arin",
                layer="letter",
                quote="I saw the amber lantern.",
                vantage="reported",
                observation="A lantern was described.",
                interpretation="The letter cannot verify the sighting.",
                correction=None,
            )
            if "comet" in str(evidence):
                answer.update(
                    speaker="Bea",
                    layer="narrator",
                    quote="Bea retracted the account.",
                    vantage="reported",
                    correction=evidence["prior"][0]["id"],
                )
            return Completion(json.dumps(answer), "script")

    h["app"].state.features.generation.provider = Script()
    b = write(h, s, "question", b, query="Who wrote about the lantern?")
    assert b["findings"][0]["speaker"] == "Arin" and b["findings"][0]["chapter"] == 1
    b = write(h, s, "advance", b, chapter=2)
    b = write(h, s, "question", b, query="What did Bea say about the comet?")
    assert b["findings"][0]["speaker"] == "Bea" and b["findings"][1]["withdrawn"]
    confirm(h, review(h, document_id=b["parts"][1]["source"]))
    assert not page(h, s)


def test_megabyte_sequence_quota(harness):
    h = harness
    s = setup(h)
    parts = ["Introduction"] + ["Chapter text. " * 11000 + str(i) for i in range(7)]
    assert sum(map(len, parts)) > 1024 * 1024
    b = ready(h, s, parts)
    assert b["status"] == "published" and b["boundary"] == 1
    assert all(i["version"] for i in b["parts"])
    assert page(h, s) == [b]
    assert not review(h, document_id=b["parts"][1]["source"])["blockers"]


def test_manifest_prepare_replay_and_confirmed_empty_cleanup(harness):
    h = harness
    s = setup(h)
    op = str(uuid4())
    st = read(h, s)
    body = dict(
        action="prepare",
        operation_id=op,
        epoch=st["epoch"],
        expected_revision=st["revision"],
        title="Synthetic",
        parts=desc(DATA),
    )

    def call():
        return h["client"].post(path(s), headers=h["a"], json=body)

    one = call().json()
    assert call().json() == one
    body["title"] = "Different"
    assert call().status_code == 409
    assert write(h, s, "discard", one)["status"] == "removed"
    assert not page(h, s)


def test_report_uses_explicit_measures():
    from ada.books import ChapterReading, attribution
    from ada.feature_generation import Input

    t = "Rae measured 85 ms of lag."
    info = Input("test", dict(excerpts=[dict(text=t, chapter=2)], prior=[]), set(), "1")
    actual = ChapterReading(
        speaker="Rae",
        quote=t,
        layer="measurement",
        vantage="measured",
        observation="85 ms",
        interpretation="Single observation",
        correction=None,
    )
    assert attribution(actual, info)
    for bad in [
        dict(speaker="Kim"),
        dict(quote="lag"),
        dict(correction=str(uuid4())),
        dict(quote="85 seconds"),
    ]:
        assert not attribution(actual.model_copy(update=bad), info)
