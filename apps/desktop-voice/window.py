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
from focus_local import Suggestion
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
        self.private = None
        self.private_expiry = 0
        self.state = tk.StringVar(value="Sign in to your ADA server. Listening is off.")
        self.mode_panel = None
        self.mode_next = 0
        self.mode_pending = False
        self.mode_busy = False
        self.mode_updates = queue.SimpleQueue()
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
                ("Talk through code", self.debug_selection),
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
                ("Temporary", self.temporary),
                ("Desktop", self.station),
                ("Study", self.study),
                ("Image", self.picture),
                ("Review", self.life),
            ],
        )
        self.bar(
            root,
            [
                (m.title(), lambda m=m: self.update_mode(selected=m))
                for m in ("home", "work", "public", "auto")
            ]
            + [
                ("Pause", lambda: self.update_mode(paused=True)),
                ("Resume", lambda: self.update_mode(paused=False, enabled=True)),
                ("Check mode", lambda: self.update_mode(refresh=True)),
                ("Inbox", self.outreach_inbox),
            ],
        )
        self.focus_suggestion = Suggestion()
        self.focus_tick = 0
        self.category_enabled = tk.BooleanVar(value=False)
        self.suggested_until = 0
        focus_row = ttk.Frame(root)
        focus_row.pack(fill="x", padx=12)
        ttk.Button(focus_row, text="Focus 25 min", command=lambda: self.set_focus(25)).pack(
            side="left"
        )
        ttk.Button(focus_row, text="End focus", command=lambda: self.set_focus(0)).pack(side="left")
        ttk.Checkbutton(
            focus_row,
            text="Suggest focus using local app category while visible",
            variable=self.category_enabled,
        ).pack(side="left")
        self.promise_card = None
        self.topic_mode = None
        self.bar(
            root,
            [
                ("Not today", lambda: self.outreach_topic("today")),
                ("Stop topic", lambda: self.outreach_topic("stop")),
                ("Resume topic", lambda: self.outreach_topic("resume")),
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
                ("Review promise", self.check_promise),
                ("As task", lambda: self.preview_promise("task")),
                ("As goal", lambda: self.preview_promise("goal")),
                ("Dismiss", self.dismiss_promise),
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
        self.root.title("ADA  /  Owner")
        self.category_enabled.set(False)
        self.focus_suggestion = Suggestion()
        self.suggested_until = 0
        self.promise_card = None
        self.preview = None
        self.input.delete("1.0", "end")
        self.password.delete(0, "end")
        self.name.delete(0, "end")
        self.topic_mode = None
        self.chats = self.data = []
        self.drop.set("")
        self.items.set("")
        self.drop["values"] = self.items["values"] = ()
        self.mode_panel = None
        self.mode_pending = False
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

    def set_focus(self, minutes):
        m = self.mode_panel
        c = self.client
        if (
            not m
            or self.mode_pending
            or self.mode_busy
            or not c
            or not c.caps.get("outreach_focus")
            or m["scope_id"] != c.scope
        ):
            self.state.set("Check mode and server focus availability first.")
            return

        def change():
            result = c.focus(m, minutes)
            rows = c.inbox(result)
            return result, sum(
                1
                for x in rows["items"]
                if x["state"] == "waiting" and x["expires_at"] > time.time() * 1000
            )

        def done(pair):
            self.mode_panel, count = pair
            self.mode_next = 0
            self.state.set(
                ("Holding ADA outreach" if minutes else "Focus ended")
                + f" · {count} waiting in the current inbox"
            )

        self.run(change, done)

    def check_focus(self):
        now = time.monotonic()
        if now < self.focus_tick:
            return
        self.focus_tick = now + 5
        c = self.client
        m = self.mode_panel
        active = bool(
            c
            and c.token
            and not c.locked
            and self.category_enabled.get()
            and self.root.winfo_viewable()
            and unlocked()
            and c.caps.get("outreach_focus")
            and m
            and m["scope_id"] == c.scope
            and m["enabled"]
            and not m["paused"]
            and not self.mode_pending
            and m["effective"] in ("home", "work")
            and m.get("focus_until", 0) == 0
            and m.get("focus_suggestion", False)
        )
        if not active:
            self.suggested_until = 0
        if self.focus_suggestion.sample(now, active):
            self.suggested_until = now + 90

    def outreach_inbox(self):
        m = self.mode_panel
        if self.mode_pending or not m or not self.client or self.client.scope != m["scope_id"]:
            self.state.set("Check mode first.")
            return

        def show(rows):
            self.show(
                "\n".join(
                    f"{v['topic'].title()} · {v['reason']} · {v['state']}" for v in rows["items"]
                )
                or "No active outreach."
            )
            self.items["values"] = (
                "reminder",
                "goal",
                "work",
                "promise",
                "bedtime",
                "people",
                "quiz",
                "music",
                "place",
                "recap",
                "future",
            )
            self.items.set("")
            self.data = []
            self.topic_mode = m
            self.state.set(
                "Select a topic above, then Not today, Stop topic or Resume topic. Held topics · "
                + (", ".join(rows["holds"]) or "none")
            )

        self.run(lambda: self.client.inbox(m), show)

    def outreach_topic(self, action):
        current = self.topic_mode
        value = self.items.get()
        if (
            current
            and value
            and not self.data
            and self.client
            and self.client.scope == current["scope_id"]
        ):

            def done(m):
                self.mode_panel = m
                self.topic_mode = None
                self.mode_next = 0
                self.items.set("")
                self.show("Updated this topic.")

            self.run(lambda: self.client.topic(current, value, action), done)

    def update_mode(self, refresh=False, **changes):
        c = self.client
        if not c or c.locked or not c.scope or c.caps.get("outreach_protocol") != "ada-outreach-v1":
            return
        if self.mode_busy:
            if changes:
                self.status.set("Checking mode · quiet · choose again after refresh")
            return
        current = self.mode_panel
        if changes and (not current or current["scope_id"] != c.scope or self.mode_pending):
            self.status.set("Quiet · check the server mode before changing it")
            return
        if refresh:
            self.mode_pending = False
        if changes:
            self.mode_pending = True
            self.status.set(
                "Local quiet · pending " + str(changes.get("selected", "outreach choice"))
            )
        self.mode_busy = True
        binding = (c, c.scope, c.generation)

        def work():
            try:
                result = c.mode(current, **changes) if changes else c.mode()
            except Exception:
                result = None
            self.mode_updates.put((binding, result))

        threading.Thread(target=work, daemon=True).start()

    def check_mode(self):
        c = self.client
        while not self.mode_updates.empty():
            self.mode_busy = False
            self.mode_next = time.monotonic() + 12
            binding, m = self.mode_updates.get()
            if not c or c.locked or binding != (c, c.scope, c.generation):
                continue
            if not m:
                self.status.set("Offline or changed · quiet · Check mode to reconcile")
                continue
            self.mode_pending = False
            released = (
                self.mode_panel
                and self.mode_panel.get("focus_until", 0) > 0
                and not m.get("focus_until", 0)
            )
            self.mode_panel = m
            text = f"{m['selected'].title()} → {m['effective'].title()} · {m['reason']} · desktop quiet"
            if not m["enabled"] or m["paused"]:
                text += " · paused"
            if m.get("focus_until", 0) > 0:
                text += " · focus until " + time.strftime(
                    "%H:%M", time.localtime(m["focus_until"] / 1000)
                )
            elif released:
                text += " · focus ended, check Inbox"
            elif self.suggested_until > time.monotonic() and m.get("focus_suggestion"):
                text += " · Try focus?"
            self.status.set(text + (" · " + m["cause"] if m["cause"] else ""))
        if (
            not self.mode_pending
            and time.monotonic() >= self.mode_next
            and self.root.winfo_viewable()
        ):
            self.update_mode()

    def tick(self):
        if not self.active:
            return
        if not unlocked() or (
            self.client and self.client.token and time.time() * 1000 >= self.client.expires
        ):
            if self.client and not self.client.locked:
                self.lock()
        if self.private and (
            time.time() * 1000 >= self.private_expiry or not self.client or self.client.locked
        ):
            self.close_private()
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
        self.check_focus()
        self.check_mode()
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
            if self.client.caps.get("provider") == "asu":
                self.root.title("ADA  /  ASU Research Computing · remote inference")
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
        self.promise_card = None
        self.preview = None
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

    def close_private(self):
        if not self.private:
            return
        self.private.destroy()
        self.private = None
        self.version += 1
        self.stop.set()
        if self.client:
            card = self.client.private_card
            client = self.client
            client.private_card = None
            if (
                card
                and (card.get("challenge") or card.get("preview_id"))
                and unlocked()
                and client.scope
                and client.token
            ):
                path = client.path("connected/turns/" + card["operation_id"] + "/dismiss")
                token = client.token

                def dismiss():
                    try:
                        client.transport(path, {}, token)
                    except Exception:
                        pass

                threading.Thread(target=dismiss, daemon=True).start()
        self.state.set("Private view closed. Nothing added to chat.")

    def picture(self):
        if self.busy or self.private or not self.selected() or not unlocked():
            return
        if self.client.caps.get("frame_protocol") not in ("ada-frame-v1", "ada-frame-asu-v1"):
            self.state.set("One-image review is off.")
            return
        from picture import show

        self.run(
            lambda: self.client.call("me"),
            lambda m: show(self) if m["id"] == self.client.owner else None,
        )

    def debug_selection(self):
        if self.busy or self.private or not self.selected() or not unlocked():
            return
        from selection_window import selected

        start = time.monotonic()
        self.run(self.client.selection, lambda access: selected(self, access, start))

    def life(self):
        from life_window import Review

        if self.busy or self.private or not self.selected() or not unlocked():
            return
        self.run(lambda: self.client.life("access"), lambda data: Review(self, unlocked, data))

    def study(self):
        if self.busy or self.private or not self.selected() or not unlocked():
            return
        self.run(self.client.lesson, self.lesson_window)

    def lesson_window(self, page):
        if self.private:
            return
        self.private = box = tk.Toplevel(self.root)
        self.private_expiry = time.time() * 1000 + 300000
        box.title("ADA · Study · imported text is untrusted")
        box.transient(self.root)
        box.grab_set()
        box.protocol("WM_DELETE_WINDOW", self.close_private)
        area = tk.Text(box, width=70, height=14, wrap="word", exportselection=False)
        area.pack(fill="both", expand=True)
        actions = ttk.Frame(box)
        actions.pack()

        def display(text):
            area.configure(state="normal")
            area.delete("1.0", "end")
            area.insert("1.0", text)
            area.configure(state="disabled")
            for child in actions.winfo_children():
                child.destroy()

        def open_card(card, action):
            display("Checking active source…")
            self.run(lambda: self.client.lesson(card, action), show)

        def show(value):
            card = value["card"]
            text = card["question"] or "Card retired."
            if value.get("clue"):
                text += "\n" + value["clue"]
            source = value.get("citation")
            if source:
                text += (
                    f"\nVersion {source['version']} · characters {source['start']}–{source['end']}\n"
                    + source["quote"]
                )
            display(text)
            if card["active"]:
                for i, (label, op) in enumerate(
                    [
                        ("Hint", "hint"),
                        ("Source", "source"),
                        ("Skip", "skip"),
                        ("Not today", "today"),
                        ("I got it", "correct"),
                        ("With help", "helped"),
                        ("Retry later", "retry"),
                        ("Retire wrong key", "wrong_key"),
                    ]
                ):
                    ttk.Button(actions, text=label, command=lambda op=op: open_card(card, op)).grid(
                        row=i // 4, column=i % 4
                    )

        cards = [c for c in page["items"] if c["active"]]
        display(
            "Select the number of a current card. Create cards on Android.\n"
            + "\n".join(f"{i + 1}. {v['topic']}" for i, v in enumerate(cards))
        )
        if cards:
            choices = ttk.Combobox(
                box, state="readonly", values=[str(i + 1) for i in range(len(cards))]
            )
            choices.pack()
            choices.bind(
                "<<ComboboxSelected>>", lambda e: open_card(cards[choices.current()], "open")
            )
        ttk.Button(box, text="Close", command=self.close_private).pack()

    def station(self):
        if self.busy or self.private or not self.selected() or not unlocked():
            return
        if self.client.caps.get("station_protocol") != "ada-station-v1":
            self.state.set("Desktop actions are disabled.")
            return
        from station_window import StationPanel

        StationPanel(self)

    def temporary(self):
        if self.busy or self.private or not self.selected() or not unlocked():
            return
        self.run(self.client.calendar_access, self.private_window)

    def private_window(self, a):
        import datetime

        if self.private:
            self.close_private()
        self.private = box = tk.Toplevel(self.root)
        self.private_expiry = time.time() * 1000 + 120000
        box.title("ADA · Temporary Calendar")
        box.transient(self.root)
        box.protocol("WM_DELETE_WINDOW", self.close_private)
        box.grab_set()
        box.bind("<Escape>", lambda _: self.close_private())
        box.bind(
            "<Unmap>",
            lambda e: self.close_private() if e.widget == box and self.private is box else None,
        )

        def close():
            self.close_private()

        def show(text):
            result.config(state="normal")
            result.delete("1.0", "end")
            result.insert("1.0", text)
            result.config(state="disabled")

        def disclose(card):
            if self.private is not box or not unlocked():
                return
            self.private_expiry = min(card["expires_at"], self.private_expiry)
            text = f"{card['label']} · {card['timezone']} · {card['state']} · {datetime.datetime.fromtimestamp(card['observed_at'] / 1000)}"
            text += "\n" + "\n".join(card["lines"])
            if card.get("partial"):
                text += "\nIncomplete results."
            if card.get("challenge"):
                prompt = card["challenge"]
                text += "\nGoogle approval\n" + prompt["title"] + "\n" + prompt["message"]

                def answer(choice):
                    if (
                        self.private is box
                        and not self.busy
                        and unlocked()
                        and box.focus_displayof() is not None
                    ):
                        self.run(lambda: self.client.provider_answer(card, choice), disclose)

                self.bar(
                    box,
                    [
                        ("Allow once at Google", lambda: answer(True)),
                        ("Deny once", lambda: answer(False)),
                    ],
                )
            show(text)

        ttk.Label(box, text="Primary calendar · screen only · closes within two minutes").pack()
        result = tk.Text(
            box, height=12, width=76, state="disabled", wrap="word", exportselection=False
        )
        result.pack(fill="both", expand=True)
        for event in ("<<Copy>>", "<<Cut>>", "<Control-c>"):
            result.bind(event, lambda _: "break")
        show(
            a["warning"] + "\n" + (a.get("label") or "No active grant. Enroll on the laptop first.")
        )
        write = a["source"] == "calendar_create"
        if write and a["enabled"]:
            row = ttk.Frame(box)
            row.pack(fill="x")
            name = self.field(row, "New title", 22)
            start = self.field(row, "YYYY-MM-DDTHH:MM", 18)
            zone = self.field(row, "IANA zone", 17)
            zone.insert(0, "UTC")
            minutes = self.field(row, "Minutes", 4)
            minutes.insert(0, "30")

            def preview():
                args = (name.get(), start.get(), zone.get(), int(minutes.get()))
                self.run(lambda: self.client.event_preview(*args), confirm)

            def confirm(v):
                self.private_expiry = min(v["expires_at"], self.private_expiry)
                row.destroy()
                controls.destroy()
                show(
                    f"{v['label']} · primary calendar\n{v['title']}\n{v['start_local']} to {v['end_local']} · {v['timezone']}\n{v['effects']}"
                )

                def tap(words=None):
                    if (
                        self.private is box
                        and unlocked()
                        and box.focus_displayof() is not None
                        and not self.busy
                    ):
                        button.destroy()
                        if voice_button:
                            voice_button.destroy()
                        show(
                            "Checking the event. If the result is lost, check Google Calendar before starting again."
                        )
                        self.run(lambda: self.client.create_event(v, words), disclose)

                button = ttk.Button(box, text="Confirm this event", command=tap)
                button.pack()
                voice_button = None
                if a["voice"] and self.models:

                    def listen_yes():
                        from contextlib import closing

                        if self.busy or not unlocked() or self.private is not box:
                            return
                        stamp = self.version
                        stop = self.stop = threading.Event()
                        deadline = time.monotonic() + 8

                        def active():
                            return (
                                not stop.is_set()
                                and stamp == self.version
                                and unlocked()
                                and time.monotonic() < deadline
                                and self.client.private_card is v
                            )

                        def capture():
                            if not self.engine:
                                self.engine = Speech(self.models, self.whisper)
                            with closing(microphone(active)) as frames:
                                words, _ = self.engine.capture(frames, active, manual=True)
                            from client import spoken_yes

                            return "yes" if active() and spoken_yes(words) else ""

                        def heard(words):
                            if words and active() and box.focus_get() is not None:
                                tap(words)
                            else:
                                self.state.set("No clear yes. The event was not confirmed.")

                        self.run(capture, heard)

                    voice_button = ttk.Button(
                        box, text="Listen for yes on this preview", command=listen_yes
                    )
                    voice_button.pack()

            controls = ttk.Frame(box)
            controls.pack()
            self.bar(
                controls,
                [
                    ("Preview only", preview),
                    (
                        "Turn off creation",
                        lambda: self.run(
                            lambda: self.client.calendar_enable(False, write=True),
                            self.private_window,
                        ),
                    ),
                ],
            )
        elif a["enabled"]:
            row = ttk.Frame(box)
            row.pack(fill="x")
            day = self.field(row, "Date", 12)
            day.insert(0, datetime.date.today().isoformat())
            zone = self.field(row, "IANA zone", 18)
            zone.insert(0, "UTC")
            terms = self.field(row, "Filter", 16)

            def read():
                if self.busy:
                    return
                args = (day.get(), zone.get(), terms.get())
                terms.delete(0, "end")
                self.run(lambda: self.client.calendar_read(*args), disclose)

            def ask():
                if self.busy or not self.models or not a["voice"]:
                    return
                from contextlib import closing

                stamp = self.version
                stop = self.stop = threading.Event()
                selected = day.get(), zone.get()

                def active():
                    return (
                        not stop.is_set()
                        and self.version == stamp
                        and unlocked()
                        and bool(self.client.token)
                    )

                def listen():
                    if not self.engine:
                        self.engine = Speech(self.models, self.whisper)
                    with closing(microphone(active)) as frames:
                        phrase, _ = self.engine.capture(frames, active, manual=True)
                    if not active() or phrase.lower().strip().rstrip("?.!") not in (
                        "check calendar",
                        "check my calendar",
                    ):
                        raise Refused()
                    return self.client.calendar_read(*selected, voice=True)

                show("Say check calendar to read the displayed date without a filter.")
                self.run(listen, disclose)

            self.bar(
                box,
                [
                    ("Read this date", read),
                    (
                        "Turn off",
                        lambda: self.run(
                            lambda: self.client.calendar_enable(False), self.private_window
                        ),
                    ),
                ],
            )
            if self.client.caps.get("calendar_creation") and a.get("checked"):
                self.bar(
                    box,
                    [
                        (
                            "Create an event",
                            lambda: self.run(
                                lambda: self.client.calendar_access(write=True), self.private_window
                            ),
                        )
                    ],
                )
            if a["voice"] and self.models:
                self.bar(box, [("Ask by voice for selected day", ask)])
        else:
            self.bar(
                box,
                [
                    (
                        "Review enrollment",
                        lambda: self.run(
                            lambda: self.client.call(self.client.path("connected/accounts")), review
                        ),
                    )
                ],
            )

            def review(accounts):
                options = [v for v in accounts if v["purpose"] == a["source"]]
                if len(options) != 1:
                    show("No eligible enrollment. Connect a Calendar account first.")
                    return
                show(
                    options[0]["label"]
                    + (
                        " · allow single-event creation for 30 days. Each event requires confirmation."
                        if write
                        else " · allow seven days per read for 30 days. Date, zone and optional search terms go to Google."
                    )
                )

                def enable(voice):
                    self.run(
                        lambda: self.client.calendar_enable(
                            True, voice, options[0]["account_id"], write=write
                        ),
                        self.private_window,
                    )

                self.bar(
                    box,
                    [
                        ("Allow creation" if write else "Allow typed", lambda: enable(False)),
                        (
                            "Allow creation and dedicated spoken yes"
                            if write
                            else "Allow typed and voice",
                            lambda: enable(True),
                        ),
                    ],
                )

        self.bar(box, [("Close and clear", close)])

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
        if 0 <= i < len(self.data):
            eid = self.data[i]["entry_id"]
            self.run(lambda: self.client.read_entry(eid)["text"])

    def check_promise(self):
        if not self.selected() or self.text().strip():
            self.state.set("Select a conversation and clear the draft before reviewing.")
            return

        def show(card):
            if self.text().strip():
                return
            self.promise_card = card
            self.preview = None
            self.input.insert("1.0", card["action"])
            self.show(
                "\n".join(
                    filter(
                        None,
                        [
                            card["prompt"],
                            card.get("person"),
                            card.get("when_text"),
                            "Edit below, then choose As task or As goal. No time is scheduled.",
                        ],
                    )
                )
            )

        self.run(self.client.promise, show)

    def dismiss_promise(self):
        if not self.promise_card:
            return
        self.promise_card = None
        self.preview = None
        self.input.delete("1.0", "end")
        self.show("Dismissed. No task or reminder was created.")

    def preview_promise(self, kind):
        card = self.promise_card
        if not self.selected() or not card:
            return
        text = self.text()

        def show(review):
            if self.promise_card is not card:
                return
            self.show(review)
            self.preview = (text, review)
            self.state.set("Check the exact change. Use Confirm shown preview to save.")

        self.run(lambda: self.client.review_promise(card, kind, text), show)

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
        self.promise_card = None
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
        self.close_private()
        self.cancel()
        if self.client:
            self.client.pause(lock=True)
        self.clear()
        self.state.set("Session paused. Resume or sign in.")
        self.root.withdraw()

    def hide(self):
        self.close_private()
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
