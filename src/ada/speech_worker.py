"""One job per child. No shell, command-line payload, inherited secrets or transcript logging."""

import json
import os
import subprocess
import threading
import time
from pathlib import Path

from ada import speech_native


def _job(child):
    """Apply a per-process memory ceiling on Windows before loading any native weights."""
    import ctypes
    import sys

    if sys.platform == "win32":
        from ctypes import wintypes as w

        class Limits(ctypes.Structure):
            _fields_ = [
                ("time", ctypes.c_longlong * 2),
                ("flags", w.DWORD),
                ("min", ctypes.c_size_t),
                ("max", ctypes.c_size_t),
                ("active", w.DWORD),
                ("affinity", ctypes.c_size_t),
                ("priority", w.DWORD),
                ("scheduling", w.DWORD),
                ("io", ctypes.c_ulonglong * 6),
                ("memory", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 3),
            ]

        win = ctypes.WinDLL("kernel32", use_last_error=True)
        win.CreateJobObjectW.restype = w.HANDLE
        handle = w.HANDLE(win.CreateJobObjectW(None, None))
        limits = Limits(flags=0x100 | 0x8 | 0x2000, active=2, memory=1536 * 1024 * 1024)
        if (
            not handle
            or not win.SetInformationJobObject(
                handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
            )
            or not win.AssignProcessToJobObject(handle, w.HANDLE(child._handle))
        ):
            if handle:
                win.CloseHandle(handle)
            raise OSError("worker resource policy")
        return lambda: win.CloseHandle(handle)
    return lambda: None


def supervise(command, payload, stop, *, timeout, limit):
    child = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env={
            k: v
            for k, v in os.environ.items()
            if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP"}
        },
    )
    try:
        release = _job(child)
    except OSError:
        child.kill()
        child.communicate()
        raise RuntimeError("worker unavailable") from None
    response = bytearray()
    done = threading.Event()

    def exchange():
        try:
            with child.stdin as sink:
                sink.write(payload)
            with child.stdout as src:
                response.extend(src.read(limit + 1))
        except (ValueError, OSError):
            pass
        finally:
            done.set()

    thread = threading.Thread(target=exchange, daemon=True)
    deadline = time.monotonic() + timeout
    thread.start()
    try:
        while not done.wait(0.04):
            if stop.is_set() or time.monotonic() >= deadline:
                raise RuntimeError("speech timeout")
        if stop.is_set() or len(response) > limit or child.wait(timeout=0.5) != 0:
            raise RuntimeError("speech unavailable")
        return json.loads(response)
    except (ValueError, subprocess.TimeoutExpired):
        raise RuntimeError("invalid speech response") from None
    finally:
        release()
        if child.poll() is None:
            child.kill()
        child.wait(timeout=2)
        thread.join(2)
        child.stdout.close()
        child.stdin.close()
        response[:] = bytes(len(response))


def invoke(settings, folder, task, meta, pcm, stop):
    executable = Path(settings.speech_python)
    root = Path(folder)
    if not executable.is_absolute() or not root.is_absolute() or not root.is_dir():
        raise RuntimeError("speech setup")
    payload = bytearray(json.dumps(dict(task=task, meta=meta)).encode() + b"\n")
    payload.extend(pcm)
    try:
        return supervise(
            [str(executable), "-I", "-B", str(Path(speech_native.__file__).resolve()), str(root)],
            payload,
            stop,
            timeout=45 if task == "recognize" else 10,
            limit=64000 if task == "recognize" else 1600000,
        )
    finally:
        payload[:] = bytes(len(payload))


def decode(settings, data, terms, stop):
    result = invoke(settings, settings.speech_models, "recognize", terms, data, stop)
    return result["text"]
