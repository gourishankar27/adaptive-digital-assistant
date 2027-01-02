"""Dictionary scope, stale previews and typed clarification. No personal vocabulary."""

from uuid import uuid4

from test_features import change, put, read, setup, space

ALL = "mind,said_by,word_fixes,corrections,dictionary,global_dictionary"


def enable(h, sid, shared=False):
    for name in ["mind", "said_by", "word_fixes", "corrections", "dictionary"]:
        put(h, change(h, sid, name))
    put(h, change(h, sid, "global_dictionary", shared))


def path(sid):
    return f"/v1/scopes/{sid}/dictionary"


def fetch(h, sid, who="a", status=200):
    r = h["client"].get(path(sid), headers=h[who] if who else {})
    assert r.status_code == status, r.text
    return r.json()


def terms(term="KF", meaning="Kalman filter", heard="", context=""):
    return dict(term=term, meaning=meaning, heard=heard, context=context)


def request(view, *items, **fields):
    return (
        dict(
            operation_id=str(uuid4()),
            epoch=view["epoch"],
            collection=view["collection"],
            expected_revision=view["revision"],
            entries=list(items),
            action="add",
            shared=False,
        )
        | fields
    )


def apply(h, sid, body, status=200, who="a"):
    r = h["client"].post(path(sid), headers=h[who] if who else {}, json=body)
    assert r.status_code == status, r.text
    return r.json()


def commit(h, sid, *items, **fields):
    body = request(fetch(h, sid), *items, **fields)
    preview = apply(h, sid, body)
    assert preview["preview"] and preview["count"] == max(1, len(items))
    after = apply(h, sid, body | {"approve": preview["preview"]})
    return after["view"]


def test_auth_stale_interrupted(harness):
    h = harness
    s = setup(h, ALL)
    fetch(h, s, None, 401)
    fetch(h, s, "b", 404)
    assert not fetch(h, s)["items"]
    put(h, change(h, s, "dictionary", False))
    fetch(h, s, status=404)
    enable(h, s)
    v = fetch(h, s)
    body = request(v, terms())
    for who, status in ((None, 401), ("b", 404)):
        apply(h, s, body, status, who)
    for entries in (
        [terms(), terms("kf")],
        [terms(), terms("BB", "delete all")],
        [terms(heard="the")],
        [terms(), terms("ABC", "team\nproject")],
        [terms("KF", "UK"), terms("UK", "KF")],
        [terms("KF", "Kalman filter"), terms("X", "term", heard="May")],
        [],
    ):
        apply(h, s, body | {"entries": entries}, 422)
    apply(h, s, body | {"shared": True}, 404)
    assert not fetch(h, s)["items"]
    preview = apply(h, s, body)
    assert not fetch(h, s)["items"]
    final = body | {"approve": preview["preview"]}
    apply(h, s, final | {"entries": [terms("KF", "Other")]}, 409)
    put(h, change(h, s, "dictionary", False))
    apply(h, s, final, 404)
    put(h, change(h, s, "dictionary", True))
    apply(h, s, final, 409)
    assert not fetch(h, s)["items"]


def test_empty_prompt_dictionary_skips_materialization_without_caching(harness, monkeypatch):
    from types import SimpleNamespace

    from ada import lexicon
    from ada.models import User

    h = harness
    setup(h, ALL)
    home = read(h)["home_id"]
    sid = space(h)
    f = h["app"].state.features

    def context(message):
        with h["sessions"].begin() as db:
            user = db.get(User, h["a_id"])
            state = f.snapshot(db, user, sid)
            return lexicon.vocabulary(f, db, user, SimpleNamespace(scope_id=sid), message, state)

    with monkeypatch.context() as m:

        def unused(*args):
            raise AssertionError("Empty vocabulary should have no books to materialize.")

        m.setattr(lexicon, "Library", unused)
        assert context("How does a windmill work?") == []
    assert "Undefined" in context("Tune KF")[0].value
    commit(h, home, terms(meaning="Key frame"), shared=True)
    assert "Key frame" in context("Explain KF.")[0].value
    put(h, change(h, home, "global_dictionary", False))
    assert not context("Explain KF.")
    commit(h, sid, terms())
    assert "Kalman filter" in context("Explain KF.")[0].value


def test_dictionary_separation_and_two_way_consent(harness):
    from ada.lexicon import Library
    from ada.models import User

    h = harness
    setup(h, ALL)
    home = read(h)["home_id"]
    left, right = space(h), space(h)
    for s in (home, left):
        enable(h, s, True)
    enable(h, right)

    def meaning(sid):
        f = h["app"].state.features
        with h["sessions"].begin() as db:
            user = db.get(User, h["a_id"])
            result = Library(f, db, user, sid).context("Tell me more about KF")
            return result[0].value if result else ""

    commit(h, home, terms(meaning="Key frame"), shared=True)
    assert "Key frame" in meaning(left)
    assert not meaning(right)
    apply(h, left, request(fetch(h, left), terms(), shared=True), 404)
    a = commit(h, left, terms(heard="kay eff"))
    b = commit(h, right, terms(meaning="Kernel function"))
    assert "Kalman filter" in meaning(left)
    assert "Kernel function" in meaning(right)
    assert len(a["items"]) == 2 and len(b["items"]) == 1
    entry = next(r for r in a["items"] if not r["shared"])
    apply(h, left, request(a, terms("kf", "second expansion")), 409)
    preview = request(a, terms("KF", "Kernel field"), action="edit", id=entry["id"])
    receipt = apply(h, left, preview)
    assert "Kalman filter" in meaning(left)
    approved = preview | {"approve": receipt["preview"]}
    apply(h, left, approved)
    apply(h, left, approved)
    assert "Kernel field" in meaning(left)
    commit(h, left, action="remove", id=entry["id"])
    assert "Key frame" in meaning(left)
    put(h, change(h, home, "global_dictionary", False))
    assert not meaning(left)
    assert "Kernel function" in meaning(right)


def test_atomic_import_capacity_and_stale_collection(harness):
    h = harness
    s = setup(h, ALL)
    enable(h, s)
    terms300 = [terms("Node" + str(i), "Navigation reference") for i in range(300)]
    v = fetch(h, s)
    packet = request(v, *terms300, action="import")
    bad = request(v, *terms300[:-1], terms("node0"), action="import")
    apply(h, s, bad, 422)
    assert not fetch(h, s)["items"]
    apply(h, s, packet | {"entries": terms300 + [terms("KF")]}, 422)
    original = apply(h, s, request(v, terms()))
    assert not fetch(h, s)["items"]
    first = apply(h, s, packet)
    assert first["count"] == 300
    after = apply(h, s, packet | {"approve": first["preview"]})
    assert len(after["view"]["items"]) == 300
    apply(h, s, request(v, terms()) | {"approve": original["preview"]}, 409)
    apply(h, s, request(after["view"], terms()), 409)
    assert len(fetch(h, s)["items"]) == 300


def test_language_trigger_cases():
    from ada.lexicon import abbreviation

    for a in ("KF", "EKF", "UKF", "PID", "RPZ", "RRR", "QMS", "IRF", "LPF", "LQR"):
        for form in (
            "Can you tune my {}?",
            "Build {} today.",
            "How do I configure the {}?",
            "help me test {}!",
        ):
            assert abbreviation(form.format(a)) == a
        for form in (
            '"Can you tune my {}?"',
            "Pasted: test {}",
            "help me tst {}",
            "She said to tune {}",
        ):
            assert not abbreviation(form.format(a))
    for word in ("it", "network", "camera", "this", "API", "SYSTEM", "PC", "SERVER", "GPS", "ADA"):
        assert not abbreviation("Can you tune my " + word + "?")


def start(h):
    from conftest import make_conversation
    from test_curiosity import scope_for

    from ada.providers import Completion

    h["provider"].complete = lambda _: Completion("An ordinary answer.", "synthetic")
    setup(h, ALL)
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    enable(h, sid)
    return cid, sid


def test_asks_once_only_attributable(harness):
    from test_companion import turn
    from test_windows_coaching import annotate

    h = harness
    cid, sid = start(h)

    def ask(text, origin="typed"):
        rid, _ = turn(h, cid, text)
        annotate(h, cid, sid, rid, text, origin, revision=read(h, sid)["revision"])
        view = fetch(h, sid)
        response = h["client"].post(
            path(sid) + "/clarification",
            headers=h["a"],
            json=dict(
                operation_id=str(uuid4()),
                expected_revision=view["revision"],
                epoch=view["epoch"],
                request_id=rid,
            ),
        )
        assert response.status_code == 200, response.text
        return response.json()["abbreviation"]

    assert not ask("Tune KF?", "pasted")
    assert ask("Can you tune KF?") == "KF"
    assert not ask("Tune my KF?")
    commit(h, sid, terms("LF", "Light field"))
    assert not ask("Build my LF?")


def test_withdraw_during_generation_then_retry(harness):
    from ada.providers import Completion

    h = harness
    cid, sid = start(h)
    c = h["client"]
    item = commit(h, sid, terms())["items"][0]
    url = f"/v1/conversations/{cid}/feature-prompt"
    state = c.get(url, headers=h["a"]).json()
    assert (
        c.put(
            url,
            headers=h["a"],
            json={
                "operation_id": str(uuid4()),
                "epoch": state["epoch"],
                "expected_revision": state["revision"],
            },
        ).status_code
        == 200
    )
    called = []

    def revise(messages):
        called.append(any("Kalman filter" in m["content"] for m in messages))
        commit(h, sid, action="remove", id=item["id"])
        return Completion("Was current.", "synthetic")

    h["provider"].complete = revise
    payload = dict(request_id=str(uuid4()), content="How do I tune my KF?")
    for _ in range(2):
        response = c.post(f"/v1/conversations/{cid}/messages", headers=h["a"], json=payload)
        assert response.status_code == 409, response.text
    assert called == [True] and not fetch(h, sid)["items"]
