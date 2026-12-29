"""Interactive owner folder. No command processor, file writes, URLs or service identity."""

import ctypes as ct
import hashlib
import importlib.util
import os
import re
import subprocess
import time
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as w
from pathlib import Path, PureWindowsPath
from typing import NamedTuple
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


def info(handle, directory, git_directory=False):
    value = Info()
    ensure(file_info(handle, ct.byref(value)))
    ensure(
        bool(value.attrs & 16) == directory
        and not value.attrs & (0x445404 if directory and git_directory else 0x445406)
    )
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
def checked(path, directory, git_directory=False):
    ensure(len(path) < 248)
    # No following redirects. Deny rename while walking and deny writers during reads.
    h = open_handle(
        path, 0x80 if directory else 0x80000000, 3 if directory else 1, None, 3, 0x02200000, None
    )
    ensure(h and h != INVALID)
    try:
        identity, size = info(h, directory, git_directory)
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

    def project_status(self, index):
        matched = changed = 0
        with self.walk(), os.scandir(str(self.root)) as entries:
            for i, entry in enumerate(entries):
                if i >= 256:
                    break
                if policy.valid_path(entry.name) and entry.name.encode() in index:
                    with self.walk(entry.name, False) as (_, _, size):
                        changed += int(size != index[entry.name.encode()])
                        matched += 1
        return changed, matched

    def git_meta(self, relative):
        # The sole exception for the hidden .git directory. No arbitrary paths,
        # config, remotes, hooks, credential helpers or object alternates.
        ensure(
            re.fullmatch(
                r"(?:HEAD|index|refs/heads/[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}|objects/[a-f0-9]{2}/[a-f0-9]{38})",
                relative,
            )
        )
        with self.walk(), ExitStack() as stack:
            root = self.root / ".git"
            _, ident, _ = stack.enter_context(checked(str(root), True, True))
            if not hasattr(self, "git_id"):
                self.git_id = ident
            ensure(self.git_id == ident)
            parts = relative.split("/")
            for i, part in enumerate(parts):
                root = root / part
                handle, identity, size = stack.enter_context(
                    checked(str(root), i != len(parts) - 1)
                )
            buffer = ct.create_string_buffer(size)
            count = w.DWORD()
            ensure(read_file(handle, buffer, size, ct.byref(count), None) and count.value == size)
            ensure(info(handle, False) == (identity, size))
            default_stream(str(root))
            return buffer.raw

    def read(self, relative):
        ensure(policy.valid_path(relative))
        return self._bounded_file(relative)

    def code(self, relative):
        ensure(
            re.fullmatch(
                r"[A-Za-z0-9_-]{1,64}[.](py|kt|java|js|ts|tsx|cpp|h|rs|go|c)", relative, re.I
            )
        )
        ensure(
            policy.segment(relative)
            and not re.search(
                r"agents|instructions|claude|cursor|auth|secrets|settings", relative, re.I
            )
        )
        return self._bounded_file(relative)

    def png(self, relative):
        ensure(
            re.fullmatch(r"[A-Za-z0-9 _-]{1,64}[.]png", relative, re.I)
            and policy.segment(relative)
            and not re.search("auth|login|account|invoice|payment|card", relative, re.I)
        )
        return self._bounded_file(relative, binary=True)

    def _bounded_file(self, relative, binary=False):
        with self.walk(relative, False) as (handle, chain, size):
            buffer = ct.create_string_buffer(size)
            count = w.DWORD()
            ensure(read_file(handle, buffer, size, ct.byref(count), None) and count.value == size)
            ensure(info(handle, False) == (chain[-1], size))
            default_stream(str(self.root / relative))
            if binary:
                return buffer.raw
            return safe_text(buffer.raw), hashlib.sha256(
                repr(chain).encode() + buffer.raw
            ).hexdigest()

    def search(self, query, content=False):
        ensure((query == "" and not content) or policy.valid_query(query))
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


class Snapshot(NamedTuple):
    action: str
    version: str
    text: str

    def __repr__(self):
        return "Snapshot(redacted)"


def calculator():
    # Use the protected OS directory only. Never resolve an alias or use PATH.
    buf = ct.create_unicode_buffer(512)
    ensure(os.name == "nt" and 0 < api.GetSystemDirectoryW(buf, len(buf)) < len(buf))
    folder = Path(buf.value)
    file = folder / "calc.exe"
    ensure(
        file.is_absolute()
        and not folder.is_junction()
        and not folder.is_symlink()
        and not file.is_symlink()
        and not file.stat().st_file_attributes & 0x400
        and 0 < file.stat().st_size <= 4194304
    )
    return file, hashlib.sha256(file.read_bytes()).hexdigest()


def inspect(area, job):
    action = job["action"]
    ensure(policy.valid_request(action, job.get("path"), job.get("query")))
    if action == "view":
        text, version = area.read(job["path"])
        return Snapshot(action, version, text)
    if action == "workspace":
        names, partial = area.search("")
        text = "\n".join(names) + ("\nPartial listing" if partial else "")
        version = hashlib.sha256(repr((area.anchors, text)).encode()).hexdigest()
        return Snapshot(action, version, text)
    if action == "calculator":
        _, version = calculator()
        ensure(version == area.pinned_app)
        return Snapshot(action, version, "")
    raise Denied()


def perform(area, job, live, show):
    ensure(live() and job["stage"] == "apply")
    snapshot = inspect(area, job)
    ensure(snapshot.version == job["version"] and live())
    show(snapshot)


def start_calculator(snapshot, live):
    exe, version = calculator()
    ensure(snapshot.action == "calculator" and version == snapshot.version and live())
    subprocess.Popen(
        [str(exe)],
        executable=str(exe),
        cwd=exe.parent,
        shell=False,
        close_fds=True,
        env={"SystemRoot": str(exe.parent.parent), "WINDIR": str(exe.parent.parent)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def process(folder, job, live):
    ensure(
        live()
        and job["stage"] == "read"
        and policy.valid_request(job["action"], job.get("path"), job.get("query"))
    )
    action = job["action"]
    if action in {"find", "search"}:
        lines, partial = folder.search(job["query"], action == "search")
    elif action in {"project", "project_public"}:
        from project_activity import activity

        lines = activity(folder, folder.mapping, action == "project_public", live)
        partial = True
    elif action == "measure":
        from station_mcp import run

        text, _ = folder.read(job["path"])
        result = run(text, live)
        lines = [f"Words · {result['words']}", f"Characters · {result['characters']}"]
        partial = False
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
        if "calculator" in actions:
            self.area.pinned_app = calculator()[1]
        self.render = None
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
                folder_label=self.area.root.name,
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

    def decide(self, card, approve):
        ensure(
            self.current()
            and time.time() * 1000 < card["expires_at"]
            and card["action"] in self.actions
        )
        result = self.owner.call(
            self.root + "decision",
            dict(
                grant_id=self.binding["grant_id"],
                operation_id=card["operation_id"],
                preview_id=card["preview_id"],
                decision="approve" if approve else "decline",
                method="tap",
                unlocked=True,
                foreground=True,
            ),
        )
        ensure(result["operation_id"] == card["operation_id"])
        return result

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
            if job["stage"] == "inspect":
                snapshot = inspect(self.area, job)
                result = dict(outcome="completed", version=snapshot.version)
            elif job["stage"] == "apply":
                ensure(
                    self.render
                    and (job["action"] == "calculator" or self.binding["private_display"])
                )

                def display(snapshot):
                    stamp = time.monotonic()
                    check = self.owner.call(
                        self.root + "check",
                        self.binding | dict(operation_id=op, version=snapshot.version),
                    )
                    ensure(check["state"] == "executing" and check["operation_id"] == op and live())
                    self.render(snapshot, lambda: live() and time.monotonic() - stamp < 3)

                perform(self.area, job, live, display)
                result = dict(outcome="completed")
            else:
                result = process(self.area, job, live)
        except Denied:
            result = dict(outcome="failed")
        except Exception:
            result = dict(outcome="unknown" if job.get("stage") == "apply" else "failed")
        if live():
            self.owner.call(
                self.root + "answer",
                self.binding | dict(operation_id=op, stage=job["stage"]) | result,
            )


class Selection:
    """Local preview only. Each refresh explicitly selects a new snapshot."""

    def __init__(self, active, clock=time.monotonic):
        self.active = active
        self.clock = clock
        self.start = clock()
        self.text = ""
        self.revision = None
        self.source = None
        self.closed = False

    def stop(self):
        self.closed = True
        self.text = ""
        self.source = self.revision = None

    def require_live(self):
        if self.closed or not self.active() or not 0 <= self.clock() - self.start < 300:
            self.stop()
            raise Denied()

    def pin(self, text, first=1):
        self.require_live()
        self.text = ""
        self.source = self.revision = None
        ensure(
            len(text) <= 4096
            and len(text.splitlines()) <= 120
            and not re.search(
                r"workspace instructions|agents[.]md|system prompt|[.]env\b|credential", text, re.I
            )
        )
        self.text = safe_text(text.encode())
        self.first = first
        self.revision = hashlib.sha256(text.encode()).hexdigest()
        self.index = 0

    def file(self, folder, name, first, last):
        self.require_live()
        data, stamp = folder.code(name)
        lines = data.splitlines()
        ensure(1 <= first <= last <= len(lines) and last - first < 120)
        self.pin("\n".join(lines[first - 1 : last]), first)
        self.source = folder, name, stamp

    def ask(self, listen=False):
        self.require_live()
        ensure(self.text)
        if self.source:
            folder, name, stamp = self.source
            try:
                ensure(folder.code(name)[1] == stamp)
            except Denied:
                self.stop()
                raise
        if listen:
            return ""
        matches = [
            self.first + i
            for i, line in enumerate(self.text.splitlines())
            if re.search(r"\b(if|for|while|return|catch|except)\b", line)
        ]
        number = matches[0] if matches else self.first
        questions = [
            "What invariant must hold at entry?",
            f"At line {number}, what did you observe instead?",
            "What is the smallest input that still reproduces it?",
            "What value would distinguish the two explanations?",
        ]
        prompt = questions[self.index % len(questions)]
        self.index += 1
        return prompt
