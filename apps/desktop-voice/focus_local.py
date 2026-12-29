"""Optional, in-memory category observation. No captions, text or device events."""

import ctypes as ct
from ctypes import wintypes as w
from pathlib import PureWindowsPath


def category():
    try:
        user = ct.WinDLL("user32", use_last_error=True)
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        user.GetForegroundWindow.restype = w.HWND
        window = user.GetForegroundWindow()
        pid = w.DWORD()
        if not window:
            return None
        user.GetWindowThreadProcessId.argtypes = [w.HWND, ct.POINTER(w.DWORD)]
        if not user.GetWindowThreadProcessId(window, ct.byref(pid)) or not pid.value:
            return None
        kernel.OpenProcess.restype = w.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return None
        try:
            length = w.DWORD(512)
            image = ct.create_unicode_buffer(length.value)
            kernel.QueryFullProcessImageNameW.argtypes = [
                w.HANDLE,
                w.DWORD,
                w.LPWSTR,
                ct.POINTER(w.DWORD),
            ]
            if not kernel.QueryFullProcessImageNameW(handle, 0, image, ct.byref(length)):
                return None
            if PureWindowsPath(image.value).name.casefold() in {
                "code.exe",
                "devenv.exe",
                "idea64.exe",
                "pycharm64.exe",
                "studio64.exe",
            }:
                return "development"
        finally:
            kernel.CloseHandle(w.HANDLE(handle))
    except (AttributeError, OSError, ValueError):
        return None
    return None


class Suggestion:
    def __init__(self):
        self.last = self.start = None
        self.offered = False

    def sample(self, now, consent, observe=category):
        if not consent or observe() != "development":
            self.last = self.start = None
            self.offered = False
            return False
        if self.last is None or not 0 <= now - self.last <= 12:
            self.start = now
            self.offered = False
        self.last = now
        if now - self.start >= 600 and not self.offered:
            self.offered = True
            return True
        return False
