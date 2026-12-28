"""Run as an interactive, signed-in Windows user. No startup tasks are created."""

import argparse
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from audio import Speech
from client import Https, Owner, Refused, tray_event
from native import Credentials, Tray, microphone, unlocked


def show_events(events):
    return (
        "\n\n".join(
            (
                "Unreviewed speech"
                if e["trust_class"] == "spoken_unreviewed"
                else "You"
                if e["role"] == "user"
                else "ADA"
            )
            + " · "
            + e["request_status"]
            + "\n"
            + e["content"]
            for e in events
        )
        or "Empty conversation"
    )


class Window:
    def __init__(self, root, models, validation, whisper=None):
        self.root = root
        root.title("ADA  /  Owner")
        root.geometry("880x740")
        self.models = models
        self.validation = validation
        self.whisper = whisper
        self.client = self.engine = None
        self.version = 0
        self.stop = threading.Event()
        self.events = queue.SimpleQueue()
        self.outputs = queue.SimpleQueue()
        self.busy = False
        self.chats = []
        self.preview = None
        self.data = []
        self.active = True
        self.state = tk.StringVar(value="Sign in to your ADA server. Listening is off.")
        self.status = tk.StringVar(value="Mode unavailable · quiet")
        root.protocol("WM_DELETE_WINDOW", self.hide)
        root.report_callback_exception = lambda *_: self.state.set(
            "Operation unavailable. Review the selected conversation."
        )
        header = ttk.Frame(root, padding=10)
        header.pack(fill="x")
        self.origin = self.field(header, "HTTPS server", 31)
        self.name = self.field(header, "Name", 15)
        self.password = self.field(header, "Password", 16, "*")
        self.bar(
            root,
            [
                ("Sign in", self.login),
                ("Resume saved session", lambda: self.login(True)),
                ("Sign out", self.logout),
                ("Hide", self.hide),
                ("Quit", self.quit),
            ],
        )
        self.drop = ttk.Combobox(root, state="readonly")
        self.drop.pack(fill="x", padx=12, pady=4)
        self.drop.bind("<<ComboboxSelected>>", self.choose)
        self.bar(
            root,
            [
                ("Chats", self.list_chats),
                ("History", lambda: self.run(lambda: show_events(self.client.events()))),
                ("Check reply", self.recover),
                ("Style", lambda: self.run(lambda: self.client.preferences())),
                ("Work", self.work),
                ("Journal", self.journal),
            ],
        )
        self.items = ttk.Combobox(root, state="readonly")
        self.items.pack(fill="x", padx=12)
        self.items.bind("<<ComboboxSelected>>", self.open_entry)
        self.viewer = tk.Text(
            root, height=14, padx=14, pady=10, wrap="word", state="disabled", font=("Segoe UI", 11)
        )
        self.viewer.pack(fill="both", expand=True, padx=12, pady=6)
        ttk.Label(root, text="Your message or draft · review dictated text before Send").pack(
            anchor="w", padx=14
        )
        self.input = tk.Text(root, height=4, wrap="word", font=("Segoe UI", 11))
        self.input.pack(fill="x", padx=12, pady=6)
        self.bar(
            root,
            [
                ("Send", self.send),
                ("Preview task", lambda: self.plan(False)),
                ("Preview journal entry", lambda: self.plan(True)),
                ("Confirm shown preview", self.confirm),
            ],
        )
        self.bar(
            root,
            [
                ("Talk", lambda: self.listen(False)),
                ("Arm Hello Ada", lambda: self.listen(True)),
                ("Stop listening", self.cancel),
            ],
        )
        ttk.Label(root, textvariable=self.status).pack(anchor="w", padx=14)
        ttk.Label(root, textvariable=self.state, wraplength=820).pack(anchor="w", padx=14, pady=6)
        self.menu = tk.Menu(root, tearoff=False)
        for title, cmd in (
            ("Open ADA", self.open),
            ("Pause listening", self.cancel),
            ("Quit", self.quit),
        ):
            self.menu.add_command(label=title, command=cmd)
        self.tray = Tray(root, self.events)
        self.tick()

    @staticmethod
    def field(parent, title, width, mask=None):
        ttk.Label(parent, text=title).pack(side="left", padx=4)
        box = ttk.Entry(parent, width=width, show=mask or "")
        box.pack(side="left", padx=3, expand=True, fill="x")
        return box

    @staticmethod
    def bar(parent, actions):
        row = ttk.Frame(parent, padding=4)
        row.pack(fill="x", padx=6)
        for label, cmd in actions:
            ttk.Button(row, text=label, command=cmd).pack(side="left", padx=2)

    def show(self, data):
        self.preview = None
        self.viewer.config(state="normal")
        self.viewer.delete("1.0", "end")
        self.viewer.insert(
            "1.0", data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
        )
        self.viewer.config(state="disabled")

    def text(self):
        return self.input.get("1.0", "end-1c")

    def clear(self):
        self.input.delete("1.0", "end")
        self.password.delete(0, "end")
        self.name.delete(0, "end")
        self.chats = self.data = []
        self.drop.set("")
        self.items.set("")
        self.drop["values"] = self.items["values"] = ()
        self.status.set("Mode unavailable · quiet")
        self.show("")

    def run(self, work, finish=None, anonymous=False):
        if self.busy or not unlocked() or not anonymous and not (self.client and self.client.token):
            self.state.set("Wait for the current operation or sign in.")
            return
        self.busy = True
        self.state.set("Checking with ADA…")
        stamp = self.version

        def worker():
            try:
                self.outputs.put((stamp, finish or self.show, work(), None))
            except Exception as exc:
                self.outputs.put((stamp, None, None, exc.status if isinstance(exc, Refused) else 0))

        threading.Thread(target=worker, daemon=True).start()

    def tick(self):
        if not self.active:
            return
        if not unlocked() or (
            self.client and self.client.token and time.time() * 1000 >= self.client.expires
        ):
            if self.client and not self.client.locked:
                self.lock()
        while not self.events.empty():
            event = self.events.get()
            if event == "lock":
                self.lock()
            elif event == "menu" and unlocked():
                self.menu.tk_popup(*self.root.winfo_pointerxy())
            elif event == "open":
                self.open()
            elif isinstance(event, tuple) and event[0] == self.version:
                self.state.set(event[1])
                self.tray.label(event[1])
        while not self.outputs.empty():
            stamp, done, answer, error = self.outputs.get()
            self.busy = False
            if stamp != self.version or not unlocked():
                continue
            self.tray.label("paused")
            if error is not None:
                if error == 401:
                    self.lock()
                self.show("")
                self.state.set(
                    "Request unavailable. Check the original reply or refresh the selected view before trying again."
                    if not error
                    else f"Request unavailable ({error}). Verify the session and selection."
                )
            else:
                self.state.set("Ready · listening off")
                done(answer)
        self.root.after(120, self.tick)

    def login(self, resume=False):
        if self.busy:
            return
        transport = Https(self.origin.get().strip())
        self.cancel()
        user, pw = self.name.get(), self.password.get()
        self.clear()
        app = self.client = Owner(transport, Credentials(transport.name))
        app.unlocked = unlocked
        self.run(
            app.resume if resume else lambda: app.login(user, pw), lambda _: self.list_chats(), True
        )

    def logout(self):
        if not self.client:
            return
        self.cancel()
        self.clear()
        if self.busy:
            self.state.set("Current action still settling. Sign out after it finishes.")
            return
        self.run(self.client.logout, lambda _: self.state.set("Signed out."), True)

    def list_chats(self):
        def loaded(rows):
            self.chats = rows
            self.drop["values"] = [row["title"] + " · " + row["id"][:8] for row in rows]
            self.state.set(
                "Select a conversation. Showing up to 50."
                if rows
                else "Create a chat in ADA first."
            )
            pending = self.client.pending
            if pending:
                self.show(
                    "A reply may be pending. Select the matching chat and check the original ID."
                )
                for i, r in enumerate(rows):
                    if r["id"] == pending["chat"]:
                        self.drop.current(i)
                        self.choose()
                        break

        self.run(lambda: self.client.chats(), loaded)

    def choose(self, *_):
        i = self.drop.current()
        if self.busy or i < 0:
            self.drop.set("")
            self.cancel()
            self.state.set("Wait, then select a conversation.")
            return
        cid = self.chats[i]["id"]
        self.data = []
        self.items.set("")
        self.items["values"] = ()
        self.input.delete("1.0", "end")
        self.show("")
        self.run(lambda: show_events(self.client.select(cid)))

    def selected(self):
        index = self.drop.current()
        return self.client and index >= 0 and self.client.chat == self.chats[index]["id"]

    def recover(self):
        if not self.selected():
            return

        def recover():
            rid = None
            if not self.client.pending:
                rows = self.client.events()
                rid = next(
                    (item["request_id"] for item in reversed(rows) if item["role"] == "user"), None
                )
            return self.client.recover(rid)

        self.run(recover, self.reply)

    def reply(self, result):
        self.show(
            ("Spoken · unreviewed\n" if result.get("input_trust") == "spoken_unreviewed" else "")
            + (result.get("response") or "Status · " + result["status"] + ". Use Check reply.")
        )

    def send(self):
        if not self.selected():
            return
        text = self.text()

        def sent(row):
            if text == self.text():
                self.input.delete("1.0", "end")
            self.reply(row)

        self.run(lambda: self.client.send(text), sent)

    def work(self):
        self.run(
            lambda: (
                "\n".join(
                    f"{r['fields']['status']} · {r['fields']['description']}"
                    for r in self.client.items()
                )
                or "No saved work."
            )
        )

    def journal(self):
        def loaded(rows):
            self.data = rows
            self.items.set("")
            self.items["values"] = [row["filename"] for row in rows]
            self.show("Choose a journal entry." if rows else "No entries in this scope.")

        self.run(lambda: self.client.entries(), loaded)

    def open_entry(self, *_):
        i = self.items.current()
        if i >= 0:
            eid = self.data[i]["entry_id"]
            self.run(lambda: self.client.read_entry(eid)["text"])

    def plan(self, journal):
        if not self.selected():
            return
        text = self.text()

        def render(review):
            self.show(review)
            self.preview = (text, review)
            self.state.set("Review the exact change shown above. Confirm only if it is correct.")

        self.run(lambda: (self.client.entry if journal else self.client.task)(text), render)

    def confirm(self):
        if not self.preview or not self.selected() or self.busy:
            return
        text, review = self.preview
        self.preview = None
        if text != self.text() or review != self.viewer.get("1.0", "end-1c"):
            self.state.set("The draft changed. Preview again.")
            return
        self.run(lambda: self.client.confirm(review))

    def listen(self, wake):
        if (
            self.busy
            or not self.models
            or not self.selected()
            or self.text().strip()
            or wake
            and not self.validation
        ):
            self.state.set(
                "Select a chat and clear the editor. Local models are required. Automatic wake needs a validation launch."
            )
            return
        stop = self.stop = threading.Event()
        app = self.client
        stamp = self.version

        def active():
            return (
                not stop.is_set()
                and stamp == self.version
                and unlocked()
                and bool(app.token)
                and time.time() * 1000 < app.expires
            )

        def listen():
            from contextlib import closing

            try:
                app.arm()
                if not self.engine:
                    self.engine = Speech(self.models, self.whisper)
                if not active():
                    raise Refused()
                if wake:
                    self.events.put((stamp, "Armed · listening locally for Hello Ada"))
                    with closing(microphone(active)) as frames:
                        if not self.engine.wake(frames, active):
                            raise Refused()
                    lease = app.lease()
                if not active():
                    raise Refused()
                self.events.put((stamp, "Listening · speak now, then pause"))
                self.engine.cue()
                with closing(microphone(active)) as frames:
                    text, ms = self.engine.capture(frames, active, manual=not wake)
                if not active():
                    raise Refused()
                return app.heard(lease, text, ms) if wake else text
            finally:
                app.pause()

        def review(words):
            if not self.text().strip():
                self.input.insert("1.0", words)
            self.state.set("Review or edit the words, then choose Send.")

        self.run(listen, self.reply if wake else review)

    def cancel(self):
        self.stop.set()
        self.version += 1
        self.preview = None
        if self.client:
            self.client.pause()
        self.tray.label("paused")
        self.state.set("Listening stopped. Check any submitted request separately.")

    def lock(self):
        self.cancel()
        if self.client:
            self.client.pause(lock=True)
        self.clear()
        self.state.set("Session paused. Resume or sign in.")
        self.root.withdraw()

    def hide(self):
        self.root.withdraw()

    def open(self):
        if unlocked():
            self.root.deiconify()
            self.root.lift()
            if tray_event("open", bool(self.client and self.client.token)) == "login":
                self.state.set("Resume your saved session or sign in.")

    def quit(self):
        self.active = False
        self.cancel()
        self.tray.close()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", type=Path)
    parser.add_argument("--whisper", type=Path)
    parser.add_argument("--validation-wake", action="store_true")
    args = parser.parse_args()
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise SystemExit("Windows x64 required")
    root = tk.Tk()
    Window(root, args.models, args.validation_wake, args.whisper)
    root.mainloop()


if __name__ == "__main__":
    main()
