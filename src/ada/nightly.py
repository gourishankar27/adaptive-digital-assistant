"""Verified nightly generations. Only this installation's sealed inventory owns rotation."""

import base64
import json
import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from ada.host_security import (
    Singleton,
    acl,
    atomic_json,
    no_redirect,
    protect,
    timestamp,
    unprotect,
)
from ada.managed_backup import file_hash
from ada.operations import RecoveryError

PURPOSE = b"ADA protected rotation inventory v1"
HOUR = 3600000
When = Annotated[int, Field(ge=0, le=253402300799999)]


class State(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    attempted_at: When | None = None
    completed_at: When | None = None
    verified_at: When | None = None
    copied_at: When | None = None
    rehearsed_at: When | None = None
    code: Literal[
        "missing",
        "due",
        "running",
        "verified",
        "snapshot_failed",
        "verification_failed",
        "copy_failed",
        "rehearsal_failed",
        "rotation_failed",
        "stale",
        "unknown",
    ] = "missing"
    generations: int = Field(ge=0, default=0)


def check(ok):
    if not ok:
        raise RecoveryError("nightly_verification_failed")


def directory(path):
    path = Path(path)
    check(
        path.is_absolute()
        and not path.drive.startswith("//")
        and not path.drive.startswith(chr(92) * 2)
    )
    check(".." not in path.parts and path.is_dir() and no_redirect(path) == path)
    st = path.stat()
    check(st.st_ino)
    return [path.as_posix(), st.st_dev, st.st_ino]


def single(path):
    no_redirect(path)
    check(path.is_file() and path.stat().st_nlink == 1)
    return path


def read(path, limit):
    check(single(path).stat().st_size <= limit)
    return path.read_bytes()


def status(root, *, at=None):
    path = no_redirect(Path(root) / "backup-state.json")
    if not path.exists():
        return State()
    state = State.model_validate_json(read(path, 4096))
    now = timestamp() if at is None else at
    check(
        all(not k.endswith("_at") or v is None or v <= now for k, v in state.model_dump().items())
    )
    if state.code == "verified" and (not state.verified_at or now - state.verified_at > 24 * HOUR):
        state.code = "stale"
    return state


def inventory(root, bound):
    path = no_redirect(root / "nightly-index.json")
    if not path.exists():
        return dict(local=bound, second=None, entries=[])
    protected = base64.b64decode(json.loads(read(path, 8 * 1024 * 1024))["sealed"], validate=True)
    index = json.loads(unprotect(protected, purpose=PURPOSE))
    check(index["local"] == bound and isinstance(index["entries"], list))
    return index


def save(root, index):
    check(directory(root) == index["local"])
    raw = protect(json.dumps(index).encode(), purpose=PURPOSE)
    atomic_json(
        no_redirect(root / "nightly-index.json"), dict(sealed=base64.b64encode(raw).decode())
    )


def companion(path):
    return path.with_suffix(".ledger.adaenc")


def pair(root, name):
    check(re.fullmatch(r"[0-9]{8}T[0-9]{6}-[0-9a-f]{16}\.adaenc", name))
    path = root / name
    return path, companion(path)


def digests(paths):
    return [file_hash(single(p)) for p in paths]


def keep(entries):
    daily = {}
    weeks = {}
    for entry in reversed(entries):
        d = datetime.fromtimestamp(entry["at"] / 1000, UTC).date()
        daily.setdefault(d, entry["name"])
        weeks.setdefault(d.isocalendar()[:2], entry["name"])
    return set(list(daily.values())[:7] + list(weeks.values())[:4])


def replicate(source, target, sha):
    if target.exists():
        check(file_hash(single(target)) == sha)
        return
    temp = no_redirect(target.with_name(uuid4().hex + ".incomplete"))
    with single(source).open("rb") as src, temp.open("xb") as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)
        dst.flush()
        os.fsync(dst.fileno())
    check(file_hash(single(temp)) == sha and not target.exists())
    # Windows rename refuses an existing destination.
    temp.rename(target)


def rotate_sets(root, mirror, index):
    entries = index["entries"]
    wanted = keep(entries)
    check(entries[-1]["name"] in wanted)
    roots = [(root, index["local"])]
    if index["second"]:
        check(mirror)
        roots.append((mirror, index["second"]))
    retired = []
    for folder, pin in roots:
        check(directory(folder) == pin)
        for item in entries:
            paths = pair(folder, item["name"])
            check(digests(paths) == item["hash"])
            if item["name"] not in wanted:
                retired.extend(
                    (folder, pin, path, sha) for path, sha in zip(paths, item["hash"], strict=True)
                )
    if not retired:
        return
    # Only rename validated members until the smaller inventory is durable. Roll
    # back a sharing violation. An interrupted quarantine is preserved for review.
    held = []
    try:
        for folder, pin, path, sha in retired:
            check(directory(folder) == pin and file_hash(single(path)) == sha)
            pending = path.with_suffix(".retiring")
            check(not pending.exists())
            path.rename(pending)
            held.append((folder, pin, path, pending, sha))
        index["entries"] = [i for i in entries if i["name"] in wanted]
        save(root, index)
    except Exception:
        index["entries"] = entries
        for folder, pin, path, pending, sha in reversed(held):
            if directory(folder) == pin and not path.exists() and file_hash(single(pending)) == sha:
                pending.rename(path)
        raise
    for folder, pin, path, pending, sha in held:
        check(directory(folder) == pin and file_hash(single(pending)) == sha)
        pending.unlink()


def run(root, *, create, verify, drill, mirror=None, rotate=False, now=timestamp, dry_run=False):
    root = Path(root)
    bound = directory(root)
    acl(root)
    if dry_run:
        report = status(root, at=now())
        if not report.verified_at or now() - report.verified_at >= 20 * HOUR:
            report.code = "due"
        return report
    with Singleton(no_redirect(root / "backup.lock")):
        report = status(root, at=now())

        def record(code):
            check(directory(root) == bound)
            report.code = code
            atomic_json(no_redirect(root / "backup-state.json"), report.model_dump())
            return report

        stage = "verification_failed"
        try:
            index = inventory(root, bound)
            items = index["entries"]
            check(len({item["name"] for item in items}) == len(items))
            for item in items:
                check(digests(pair(root, item["name"])) == item["hash"])
            due = not items or not report.verified_at or now() - report.verified_at >= 20 * HOUR
            if not due and report.code == "verified" and bool(mirror) == bool(index["second"]):
                if mirror:
                    stage = "copy_failed"
                    check(directory(mirror) == index["second"])
                    check(digests(pair(mirror, items[-1]["name"])) == items[-1]["hash"])
                return report
            if due:
                report.attempted_at = now()
                record("running")
                stage = "snapshot_failed"
                created = Path(create())
                report.completed_at = now()
                record("running")
                stage = "verification_failed"
                paths = pair(root, created.name)
                check(created == paths[0] and created.name not in {item["name"] for item in items})
                hashes = digests(paths)
                verify(created)
                check(digests(paths) == hashes)
                items.append(dict(name=created.name, at=now(), hash=hashes))
                save(root, index)
                report.generations = len(items)
                report.verified_at = now()
                record("running")
            latest = pair(root, items[-1]["name"])[0]
            if not due:
                verify(latest)
            if mirror or index["second"]:
                stage = "copy_failed"
                check(mirror)
                pin = directory(mirror)
                check(root != mirror and root not in mirror.parents and mirror not in root.parents)
                check(pin[1:] != bound[1:] and (not index["second"] or pin == index["second"]))
                acl(mirror)
                if not index["second"]:
                    index["second"] = pin
                    save(root, index)
                for item in items:
                    check(directory(mirror) == pin)
                    if not item.get("reserved"):
                        check(not any(p.exists() for p in pair(mirror, item["name"])))
                        item["reserved"] = True
                        save(root, index)
                    for src, dst, sha in zip(
                        pair(root, item["name"]),
                        pair(mirror, item["name"]),
                        item["hash"],
                        strict=True,
                    ):
                        replicate(src, dst, sha)
                verify(mirror / latest.name)
                report.copied_at = now()
                record("running")
            if not report.rehearsed_at or now() - report.rehearsed_at >= 168 * HOUR:
                stage = "rehearsal_failed"
                drill(latest)
                report.rehearsed_at = now()
                record("running")
            if rotate:
                stage = "rotation_failed"
                rotate_sets(root, mirror, index)
                report.generations = len(index["entries"])
            return record("verified")
        except Exception:
            return record(stage)
