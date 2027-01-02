"""Bounded Windows search. Queries are literal and never become chat events."""

from time import perf_counter
from uuid import uuid4

from conftest import send
from sqlalchemy import func, insert, select
from test_features import change, put, setup, space
from test_work import body, save
from test_work import setup as conversation

from ada.models import Event, Request, now_ms


def grant(h):
    setup(h, "search")
    cid, scope = conversation(h)
    put(h, change(h, scope, "search"))
    return cid, scope


def find(h, sid, q, who="a", status=200, **options):
    r = h["client"].post(
        "/v1/me/search", headers=h[who] if who else {}, json=dict(scope_id=sid, query=q, **options)
    )
    assert r.status_code == status, r.text
    return r.json()


def test_disabled_denied_literal_and_highlight(harness):
    h = harness
    cid, sid = grant(h)
    find(h, sid, "no", None, 401)
    find(h, sid, "no", "b", 404)
    other = space(h)
    assert not find(h, other, "no")["items"]
    put(h, change(h, other, "search", False))
    find(h, other, "no", status=404)
    for q in ("a", "  ", "z" * 101):
        find(h, sid, q, status=422)
    find(h, sid, "no", kinds=["private"], status=422)
    assert send(h, cid, "Málaga Straße 🙂 سلام %_only 45").status_code == 200
    with h["sessions"]() as db:
        n = db.scalar(select(func.count()).select_from(Event))
    for q, term in [
        ("malaga", "Málaga"),
        ("STRASSE", "Straße"),
        ("سلام", "سلام"),
        ("%_", "%_"),
        ("only", "only"),
    ]:
        page = find(h, sid, q, kinds=["chat"])
        hit = page["items"][0]
        assert hit["scope_id"] == sid and hit["parent"] == cid
        assert hit["snippet"][hit["start"] : hit["end"]] == term
        assert hit["id"] != cid
    assert not find(h, sid, "%%")["items"]
    assert find(h, sid, "", recent=True)["items"][0]["id"] == cid
    with h["sessions"]() as db:
        assert n == db.scalar(select(func.count()).select_from(Event))
    put(h, change(h, sid, "search", False))
    find(h, sid, "malaga", status=404)


def test_sort_stable_per_kind_and_recheck_on_open(harness):
    h = harness
    _, sid = grant(h)
    for i in range(13):
        v = body()
        v["fields"]["description"] = (
            "Cafe" if i == 0 else f"Café {i}" if i == 1 else f"PrintCafe{i}"
        )
        save(h, sid, str(uuid4()), v).raise_for_status()
    page = find(h, sid, "cafe", kinds=["task"])
    assert len(page["items"]) == 8
    assert page["items"][0]["snippet"] == "Cafe" and page["items"][1]["snippet"] == "Café 1"
    rest = find(h, sid, "cafe", kinds=["task"], cursor=page["cursor"])
    assert len(rest["items"]) == 5
    assert len({x["id"] for x in page["items"] + rest["items"]}) == 13
    first = page["items"][0]
    assert find(h, sid, "cafe", target=first["id"], kinds=["task"])["items"] == [first]
    change1 = body(expected_revision=1)
    change1["fields"]["description"] = "New label"
    save(h, sid, first["id"], change1).raise_for_status()
    assert not find(h, sid, "cafe", target=first["id"], kinds=["task"])["items"]


def test_bounded_fifty_thousand(harness):
    h = harness
    cid, sid = grant(h)
    start = now_ms() - 100000
    with h["sessions"].begin() as db:
        for base in range(0, 25000, 500):
            batch = [
                dict(
                    id=str(uuid4()),
                    owner_id=h["a_id"],
                    conversation_id=cid,
                    status="completed",
                    content_hash="0" * 64,
                    base_revision=i,
                    messages=[],
                    provider="fake",
                    model="sample",
                    created_at=start + i * 2,
                    finished_at=start + i * 2 + 1,
                )
                for i in range(base, base + 500)
            ]
            db.execute(insert(Request), batch)
            db.execute(
                insert(Event),
                [
                    dict(
                        owner_id=h["a_id"],
                        conversation_id=cid,
                        id=str(uuid4()),
                        role=role,
                        request_id=r["id"],
                        trust_class="user_explicit" if role == "user" else "model_generated",
                        content="Rare café token"
                        if r["base_revision"] == 3 and role == "user"
                        else f"Ordinary synthetic entry {r['base_revision']}",
                        created_at=r["created_at"] + int(role == "assistant"),
                    )
                    for r in batch
                    for role in ("user", "assistant")
                ],
            )
    times = []
    for i in range(21):
        t = perf_counter()
        page = find(h, sid, "rare cafe", kinds=["chat"])
        if i:
            times.append((perf_counter() - t) * 1000)
        assert not page["partial"] and len(page["items"]) == 1
    print(f"50000 events · 20 warm HTTP calls · p95 {sorted(times)[18]:.1f} ms")
    hit = page["items"][0]
    assert find(h, sid, "rare cafe", target=hit["id"], kinds=["chat"])["items"] == [hit]


def test_journal_changes_are_rechecked(harness, tmp_path, monkeypatch):
    import test_journal as journal

    h = harness
    setup(h, "search")
    path, _ = journal.journal(h, tmp_path, monkeypatch)
    sid = path.split("/")[3]
    file, _ = journal.save_entry(h, path, journal.change())
    h["app"].state.features.history.vault = h["app"].state.journal.history.vault
    put(h, change(h, sid, "search"))
    query = "synthetic entry"
    hit = find(h, sid, query, kinds=["journal"])["items"][0]
    assert hit["kind"] == "journal"
    file.write_bytes(file.read_bytes() + b" unapproved")
    assert not find(h, sid, query)["items"]


def test_memory_correction_and_partial_without_remnants(harness):
    import test_memory

    h = harness
    _, sid = grant(h)
    note = test_memory.note(h, sid)
    fact = test_memory.add(h, sid, note, valid_from="2025-01-01T00:00:00Z").json()
    q = fact["value"][:8]
    assert find(h, sid, q, kinds=["memory"])["items"][0]["id"] == fact["id"]
    f = h["app"].state.features

    def unavailable(scan):
        raise ValueError()

    f.search_sources["routine"] = unavailable
    assert find(h, sid, q, kinds=["routine"]) == dict(
        items=[], partial=True, cursor=None, event_offset=None
    )
