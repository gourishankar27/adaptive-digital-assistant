"""An owner-selected, local snapshot. No file watcher or microphone."""

import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

from native import unlocked
from station_helper import Denied, Folder, Selection


def selected(win, access, sent):
    client = win.client
    expiry = sent + 15
    if not unlocked() or time.monotonic() >= expiry or access["scope_id"] != client.scope:
        return
    box = win.private = tk.Toplevel(win.root)
    win.private_expiry = time.time() * 1000 + 300000
    box.transient(win.root)
    box.grab_set()
    box.title("ADA · Talk through code · five minutes")

    def active():
        return (
            win.private is box
            and win.client is client
            and client.scope == access["scope_id"]
            and client.token
            and not client.locked
            and unlocked()
            and time.monotonic() < expiry
        )

    session = Selection(active)

    def close():
        session.stop()
        if win.private is box:
            win.close_private()

    box.protocol("WM_DELETE_WINDOW", close)
    box.bind("<Destroy>", lambda e: session.stop() if e.widget is box else None)
    ttk.Label(
        box,
        text="Local snapshot only. No execution or listening. Share only non-sensitive selections.",
    ).pack()
    area = tk.Text(box, width=82, height=19, wrap="none", exportselection=False, undo=False)
    area.pack()
    note = ttk.Label(
        box, text="Review an excerpt here and pin it, or choose a file and line range."
    )
    note.pack()
    listen = tk.BooleanVar(value=False)

    def reset():
        area.configure(state="normal")
        area.delete("1.0", "end")
        session.text = ""
        session.source = session.revision = None
        note.configure(text="Review a fresh selection.")

    def draw():
        area.delete("1.0", "end")
        area.insert(
            "1.0",
            "\n".join(
                f"{i}  {line}" for i, line in enumerate(session.text.splitlines(), session.first)
            ),
        )
        area.configure(state="disabled")
        note.configure(text="Pinned · " + session.revision[:12] + " · choose Next question")

    def pin():
        if session.text:
            return
        try:
            session.pin(area.get("1.0", "end-1c"))
            draw()
        except (Denied, UnicodeError):
            reset()
            note.configure(text="Unavailable. Remove sensitive content or select fewer lines.")

    def choose():
        reset()
        path = filedialog.askopenfilename(parent=box, title="Choose one reviewed source file")
        if not path or not active():
            return
        first = simpledialog.askinteger("Selection", "First line", minvalue=1, parent=box)
        if not first or not active():
            return
        end = simpledialog.askinteger(
            "Selection", "Last line", minvalue=first, maxvalue=first + 119, parent=box
        )
        if not end or not active():
            return
        try:
            f = Path(path)
            session.file(Folder(str(f.parent)), f.name, first, end)
            draw()
        except (Denied, OSError):
            note.configure(text="File or range unavailable. Use a reviewed manual selection.")

    def ask():
        if not session.text:
            return
        try:
            note.configure(text=session.ask(listen.get()))
        except Denied:
            close()

    ttk.Checkbutton(
        box,
        text="Listen only · no questions or capture",
        variable=listen,
        command=lambda: note.configure(text=""),
    ).pack()
    win.bar(
        box,
        [
            ("Pin selection", pin),
            ("Choose file", choose),
            ("Next question", ask),
            ("Clear", reset),
            ("Stop", close),
        ],
    )

    def check():
        nonlocal expiry
        if not active() or time.monotonic() - session.start >= 300:
            close()
            return
        now = time.monotonic()
        if now > expiry - 7 and not win.busy:

            def renewed(result):
                nonlocal expiry
                if not active() or result != access:
                    close()
                else:
                    expiry = now + 15

            win.run(client.selection, renewed)
        box.after(200, check)

    check()
