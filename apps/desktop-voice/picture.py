"""Review one pre-redacted small PNG. No screen access, shell, clipboard or image paths on the wire."""

import os
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path


def check(test):
    if not test:
        raise ValueError("Unsupported frame")


def decode(raw):
    check(0 < len(raw) <= 65536 and raw[:8] == b"\x89PNG\r\n\x1a\n")
    i = 8
    width = height = 0
    payload = bytearray()
    while True:
        check(i + 12 <= len(raw))
        size = int.from_bytes(raw[i : i + 4], "big")
        tag = raw[i + 4 : i + 8]
        check(size <= 65536 and i + 12 + size <= len(raw))
        data = raw[i + 8 : i + 8 + size]
        check(zlib.crc32(tag + data) == int.from_bytes(raw[i + 8 + size : i + 12 + size], "big"))
        i += size + 12
        if not width:
            check(tag == b"IHDR" and len(data) == 13)
            width, height, bits, mode, a, b, interlace = struct.unpack(">IIBBBBB", data)
            check(
                16 <= width <= 320
                and 16 <= height <= 320
                and width * height <= 55296
                and bits == 8
                and mode in (2, 6)
                and a == b == interlace == 0
            )
        elif tag == b"IDAT":
            payload.extend(data)
        elif tag == b"IEND":
            check(not size and i == len(raw))
            break
        else:
            raise ValueError("Extra data")
    channels = 3 if mode == 2 else 4
    stride = width * channels
    total = (stride + 1) * height
    stream = zlib.decompressobj()
    scan = stream.decompress(payload, total + 1)
    check(
        stream.eof and not stream.unused_data and not stream.unconsumed_tail and len(scan) == total
    )
    prev = bytearray(stride)
    out = bytearray()
    for at in range(0, total, stride + 1):
        method = scan[at]
        check(method <= 4)
        row = bytearray(scan[at + 1 : at + stride + 1])
        for j in range(stride):
            x = row[j - channels] if j >= channels else 0
            y = prev[j]
            z = prev[j - channels] if j >= channels else 0
            if method == 4:
                p = x + y - z
                value = min((x, y, z), key=lambda v: abs(v - p))
            else:
                value = (0, x, y, (x + y) // 2)[method]
            row[j] = (row[j] + value) % 256
            if channels == 4 and j % 4 == 3:
                check(row[j] == 255)
            else:
                out.append(row[j])
        prev = row
    return width, height, out


def isolated(raw):
    r = subprocess.run(
        [sys.executable, "-I", "-S", str(Path(__file__).resolve())],
        input=raw,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=4,
        env={
            k: v
            for k, v in os.environ.items()
            if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE"}
        },
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    check(r.returncode == 0 and len(r.stdout) >= 4)
    w, h = struct.unpack(">HH", r.stdout[:4])
    check(16 <= w <= 320 and 16 <= h <= 320 and w * h <= 55296 and len(r.stdout) == 4 + w * h * 3)
    return w, h, bytearray(r.stdout[4:])


def show(win):
    import threading
    import tkinter as tk
    from tkinter import filedialog, ttk

    from native import unlocked
    from station_helper import Denied, Folder

    client = win.client
    if not unlocked() or win.private:
        return
    filename = filedialog.askopenfilename(
        parent=win.root,
        title="One pre-redacted PNG without metadata, up to 64 KiB",
        filetypes=[("Small PNG", "*.png")],
    )
    if not filename or not unlocked() or client.locked:
        return
    try:
        file = Path(filename)
        frame = isolated(Folder(str(file.parent)).png(file.name))
    except (OSError, ValueError, Denied, subprocess.SubprocessError):
        win.state.set("Unsupported file. Use a small, plain RGB PNG without metadata.")
        return
    w, h, raw = frame
    if not unlocked() or not client.token or client != win.client:
        raw[:] = bytes(len(raw))
        return
    end = time.monotonic() + 60
    box = win.private = tk.Toplevel(win.root)
    win.private_expiry = time.time() * 1000 + 60000
    remote = client.caps.get("frame_protocol") == "ada-frame-asu-v1"
    box.title("One frame · ASU native vision" if remote else "One frame · pixel measurements")
    box.transient(win.root)
    box.grab_set()
    closed = threading.Event()

    def live():
        return (
            unlocked() and not closed.is_set() and time.monotonic() < end and client == win.client
        )

    def discard(event):
        if event.widget is box:
            closed.set()
            raw[:] = bytes(len(raw))

    box.bind("<Destroy>", discard)
    box.protocol("WM_DELETE_WINDOW", win.close_private)
    ttk.Label(
        box,
        text="ASU will receive the reviewed image and question. Check the answer for errors."
        if remote
        else "Send these exact pixels for measurements. Never share credentials or protected content.",
    ).pack()
    image = tk.PhotoImage(data=f"P6\n{w} {h}\n255\n".encode() + raw, format="ppm")
    preview = ttk.Label(box, image=image)
    preview.image = image
    preview.pack()
    entry = ttk.Entry(box, width=50, exportselection=False)
    entry.pack()

    def done(result):
        for child in box.winfo_children():
            child.destroy()
        if remote:
            ttk.Label(box, text="ASU vision · unverified answer").pack()
        ttk.Label(box, text=result["answer"], wraplength=440).pack()
        ttk.Button(box, text="Close", command=win.close_private).pack()

    def send():
        question = entry.get()
        if not live() or not question.strip() or win.busy:
            return
        button.destroy()
        entry.delete(0, "end")
        preview.destroy()
        preview.image = None
        win.run(lambda: client.frame(frame, question, True, live), done)

    button = ttk.Button(box, text="Reviewed · send these pixels once", command=send)
    button.pack()
    ttk.Button(box, text="Cancel and clear", command=win.close_private).pack()


if __name__ == "__main__":
    w, h, data = decode(sys.stdin.buffer.read(65537))
    sys.stdout.buffer.write(struct.pack(">HH", w, h) + data)
