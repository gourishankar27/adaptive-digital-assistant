"""A foreground, standard-user station panel bound to one scope."""

import ctypes
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from native import unlocked
from station_helper import Local, ensure


def standard():
    return unlocked() and not ctypes.windll.shell32.IsUserAnAdmin()


class StationPanel:
    def __init__(self, window):
        self.window = window
        self.client = window.client
        self.local = None
        self.op = None
        self.stop = threading.Event()
        self.signals = queue.SimpleQueue()
        self.clear_at = 0
        self.actions = ["find", "search", "summary"]
        window.private = self.box = tk.Toplevel(window.root)
        window.private_expiry = time.time() * 1000 + 1800000
        box = self.box
        box.title("ADA · This desktop")
        box.transient(window.root)
        box.grab_set()
        box.protocol("WM_DELETE_WINDOW", window.close_private)
        box.bind("<Escape>", lambda _: window.close_private())
        box.bind(
            "<Unmap>",
            lambda e: window.close_private() if e.widget == box and window.private is box else None,
        )
        box.bind("<Destroy>", lambda e: self.end() if e.widget == box else None)
        self.note = tk.StringVar(value="Only share a dedicated folder of safe, plain text files.")
        ttk.Label(box, textvariable=self.note, wraplength=590).pack(padx=12, pady=8)
        self.options = {}
        for action in self.actions:
            self.options[action] = tk.BooleanVar(value=action in ("find", "summary"))
            ttk.Checkbutton(box, text=action.title(), variable=self.options[action]).pack(
                anchor="w", padx=12
            )
        self.pick = ttk.Button(box, text="Choose folder and review", command=self.pick_folder)
        self.pick.pack()
        self.command = ttk.Combobox(box, state="readonly")
        self.command.pack()
        ttk.Label(box, text="Name or text query, or exact relative path for a summary").pack(
            padx=10
        )
        self.entry = ttk.Entry(box, width=62)
        self.entry.pack()
        self.ask = ttk.Button(box, text="Request once", command=self.request, state="disabled")
        self.ask.pack()
        self.output = tk.Text(box, width=76, height=12, wrap="word", state="disabled")
        self.output.pack(fill="both", expand=True, padx=12, pady=8)
        ttk.Button(box, text="Stop sharing and clear", command=window.close_private).pack(pady=6)
        box.after(100, self.refresh)

    def show(self, value):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", value)
        self.output.configure(state="disabled")

    def end(self):
        self.stop.set()
        local = self.local
        if local:
            local.closed = True

            def revoke():
                try:
                    local.revoke()
                except Exception:
                    pass

            threading.Thread(target=revoke, daemon=True).start()

    def pick_folder(self):
        if self.window.busy or self.local or not standard():
            self.note.set("Use an unlocked, non-elevated Windows session.")
            return
        selected = [a for a, v in self.options.items() if v.get()]
        if not selected:
            return
        folder = filedialog.askdirectory(parent=self.box, mustexist=True)
        if not folder or not standard():
            return
        folder = str(Path(folder))
        if not messagebox.askokcancel(
            "Authorize one folder",
            folder
            + "\nAllow "
            + ", ".join(selected)
            + " in this scope for up to 30 minutes. File text can reach your signed-in devices. Never share secrets. Closing stops the helper.",
            parent=self.box,
        ):
            return
        self.pick.configure(state="disabled")

        def open_local():
            ensure(standard() and not self.stop.is_set())
            local = Local(self.client, folder, selected, False)
            local.open()
            if self.stop.is_set():
                local.revoke()
                return None
            return local

        def opened(local):
            if self.stop.is_set() or local is None:
                return
            self.local = local
            self.command.configure(values=selected)
            self.command.set(selected[0])
            self.note.set(
                "Sharing " + folder + " · " + ", ".join(selected) + " · keep this window open"
            )
            self.ask.configure(state="normal")
            threading.Thread(target=self.poll, daemon=True).start()

        self.window.run(open_local, opened)

    def request(self):
        if self.op or not self.local or self.window.busy:
            return
        action = self.command.get()
        target = self.entry.get()
        self.show("Waiting for a checked result…")
        self.window.run(lambda: self.local.submit(action, target), self.requested)

    def requested(self, op):
        self.op = op
        self.ask.configure(state="disabled")

    def poll(self):
        def live():
            return not self.stop.is_set() and standard()

        try:
            while live() and self.local.current():
                self.local.tick(live)
                op = self.op
                if op:
                    r = self.local.status(op)
                    if r["state"] not in ("requested", "executing", "approved"):
                        self.op = None
                        self.signals.put(r)
                self.stop.wait(2)
        except Exception:
            pass
        self.signals.put(None)

    def refresh(self):
        if self.stop.is_set():
            return
        while not self.signals.empty():
            result = self.signals.get()
            if not result or not unlocked():
                self.window.close_private()
                return
            self.clear_at = result["expires_at"]
            self.show(
                "Untrusted, temporary · "
                + result["state"]
                + (" · partial" if result.get("partial") else "")
                + "\n"
                + "\n".join(result.get("lines", []))
            )
            self.ask.configure(state="normal")
        if self.clear_at and time.time() * 1000 >= self.clear_at:
            self.show("Expired")
            self.clear_at = 0
        self.box.after(100, self.refresh)
