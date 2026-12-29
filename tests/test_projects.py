"""Synthetic repositories only. Never execute paths or hooks from fixtures."""

import hashlib
import os
import zlib
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import pytest
from test_private_history import enable, note, post, private, search
from test_station import grant, request, start
from test_windows_helper import helper

NOW = datetime(2026, 6, 9, 12, tzinfo=timezone.utc)
EMAIL = "writer@example.invalid"
LINE = "2026-06-09 UTC / 7 days / Local + GitHub / 2 commits / 1 pulls / 1 pushes / partial"


def project(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "apps/desktop-voice"))
    import project_activity

    return project_activity


def test_read_scope_separate(harness):
    h = harness
    p, s, d, a = start(h)
    assert grant(h, p, d, actions=["project"])[0].status_code == 409
    h["settings"].station_projects = True
    assert grant(h, p, d, actions=["project_public"])[0].status_code == 409
    h["settings"].station_github = True
    g = grant(h, p, d, actions=["project", "project_public"])[0].json()
    ask = request(g, action="project_public", path=None)
    assert h["client"].post(
        p + "/request", headers=a, json=ask | {"query": "other"}
    ).status_code in (409, 422)
    h["settings"].station_github = False
    assert h["client"].post(p + "/request", headers=a, json=ask).status_code == 409
    assert (
        h["client"].post(p + "/request", headers=a, json=ask | {"action": "project"}).status_code
        == 200
    )


def test_only_reviewed_stable_aggregate(harness):
    h = harness
    path = private(h)
    scope = path.split("/")[3]
    stable = UUID(
        bytes=hashlib.sha256(f"ada-project-v1/{scope}/demo/2026-06-09".encode()).digest()[:16]
    )
    n = note(
        "projects",
        record_id=str(stable),
        observed_at=int(NOW.replace(hour=0).timestamp() * 1000),
        title="Demo",
        text=LINE,
    )
    assert post(h, path + "/notes", n).status_code == 409
    enable(h, path, "projects")
    for change in [
        dict(record_id=str(uuid4())),
        dict(text="sensitive code"),
        dict(observed_at=55),
        dict(title="../accounts"),
    ]:
        assert post(h, path + "/notes", n | change).status_code in (409, 422)
    assert post(h, path + "/notes", n).status_code == 200
    assert post(h, path + "/notes", n).status_code == 200
    assert post(h, path + "/notes", n | dict(operation_id=str(uuid4()))).status_code == 409
    assert search(h, path, "projects")[0]["text"] == LINE


def repo(root):
    base = root / ".git"
    (base / "refs/heads").mkdir(parents=True)
    (base / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    (base / "config").write_bytes(b"[core]\n\tfsmonitor = run_untrusted\n")
    (base / "hooks").mkdir()
    (base / "hooks/post-index-change").write_bytes(b"not a command")
    header = b"DIRC" + (2).to_bytes(4, "big") + bytes(4)
    (base / "index").write_bytes(header + hashlib.sha1(header).digest())

    def commit(tree, parents, author=EMAIL):
        metadata = "tree " + tree * 40 + "\n" + "".join("parent " + p + "\n" for p in parents)
        body = (
            metadata
            + f"author Test <{author}> {int(NOW.timestamp())} +0000\ncommitter ignored\n\nPrivate canary"
        ).encode()
        raw = b"commit " + str(len(body)).encode() + b"\0" + body
        sha = hashlib.sha1(raw).hexdigest()
        path = base / "objects" / sha[:2] / sha[2:]
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(zlib.compress(raw))
        return sha

    bot = commit("d", [], "bot@example.invalid")
    key = commit("a", [bot])
    again = commit("a", [key])
    tip = commit("b", [again, key])
    (base / "refs/heads/main").write_bytes(tip.encode() + b"\n")
    return key


def fake(sha):
    user = {"type": "User", "login": "author"}

    def commit(k, t):
        return {
            "sha": k,
            "author": user,
            "parents": [{}],
            "commit": {
                "tree": {"sha": t * 40},
                "author": {"date": NOW.isoformat()},
                "message": "Private canary",
            },
        }

    return dict(
        commits=[
            commit(sha, "a"),
            commit("c" * 40, "c"),
            commit("e" * 40, "a"),
            commit("f" * 40, "d") | {"author": {"login": "author", "type": "Bot"}},
        ],
        pulls=[dict(number=1, user=user, created_at=NOW.isoformat(), title="Private canary")] * 2,
        events=[
            dict(
                type="PushEvent",
                id="1",
                actor=user,
                payload={"head": sha},
                created_at=NOW.isoformat(),
            )
        ]
        * 2,
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows directory handles")
def test_real_windows_objects_and_public_pages(monkeypatch):
    mod = project(monkeypatch)
    h = helper()
    with TemporaryDirectory(dir=Path.cwd()) as root:
        path = Path(root) / "Fixture"
        path.mkdir()
        sha = repo(path)
        files = {p: p.stat().st_mtime_ns for p in path.rglob("*")}
        folder = h.Folder(str(path))
        mapping = mod.Mapping("Demo", EMAIL, "example/demo", "author")
        pages = fake(sha)
        calls = []

        def page(repo, kind):
            assert repo == "example/demo"
            calls.append(kind)
            return pages[kind]

        lines = mod.activity(folder, mapping, False, lambda: True, NOW, page)
        assert not calls and "1 commits" in lines[1]
        lines = mod.activity(folder, mapping, True, lambda: True, NOW, page)
        assert lines[1] == LINE
        assert sorted(calls) == ["commits", "events", "pulls"] and "canary" not in str(lines)
        assert files == {p: p.stat().st_mtime_ns for p in path.rglob("*")}

        def blocked(*args):
            raise OSError

        assert (
            "Local / 1 commits"
            in mod.activity(folder, mapping, True, lambda: True, NOW, blocked)[1]
        )
        (path / ".git/HEAD").write_bytes(b"ref: refs/heads/../../../Other\n")
        with pytest.raises((h.Denied, ValueError)):
            mod.activity(folder, mapping, False, lambda: True, NOW, page)
        assert len(calls) == 3


def test_mapping_and_closed_page_filter(monkeypatch):
    mod = project(monkeypatch)
    for repo_name in [
        "https://example.invalid/path",
        "x/..",
        "x/y?redirect=z",
        "a/b/c",
        "a/b#more",
    ]:
        with pytest.raises(ValueError):
            mod.Mapping("Demo", EMAIL, repo_name, "author")
    with pytest.raises(ValueError):
        mod.Mapping("Demo", "bot[bot]@example.invalid", None, None)
    with pytest.raises(ValueError):
        mod.public("example/demo", "other")


def test_bounded_github_transport_redirect_quota_and_delayed_events(monkeypatch):
    mod = project(monkeypatch)
    sent = []

    class Client:
        status = 200

        def __init__(self, host, timeout):
            assert host == "api.github.com" and timeout <= 3

        def request(self, method, path, headers):
            assert method == "GET" and "Authorization" not in headers
            sent.append(path)

        def getresponse(self):
            return self

        def getheader(self, *a):
            return "application/json"

        def read(self, n):
            assert n <= 524289
            return b"[]"

        def close(self):
            pass

    monkeypatch.setattr(mod, "HTTPSConnection", Client)
    assert mod.public("example/demo", "pulls") == []
    for code in [302, 403, 429]:
        Client.status = code
        with pytest.raises(OSError):
            mod.public("example/demo", "events")
    assert len(sent) == 4 and all(x.startswith("/repos/example/demo/") for x in sent)
    profile = mod.Mapping("Demo", EMAIL, "example/demo", "author")
    data = fake("1" * 40)
    data["events"][0]["created_at"] = "2020-01-01T00:00:00Z"
    _, _, count = mod.remote(profile, lambda _, key: data[key], lambda: True, NOW, NOW, {})
    assert count == 0
    data["pulls"] *= 30
    with pytest.raises(ValueError):
        mod.remote(profile, lambda _, key: data[key], lambda: True, NOW, NOW, {})
