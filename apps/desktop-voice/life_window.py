"""Read-only Windows companion for scoped reviews. Never route content through chat."""

import time
import tkinter as tk
from datetime import datetime, timezone
from tkinter import ttk


def stamp(item):
    return datetime.fromtimestamp(item["observed_at"] / 1000, timezone.utc).isoformat()


def note(item):
    return stamp(item) + " · " + item["record_id"][:8] + "\n" + item["text"]


class Review:
    def __init__(self, window, unlocked, access):
        if (
            window.private
            or not unlocked()
            or window.client.locked
            or access["scope_id"] != window.client.scope
        ):
            return
        self.window = window
        self.live = unlocked
        self.scope = access["scope_id"]
        self.box = window.private = box = tk.Toplevel(window.root)
        window.private_expiry = time.time() * 1000 + 120000
        box.title("ADA · Private reviews")
        box.transient(window.root)
        box.grab_set()
        box.protocol("WM_DELETE_WINDOW", window.close_private)
        box.bind("<Escape>", lambda _: window.close_private())
        box.bind(
            "<Unmap>",
            lambda e: window.close_private() if e.widget is box and window.private is box else None,
        )
        ttk.Button(box, text="Close", command=window.close_private).pack(side="bottom")
        if not access["enabled"] or access["version"] != "ada-life-v1":
            ttk.Label(
                box, text="Enable My history and people in the signed-in validation app."
            ).pack()
            return
        line = ttk.Frame(box)
        line.pack()
        self.name = ttk.Entry(line, exportselection=False)
        self.name.pack(side="left")
        ttk.Button(line, text="Find name or alias", command=self.lookup).pack(side="left")
        self.area = tk.Text(
            box, width=78, height=19, wrap="word", exportselection=False, state="disabled"
        )
        self.area.pack(fill="both", expand=True)
        self.actions = ttk.Frame(box)
        self.actions.pack()

    def active(self):
        w = self.window
        return (
            w.private is self.box
            and self.live()
            and w.client
            and not w.client.locked
            and w.client.scope == self.scope
            and time.time() * 1000 < w.private_expiry
        )

    def display(self, content):
        if not self.active():
            return
        self.area.configure(state="normal")
        self.area.delete("1.0", "end")
        self.area.insert("1.0", content)
        self.area.configure(state="disabled")
        for child in self.actions.winfo_children():
            child.destroy()

    def lookup(self):
        q = self.name.get().strip()
        if self.window.busy or not q or not self.active():
            return
        self.display("Checking identities…")

        def choices(data):
            if not self.active():
                return
            matches = data["choices"]
            self.display("Choose a record." if matches else "No visible match.")

            def select(person):
                if not self.active() or self.window.busy:
                    return
                self.display("Checking linked notes…")
                self.window.run(lambda: self.window.client.meeting(q, person), self.profile)

            for m in matches[:8]:
                ttk.Button(
                    self.actions,
                    text=m["title"] + " · " + stamp(m) + " · " + m["record_id"][:8],
                    command=lambda rid=m["record_id"]: select(rid),
                ).pack()
            if len(matches) > 8:
                ttk.Label(
                    self.actions, text="Narrow the query or use the app to see all choices."
                ).pack()

        self.window.run(lambda: self.window.client.meeting(q), choices)

    def profile(self, v):
        p = v["profile"]
        lines = [p["title"], note(p)]
        if not v["notes_enabled"]:
            lines.append("Linked notes disabled.")
        else:
            lines.append("Last conversation")
            lines.append(note(v["conversation"]) if v["conversation"] else "No linked report.")
            for x in v["commitments"]:
                lines.extend(["Open commitment", note(x)])
        self.display("\n".join(lines))
