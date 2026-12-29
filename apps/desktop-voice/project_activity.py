"""A closed, read-only project sample. Operates on metadata, never a shell."""

import hashlib
import json
import re
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.client import HTTPException, HTTPSConnection


def check(value):
    if not value:
        raise ValueError("Project unavailable")


def repository(slug):
    return bool(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", slug)
    )


@dataclass(frozen=True, repr=False)
class Mapping:
    alias: str
    email: str
    repo: str | None
    login: str | None

    def __post_init__(self):
        check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}", self.alias))
        check(re.fullmatch(r"[a-zA-Z0-9+_.-]{1,96}@[a-zA-Z0-9.-]{1,128}", self.email))
        if self.repo is not None or self.login is not None:
            check(
                self.repo
                and self.login
                and repository(self.repo)
                and re.fullmatch(r"[a-zA-Z0-9-]{1,39}", self.login)
            )


def public(repo, kind):
    check(repository(repo) and kind in ("pulls", "commits", "events"))
    params = "?per_page=30&page=1" + ("&state=all" if kind == "pulls" else "")
    conn = HTTPSConnection("api.github.com", timeout=3)
    try:
        conn.request(
            "GET",
            f"/repos/{repo}/{kind}{params}",
            headers={
                "X-GitHub-Api-Version": "2026-03-10",
                "Accept": "application/vnd.github+json",
                "User-Agent": "ADA-readonly-project",
            },
        )
        r = conn.getresponse()
        if r.status != 200:
            raise OSError
        check(r.getheader("Content-Type", "").split(";")[0] == "application/json")
        data = r.read(524289)
        check(len(data) <= 524288)
        return json.loads(data)
    finally:
        conn.close()


def sha(key):
    check(re.fullmatch("[a-f0-9]{40}", key))
    return key


def index_status(folder):
    index = folder.git_meta("index")
    check(
        index[:8] == b"DIRC\0\0\0\2"
        and len(index) >= 32
        and hashlib.sha1(index[:-20]).digest() == index[-20:]
    )
    count = int.from_bytes(index[8:12], "big")
    check(count <= 512)
    # Only compare size of approved text files. Never read paths obtained from
    # an index. Compare metadata from a separate, bounded root enumeration.
    sizes = {}
    offset = 12
    for _ in range(count):
        check(offset + 62 < len(index) - 20)
        length = int.from_bytes(index[offset + 60 : offset + 62], "big")
        check(length < 4095)
        end = offset + 62 + length
        check(end < len(index) - 20 and index[end] == 0)
        name = index[offset + 62 : end]
        sizes[name] = int.from_bytes(index[offset + 36 : offset + 40], "big")
        offset += ((62 + length + 8) // 8) * 8
    return sizes


def commits(folder, profile, live, begin, now):
    head = folder.git_meta("HEAD")
    binding = head.strip().decode("ascii")
    ref = binding[5:] if binding.startswith("ref: ") else None
    if ref:
        check(re.fullmatch("refs/heads/[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}", ref))
    tip = sha(folder.git_meta(ref).strip().decode("ascii") if ref else binding)
    pending = [tip]
    visited = set()
    sample = {}
    while pending and len(visited) < 128:
        check(live())
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        raw = folder.git_meta(f"objects/{key[:2]}/{key[2:]}")
        z = zlib.decompressobj()
        plain = z.decompress(raw, 131072)
        check(z.eof and not z.unused_data and hashlib.sha1(plain).hexdigest() == key)
        prefix, body = plain.split(b"\0", 1)
        check(prefix == b"commit " + str(len(body)).encode())
        headers = body.split(b"\n\n", 1)[0].splitlines()
        tree = sha(headers[0].removeprefix(b"tree ").decode("ascii"))
        parents = [sha(x[7:].decode("ascii")) for x in headers if x.startswith(b"parent ")]
        check(len(parents) <= 8)
        pending.extend(parents)
        authors = [x for x in headers if x.startswith(b"author ")]
        check(len(authors) == 1 and len(authors[0]) < 512)
        match = re.fullmatch(rb"author [^<>]+ <([^<>]+)> ([0-9]{1,11}) [+-][0-9]{4}", authors[0])
        check(match)
        if len(parents) > 1 or match[1].lower() != profile.email.lower().encode():
            continue
        when = int(match[2])
        if begin.timestamp() <= when <= now.timestamp():
            sample[key] = (tree, when)
    check(
        folder.git_meta("HEAD") == head
        and (not ref or folder.git_meta(ref).strip() == tip.encode())
    )
    return sample


def remote(profile, fetch, live, begin, now, local):
    seen = dict(local)

    def page(kind):
        check(live())
        rows = fetch(profile.repo, kind)
        check(isinstance(rows, list) and len(rows) <= 30)
        return rows

    def person(v):
        return (
            isinstance(v, dict)
            and v.get("type") == "User"
            and v["login"].casefold() == profile.login.casefold()
        )

    def date(x):
        result = datetime.fromisoformat(x)
        check(result.tzinfo is not None)
        return result

    for item in page("commits"):
        if (
            not person(item.get("author"))
            or not isinstance(item["parents"], list)
            or len(item["parents"]) > 1
        ):
            continue
        when = date(item["commit"]["author"]["date"])
        if begin <= when <= now:
            key = sha(item["sha"])
            match = sha(item["commit"]["tree"]["sha"]), int(when.timestamp())
            check(key not in seen or seen[key] == match)
            seen[key] = match
    pulls = set()
    for row in page("pulls"):
        if person(row["user"]) and begin <= date(row["created_at"]) <= now:
            check(type(row["number"]) is int and row["number"] > 0)
            pulls.add(row["number"])
    events = set()
    for row in page("events"):
        user = row.get("actor", {})
        if (
            row["type"] == "PushEvent"
            and user.get("type", "User") == "User"
            and user["login"].casefold() == profile.login.casefold()
            and row["payload"].get("head") in seen
            and begin <= date(row["created_at"]) <= now
        ):
            check(str(row["id"]).isdigit())
            events.add(row["id"])
    return seen, len(pulls), len(events)


def activity(folder, profile, include, live, now=None, fetch=public):
    now = now or datetime.now(timezone.utc)
    begin = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)
    check(live())
    index = index_status(folder)
    changed, matched = folder.project_status(index)
    local = commits(folder, profile, live, begin, now)
    source = "Local"
    pulls = pushes = 0
    status = f"Index sample · {len(index)} tracked, {matched} approved text sizes checked, {changed} different. File changes can be missed."
    if include:
        check(profile.repo and profile.login)
        try:
            local, pulls, pushes = remote(profile, fetch, live, begin, now, local)
            source += " + GitHub"
        except (
            ValueError,
            OSError,
            TypeError,
            KeyError,
            HTTPException,
            AttributeError,
            RecursionError,
        ):
            status += " GitHub unavailable. Local results only."
    unique = len(set(local.values()))
    check(live())
    return [
        profile.alias,
        f"{now.date()} UTC / 7 days / {source} / {unique} commits / {pulls} pulls / {pushes} pushes / partial",
        status,
        "Limited sample. Pulls and matching pushes are separate. No remote counts on local-only reads. Quiet time can include other work.",
    ]
