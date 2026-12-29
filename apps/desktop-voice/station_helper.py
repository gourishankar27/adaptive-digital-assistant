"""Interactive owner folder. No command processor, file writes, URLs or service identity."""

import ctypes as ct
import hashlib
import importlib.util
import os
import re
import time
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as w
from pathlib import Path, PureWindowsPath
from uuid import UUID, uuid4


def load_policy():
    path = Path(__file__).resolve().parents[2] / "src/ada/station_policy.py"
    spec = importlib.util.spec_from_file_location("station_policy", path)
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    return policy


policy = load_policy()
LIMIT = 65536
SENSITIVE = re.compile(
    r"(?:password|passphrase|passwd|secret|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|authorization:|bearer\s|BEGIN .*KEY|://[^/\s]+:[^/\s]+@|[A-Za-z0-9+/=_-]{40,})",
    re.I,
)


class Denied(Exception):
    def __init__(self):
        super().__init__("Target unavailable")


def ensure(test):
    if not test:
        raise Denied()


def safe_text(raw):
    ensure(0 < len(raw) <= LIMIT)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        raise Denied() from None
    ensure(
        text.strip()
        and not SENSITIVE.search(text)
        and all(c.isprintable() or c in "\n\t\r" for c in text)
    )
    return text


def excerpt(text):
    """Extract leading sentences without executing or interpreting any markup."""
    lines = []
    for part in re.split(r"(?:[\r\n]+|(?<=[.!?])\s+)", text, maxsplit=16):
        part = " ".join(part.split())
        if part:
            lines.append(part[:400])
        if len(lines) == 3:
            break
    return lines


class Info(ct.Structure):
    _fields_ = [
        ("attrs", w.DWORD),
        ("creation", w.FILETIME),
        ("access", w.FILETIME),
        ("written", w.FILETIME),
        ("serial", w.DWORD),
        ("high", w.DWORD),
        ("size", w.DWORD),
        ("links", w.DWORD),
        ("upper", w.DWORD),
        ("index", w.DWORD),
    ]


class Stream(ct.Structure):
    _fields_ = [("size", ct.c_longlong), ("name", w.WCHAR * 296)]


INVALID = ct.c_void_p(-1).value
if os.name == "nt":
    api = ct.WinDLL("kernel32", use_last_error=True)

    def bind(name, result, *args):
        fn = getattr(api, name)
        fn.restype = result
        fn.argtypes = list(args)
        return fn

    open_handle = bind(
        "CreateFileW",
        w.HANDLE,
        w.LPCWSTR,
        w.DWORD,
        w.DWORD,
        ct.c_void_p,
        w.DWORD,
        w.DWORD,
        w.HANDLE,
    )
    close = bind("CloseHandle", w.BOOL, w.HANDLE)
    file_info = bind("GetFileInformationByHandle", w.BOOL, w.HANDLE, ct.POINTER(Info))
    final = bind("GetFinalPathNameByHandleW", w.DWORD, w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD)
    first = bind("FindFirstStreamW", w.HANDLE, w.LPCWSTR, w.DWORD, ct.POINTER(Stream), w.DWORD)
    more = bind("FindNextStreamW", w.BOOL, w.HANDLE, ct.POINTER(Stream))
    close_find = bind("FindClose", w.BOOL, w.HANDLE)
    read_file = bind(
        "ReadFile", w.BOOL, w.HANDLE, ct.c_void_p, w.DWORD, ct.POINTER(w.DWORD), ct.c_void_p
    )
    drive_type = bind("GetDriveTypeW", w.UINT, w.LPCWSTR)
    volume = bind(
        "GetVolumeInformationW",
        w.BOOL,
        w.LPCWSTR,
        w.LPWSTR,
        w.DWORD,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        w.LPWSTR,
        w.DWORD,
    )


def default_stream(path):
    stream = Stream()
    h = first(path, 0, ct.byref(stream), 0)
    ensure(h and h != INVALID)
    try:
        ensure(stream.name == "::$DATA")
        ensure(not more(h, ct.byref(stream)) and ct.get_last_error() == 38)
    finally:
        close_find(h)


def info(handle, directory):
    value = Info()
    ensure(file_info(handle, ct.byref(value)))
    ensure(bool(value.attrs & 16) == directory and not value.attrs & 0x445406)
    if not directory:
        ensure(value.links == 1 and not value.high and 0 < value.size <= LIMIT)
    return (
        value.serial,
        value.upper,
        value.index,
        value.creation.dwHighDateTime,
        value.creation.dwLowDateTime,
    ), value.size


@contextmanager
def checked(path, directory):
    ensure(len(path) < 248)
    # No following redirects. Deny rename while walking and deny writers during reads.
    h = open_handle(
        path, 0x80 if directory else 0x80000000, 3 if directory else 1, None, 3, 0x02200000, None
    )
    ensure(h and h != INVALID)
    try:
        identity, size = info(h, directory)
        name = ct.create_unicode_buffer(1024)
        ensure(0 < final(h, name, len(name), 0) < len(name) and name.value == "\\\\?\\" + path)
        if not directory:
            default_stream(path)
        yield h, identity, size
    finally:
        close(h)


class Folder:
    def __init__(self, root):
        ensure(os.name == "nt" and re.fullmatch(r"[A-Z]:\\[^/:\x00]+", root))
        path = PureWindowsPath(root)
        ensure(
            str(path) == root
            and len(path.parts) >= 3
            and all(policy.segment(x) for x in path.parts[1:])
        )
        ensure(drive_type(path.anchor) == 3)
        system = ct.create_unicode_buffer(32)
        ensure(
            volume(path.anchor, None, 0, None, None, None, system, len(system))
            and system.value == "NTFS"
        )
        self.root = path
        self.anchors = None
        with self.walk() as (_, chain, _):
            self.anchors = chain

    @contextmanager
    def walk(self, relative="", directory=True):
        try:
            with ExitStack() as stack:
                parent = PureWindowsPath(self.root.anchor)
                chain = []
                parts = list(self.root.parts[1:]) + (relative.split("/") if relative else [])
                for i, part in enumerate(parts):
                    ensure(policy.segment(part))
                    parent = parent / part
                    handle, identity, size = stack.enter_context(
                        checked(str(parent), i < len(parts) - 1 or directory)
                    )
                    chain.append(identity)
                    if self.anchors and i < len(self.anchors):
                        ensure(identity == self.anchors[i])
                yield handle, chain, size
        except (OSError, ValueError):
            raise Denied() from None

    def read(self, relative):
        ensure(policy.valid_path(relative))
        with self.walk(relative, False) as (handle, chain, size):
            buffer = ct.create_string_buffer(size)
            count = w.DWORD()
            ensure(read_file(handle, buffer, size, ct.byref(count), None) and count.value == size)
            ensure(info(handle, False) == (chain[-1], size))
            default_stream(str(self.root / relative))
            return safe_text(buffer.raw), hashlib.sha256(
                repr(chain).encode() + buffer.raw
            ).hexdigest()

    def search(self, query, content=False):
        ensure(policy.valid_query(query))
        todo = [""]
        remaining = 256
        results = []
        partial = False
        while todo:
            prefix = todo.pop()
            try:
                with self.walk(prefix), os.scandir(str(self.root / prefix)) as entries:
                    for entry in entries:
                        remaining -= 1
                        if remaining < 0 or len(results) >= 12:
                            return sorted(results), True
                        if not policy.segment(entry.name):
                            continue
                        name = prefix + "/" + entry.name if prefix else entry.name
                        if entry.is_dir(follow_symlinks=False):
                            if name.count("/") < 7:
                                todo.append(name)
                            else:
                                partial = True
                        elif policy.valid_path(name) and (
                            content or query.casefold() in entry.name.casefold()
                        ):
                            try:
                                text, _ = self.read(name)
                            except Denied:
                                partial = True
                                continue
                            if not content or query.casefold() in text.casefold():
                                results.append(name)
            except (OSError, Denied):
                if not prefix:
                    raise Denied() from None
                partial = True
        return sorted(results), partial


def process(folder, job, live):
    ensure(
        live()
        and job["stage"] == "read"
        and policy.valid_request(job["action"], job.get("path"), job.get("query"))
    )
    action = job["action"]
    if action in {"find", "search"}:
        lines, partial = folder.search(job["query"], action == "search")
    elif action == "summary":
        text, _ = folder.read(job["path"])
        lines = excerpt(text)
        partial = len(" ".join(lines)) < len(text.strip())
    else:
        raise Denied()
    ensure(live())
    return dict(outcome="completed", lines=lines, partial=partial)


class Local:
    def __init__(self, owner, root, actions, private_display):
        ensure(owner.caps.get("station_protocol") == "ada-station-v1" and owner.scope)
        self.area = Folder(root)
        self.scope = owner.scope
        self.owner = owner
        self.session = owner.generation
        self.root = owner.path("station/")
        self.actions = frozenset(actions)
        self.binding = dict(helper_id=str(uuid4()), private_display=private_display)
        self.closed = False
        self.expires = 0

    def open(self):
        g = self.owner.call(
            self.root + "grant",
            self.binding
            | dict(
                operation_id=str(uuid4()),
                expected_epoch=self.owner.epoch,
                actions=sorted(self.actions),
                review="confirm",
            ),
        )
        ensure(
            g["scope_id"] == self.scope
            and g["epoch"] == self.owner.epoch
            and set(g["actions"]) == self.actions
        )
        self.binding.update(grant_id=str(UUID(g["grant_id"])))
        self.expires = g["expires_at"]
        return g

    def current(self):
        return (
            not self.closed
            and not self.owner.locked
            and self.scope == self.owner.scope
            and self.owner.unlocked()
            and self.session == self.owner.generation
            and time.time() * 1000 < self.expires
        )

    def submit(self, action, target=""):
        ensure(self.current() and action in self.actions)
        key = str(uuid4())
        params = dict(
            operation_id=key,
            expected_epoch=self.owner.epoch,
            grant_id=self.binding["grant_id"],
            action=action,
        )
        if action in ("find", "search"):
            params["query"] = target
        elif action in ("summary", "view", "measure"):
            params["path"] = target
        else:
            ensure(not target)
        ensure(policy.valid_request(action, params.get("path"), params.get("query")))
        response = self.owner.call(self.root + "request", params)
        ensure(response["operation_id"] == key and response["scope_id"] == self.scope)
        return key

    def status(self, op, cancel=False):
        base = self.root + "operations/" + str(UUID(op))
        report = self.owner.call(base + "/dismiss", {}) if cancel else self.owner.call(base)
        ensure(report["scope_id"] == self.scope and report["operation_id"] == op)
        return report

    def revoke(self):
        self.closed = True
        if "grant_id" in self.binding and self.owner.scope == self.scope:
            self.owner.call(
                self.root + "revoke",
                dict(operation_id=str(uuid4()), grant_id=self.binding["grant_id"]),
            )

    def tick(self, active):
        if not active() or not self.current():
            return
        reply = self.owner.call(self.root + "next", self.binding)
        job = reply.get("job")
        if not job:
            return

        def live():
            return active() and self.current() and time.time() * 1000 < job["expires_at"]

        op = str(UUID(job["operation_id"]))
        try:
            ensure(live() and job["action"] in self.actions)
            result = process(self.area, job, live)
        except Exception:
            result = dict(outcome="failed")
        if live():
            self.owner.call(
                self.root + "answer",
                self.binding | dict(operation_id=op, stage=job["stage"]) | result,
            )
