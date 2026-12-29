"""Windows x64 adapters. No access at import time and no browser or shell automation."""

import ctypes as ct
import hashlib
import ipaddress
import json
import subprocess
import time
from ctypes import wintypes as win
from pathlib import Path

PTR = ct.c_void_p
DWORD = win.DWORD
STRING = ct.c_wchar_p


class Credential(ct.Structure):
    _fields_ = [
        ("flags", DWORD),
        ("kind", DWORD),
        ("target", STRING),
        ("comment", STRING),
        ("stamp", win.FILETIME),
        ("size", DWORD),
        ("blob", PTR),
        ("persist", DWORD),
        ("count", DWORD),
        ("attrs", PTR),
        ("alias", STRING),
        ("username", STRING),
    ]


class Credentials:
    def __init__(self, server):
        self.name = "ADA.validation.owner." + hashlib.sha256(server.encode()).hexdigest()
        self.api = ct.WinDLL("advapi32", use_last_error=True)

    def get(self):
        ref = ct.POINTER(Credential)()
        if not self.api.CredReadW(self.name, 1, 0, ct.byref(ref)):
            if ct.get_last_error() == 1168:
                return None
            raise OSError("Credential unavailable")
        try:
            if ref.contents.size > 2560:
                raise ValueError("Unexpected stored data")
            return ct.string_at(ref.contents.blob, ref.contents.size).decode("utf8")
        finally:
            self.api.CredFree(ref)

    def put(self, value):
        if value is None:
            if not self.api.CredDeleteW(self.name, 1, 0) and ct.get_last_error() != 1168:
                raise OSError("Could not clear credential")
            return
        data = value.encode()
        if not 0 < len(data) <= 2560:
            raise ValueError("Credential too large")
        blob = ct.create_string_buffer(data)
        row = Credential(
            kind=1,
            target=self.name,
            size=len(data),
            blob=ct.cast(blob, PTR),
            persist=2,
            username="ADA",
        )
        try:
            if not self.api.CredWriteW(ct.byref(row), 0):
                raise OSError("Could not save credential")
        finally:
            ct.memset(blob, 0, len(blob))


def unlocked():
    api = ct.windll.user32
    api.OpenInputDesktop.restype = PTR
    handle = api.OpenInputDesktop(0, False, 0x0001)
    if not handle:
        return False
    try:
        buf = ct.create_unicode_buffer(256)
        size = DWORD()
        return (
            bool(api.GetUserObjectInformationW(PTR(handle), 2, buf, ct.sizeof(buf), ct.byref(size)))
            and buf.value.lower() == "default"
        )
    finally:
        api.CloseDesktop(PTR(handle))


class Icon(ct.Structure):
    _fields_ = [
        ("size", DWORD),
        ("window", PTR),
        ("ident", DWORD),
        ("flags", DWORD),
        ("message", DWORD),
        ("icon", PTR),
        ("tip", ct.c_wchar * 128),
        ("state", DWORD),
        ("mask", DWORD),
        ("info", ct.c_wchar * 256),
        ("timeout", DWORD),
        ("title", ct.c_wchar * 64),
        ("infoflags", DWORD),
        ("guid", ct.c_byte * 16),
        ("balloon", PTR),
    ]


def local_tailnet():
    """Offer only our own HTTPS origin when Serve routes it to the ADA loopback proxy."""
    exe = Path("C:/Program Files/Tailscale/tailscale.exe")

    def query(*args):
        return json.loads(
            subprocess.run(
                [str(exe), *args, "--json"],
                check=True,
                capture_output=True,
                timeout=4,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ).stdout
        )

    try:
        server = query("status")["Self"]
        if not server["Online"]:
            return None
        dns = server["DNSName"].rstrip(".").lower()
        serving = query("serve", "status")
        target = serving["Web"][dns + ":443"]["Handlers"]["/"]["Proxy"]
        if (
            not dns.endswith(".ts.net")
            or target != "http://127.0.0.1:18764"
            or any((serving.get("AllowFunnel") or {}).values())
        ):
            return None
        ips = [ipaddress.ip_address(addr) for addr in server["TailscaleIPs"]]
        address = next((addr for addr in ips if addr.version == 6 and addr.is_private), None)
        return "https://" + dns, str(address) if address else None
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError, AttributeError):
        return None


class Instance:
    """A second launch can request Open. It carries no identity or commands."""

    def __enter__(self):
        self.api = ct.WinDLL("kernel32", use_last_error=True)
        self.api.CreateEventW.restype = PTR
        self.api.CreateEventW.argtypes = [PTR, win.BOOL, win.BOOL, STRING]
        ct.set_last_error(0)
        self.handle = PTR(
            self.api.CreateEventW(None, False, False, r"Local\ADA.OwnerWindow.Activate.v1")
        )
        self.primary = ct.get_last_error() != 183  # ERROR_ALREADY_EXISTS
        if not self.handle:
            raise OSError("Desktop activation unavailable")
        if not self.primary:
            self.api.SetEvent(self.handle)
        return self

    def requested(self):
        return self.api.WaitForSingleObject(self.handle, 0) == 0

    def __exit__(self, *_):
        self.api.CloseHandle(self.handle)


class Tray:
    def __init__(self, root, events):
        self.api = api = ct.windll.user32
        api.GetParent.restype = api.LoadIconW.restype = api.SetWindowLongPtrW.restype = PTR
        api.CallWindowProcW.restype = ct.c_ssize_t
        root.update_idletasks()
        self.hwnd = PTR(api.GetParent(PTR(root.winfo_id())))
        if not self.hwnd or not api.SetWindowDisplayAffinity(self.hwnd, 0x11):
            raise OSError("Protected desktop is unavailable")
        prototype = ct.WINFUNCTYPE(ct.c_ssize_t, PTR, win.UINT, ct.c_size_t, ct.c_ssize_t)

        taskbar = api.RegisterWindowMessageW("TaskbarCreated")

        def receive(hwnd, msg, w, result):
            if taskbar and msg == taskbar:
                events.put("restore-tray")
                return 0
            if msg == 0x8052:
                if result == 0x202:
                    events.put("open")
                if result == 0x205:
                    events.put("menu")
                return 0
            if msg == 0x02B1 and w in (2, 4, 7):
                events.put("lock")
            return api.CallWindowProcW(
                PTR(self.old), PTR(hwnd), msg, ct.c_size_t(w), ct.c_ssize_t(result)
            )

        self.proc = prototype(receive)
        self.old = api.SetWindowLongPtrW(self.hwnd, -4, self.proc)
        if not self.old:
            raise OSError("Window not available")
        self.registered = ct.windll.wtsapi32.WTSRegisterSessionNotification(self.hwnd, 0)
        api.SendMessageW.restype = PTR
        small = api.SendMessageW(self.hwnd, 0x007F, 0, 0)  # WM_GETICON, ICON_SMALL
        self.icon = Icon(
            size=ct.sizeof(Icon),
            window=self.hwnd,
            ident=1,
            flags=7,
            message=0x8052,
            icon=small or api.LoadIconW(None, PTR(32512)),
            tip="ADA · paused",
        )
        if not self.notify(0):
            self.close()
            raise OSError("Tray not available")

    def notify(self, which):
        return ct.windll.shell32.Shell_NotifyIconW(which, ct.byref(self.icon))

    def restore(self):
        if not self.notify(0):
            self.notify(1)

    def label(self, text):
        self.icon.tip = "ADA · " + text[:110]
        if not self.notify(1):
            self.restore()

    def close(self):
        self.notify(2)
        if self.registered:
            ct.windll.wtsapi32.WTSUnRegisterSessionNotification(self.hwnd)
        self.api.SetWindowLongPtrW(self.hwnd, -4, PTR(self.old))


class WaveFormat(ct.Structure):
    _pack_ = 2
    _fields_ = [
        ("format", win.WORD),
        ("channels", win.WORD),
        ("hz", DWORD),
        ("rate", DWORD),
        ("align", win.WORD),
        ("bits", win.WORD),
        ("extra", win.WORD),
    ]


class Header(ct.Structure):
    _fields_ = [
        ("buffer", PTR),
        ("size", DWORD),
        ("used", DWORD),
        ("user", PTR),
        ("flags", DWORD),
        ("loops", DWORD),
        ("next", PTR),
        ("reserved", PTR),
    ]


def microphone(active):
    """Short native PCM buffers. Stop on device loss or an inactive session."""
    api = ct.windll.winmm
    handle = PTR()
    fmt = WaveFormat(1, 1, 16000, 32000, 2, 16, 0)

    def ok(code):
        if code:
            raise OSError("Microphone unavailable")

    ok(api.waveInOpen(ct.byref(handle), -1, ct.byref(fmt), 0, 0, 0))
    buffers = []
    try:
        for _ in range(8):
            pcm = ct.create_string_buffer(640)
            row = Header(buffer=ct.cast(pcm, PTR), size=640)
            ok(api.waveInPrepareHeader(handle, ct.byref(row), ct.sizeof(row)))
            buffers.append((pcm, row))
            ok(api.waveInAddBuffer(handle, ct.byref(row), ct.sizeof(row)))
        ok(api.waveInStart(handle))
        index = 0
        while active() and unlocked():
            pcm, row = buffers[index]
            until = time.monotonic() + 2
            while not row.flags & 1:
                if not active() or not unlocked():
                    return
                if time.monotonic() > until:
                    raise TimeoutError()
                time.sleep(0.008)
            if row.used != 640:
                raise OSError("Audio interrupted")
            yield pcm.raw
            ct.memset(pcm, 0, 640)
            ok(api.waveInAddBuffer(handle, ct.byref(row), ct.sizeof(row)))
            index = (index + 1) % len(buffers)
    finally:
        api.waveInReset(handle)
        for pcm, row in buffers:
            api.waveInUnprepareHeader(handle, ct.byref(row), ct.sizeof(row))
            ct.memset(pcm, 0, len(pcm))
        api.waveInClose(handle)
