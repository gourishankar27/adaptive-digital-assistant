"""Neutral readable files. Client inputs cannot select arbitrary Windows paths."""

import hashlib
import os
import re
import stat
from pathlib import Path
from uuid import UUID

from ada.errors import ServiceError
from ada.host_security import HostError, acl
from ada.journal_contracts import Entry

LIMIT = 65536
HEADER = re.compile(
    r"<!-- ada-journal-v1 ([0-9a-f-]{36}) (\d{4}-\d\d-\d\d) (typed|edited|reviewed_dictation) -->\r?\n"
)
WARNING = "Readable files can be opened by other programs in your Windows account. Sync and disk encryption cannot be verified. Keep this folder local. Exports stay outside managed deletion."


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unsafe():
    raise ServiceError(409, "journal_unsafe_folder")


def check_root_acl(root):
    if os.name == "nt":
        try:
            acl(root)
        except HostError:
            unsafe()
    elif root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
        unsafe()


def plain(path):
    for p in [path, *path.parents]:
        if not os.path.lexists(p):
            continue
        s = p.lstat()
        if (
            stat.S_ISLNK(s.st_mode)
            or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            unsafe()
    return path


def safe_root(path):
    root = Path(path)
    if (
        not root.is_absolute()
        or ".." in root.parts
        or root.as_posix().startswith("//")
        or root.parent == root
    ):
        unsafe()
    if os.name == "nt":
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(str(root.anchor)) != 3:
            unsafe()
    plain(root)
    if not root.is_dir() or root.resolve(strict=True) != root:
        unsafe()
    repo = Path(__file__).resolve().parents[2]
    if root.is_relative_to(repo) or repo.is_relative_to(root):
        unsafe()
    for segment in root.parts:
        if segment.casefold().startswith(
            ("onedrive", "dropbox", "google drive", "icloud drive", "documents", "desktop")
        ):
            unsafe()
    for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(key)
        if value and root.is_relative_to(Path(value)):
            unsafe()
    check_root_acl(root)
    return root


def folder(root, owner, epoch, scope, export=False):
    return plain(
        root
        / str(UUID(owner))
        / str(int(epoch))
        / str(UUID(scope))
        / ("exports" if export else "entries")
    )


def guard(path):
    plain(path)
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or path.name != Path(path.name).name
        or ":" in path.name
    ):
        unsafe()
    return info


def read(path, limit=LIMIT):
    before = guard(path)
    with path.open("rb") as f:
        if not os.path.samestat(before, os.fstat(f.fileno())):
            unsafe()
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ServiceError(413, "journal_too_large")
    return data


def render(change):
    text = f"<!-- ada-journal-v1 {change.entry_id} {change.day} {change.label} -->\n" + change.text
    data = text.encode("utf8")
    if len(data) > LIMIT:
        raise ServiceError(413, "journal_too_large")
    return data


def parse(path):
    data = read(path)
    text = data.decode("utf8")
    match = HEADER.match(text)
    if not match or not text[match.end() :].strip():
        raise ValueError
    key, day, label = match.groups()
    return Entry(
        entry_id=key,
        filename=path.name,
        day=day,
        label=label,
        revision=digest(data),
        text=text[match.end() :],
        reviewed=False,
    )


def scan(directory, *, within_budget=None):
    by_id, duplicates, invalid = {}, set(), 0
    if not plain(directory).exists():
        return by_id, duplicates, invalid
    for path in directory.iterdir():
        if within_budget and not within_budget():
            raise ServiceError(503, "journal_scan_incomplete")
        if path.suffix.casefold() != ".md":
            continue
        try:
            entry = parse(path)
        except (ServiceError, OSError, ValueError):
            invalid += 1
            continue
        key = str(entry.entry_id)
        if key in by_id or key in duplicates:
            duplicates.add(key)
            by_id.pop(key, None)
        else:
            by_id[key] = entry
    return by_id, duplicates, invalid + len(duplicates)


def _publish(src, target):
    # Never replace a file introduced by another writer.
    if os.name == "nt":
        src.rename(target)
    else:
        os.link(src, target)
        src.unlink()


def install(target, data, expected, operation):
    """Make final file publication atomic. A checked-out prior version survives a crash."""
    directory = plain(target.parent)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    plain(directory)
    slot = str(UUID(operation))
    stage = directory / ("." + slot + ".part")
    prior = directory / ("." + slot + ".previous")
    if os.path.lexists(prior) or os.path.lexists(stage):
        raise ServiceError(409, "journal_conflict")
    made = False
    try:
        if data is not None:
            with stage.open("xb") as f:
                made = True
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        plain(target)
        if expected is not None:
            if not target.exists() or digest(read(target)) != expected:
                raise ServiceError(409, "journal_conflict")
            target.rename(prior)
            if digest(read(prior)) != expected:
                raise ServiceError(409, "journal_conflict")
        if data is not None:
            _publish(stage, target)
            made = False
        if expected is not None:
            prior.unlink()
    except FileExistsError:
        raise ServiceError(409, "journal_conflict") from None
    finally:
        if expected and prior.exists() and not os.path.lexists(target):
            _publish(prior, target)
        if made:
            stage.unlink(missing_ok=True)
