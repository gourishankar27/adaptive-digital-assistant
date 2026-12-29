"""Read-only Windows companion for scoped reviews. Never route content through chat."""

import time
import tkinter as tk
from datetime import datetime, timedelta, timezone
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
        today = datetime.now(timezone.utc).date()
        self.params = {}
        for pairs in [
            [
                ("start", (today - timedelta(days=6)).isoformat()),
                ("end", today.isoformat()),
                ("timezone", "UTC"),
            ],
            [("sources", "notes"), ("query", ""), ("rating", "")],
        ]:
            line = ttk.Frame(box)
            line.pack()
            for key, value in pairs:
                ttk.Label(line, text=key).pack(side="left")
                field = ttk.Entry(line, width=20, exportselection=False)
                field.insert(0, value)
                field.pack(side="left")
                self.params[key] = field
        ttk.Label(box, text="Comma-separated sources · optional exact feeling rating 1–5").pack()
        nav = ttk.Frame(box)
        nav.pack()
        ttk.Button(nav, text="Find days", command=self.search).pack(side="left")
        for period in ("week", "month", "year"):
            ttk.Button(nav, text=period.title(), command=lambda k=period: self.recap(k)).pack(
                side="left"
            )
        ttk.Button(nav, text="Saved", command=self.saved).pack(side="left")
        ttk.Button(nav, text="Experiments", command=self.experiments).pack(side="left")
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

    def period(self):
        p = {k: v.get().strip() for k, v in self.params.items()}
        return dict(
            start=p["start"],
            end=p["end"],
            timezone=p["timezone"],
            sources=[name.strip() for name in p["sources"].split(",") if name.strip()],
        )

    def search(self, request=None):
        if not self.active() or self.window.busy:
            return
        if request is None:
            val = self.params["rating"].get().strip()
            if val not in ("", "1", "2", "3", "4", "5"):
                self.display("Use a rating from 1 to 5.")
                return
            request = dict(
                **self.period(),
                query=self.params["query"].get().strip(),
                rating=int(val) if val else None,
            )
        self.display("Checking current sources…")

        def render(page):
            if not self.active():
                return
            lines = [
                page.get("clarifier") or "Dates in common are not evidence of a cause.",
                "Unavailable · " + ", ".join(page["excluded"]),
                "Conflicting ratings · " + ", ".join(page["conflicts"]),
            ]
            for k, v in page["coverage"].items():
                lines.append(
                    f"{k} · {v['records']} records on {v['days']} days, {v['missing']} days missing"
                )
            for x in page["items"]:
                lines.append(f"{x['day']} · {x['source']} · {x['evidence']} · {x['label']}")
                lines.append(x["text"] + ("…" if x["fragment"] else ""))
                if x["rating"]:
                    lines.append(f"Owner rating · {x['rating']}/5")
                lines.append(
                    f"{x['record_id']} · revision {x['revision']} · UTC milliseconds {x['at']}"
                )
            self.display("\n".join(lines))
            if page.get("next_offset"):
                nxt = request | dict(expected_snapshot=page["snapshot"], offset=page["next_offset"])
                ttk.Button(
                    self.actions, text="More evidence", command=lambda: self.search(nxt)
                ).pack()

        self.window.run(lambda: self.window.client.life("search", request), render)

    def recap(self, kind):
        if self.window.busy or not self.active():
            return
        q = self.period() | dict(kind=kind)
        self.display("Checking underlying records…")
        self.window.run(lambda: self.window.client.life("recap", q), self.report)

    def report(self, result):
        if self.active():
            self.display(
                result["text"] + "\n\nUse the validation app to omit records, save or export."
            )

    def saved(self):
        if self.window.busy or not self.active():
            return
        self.display("Checking report list…")

        def choose(page):
            if not self.active():
                return
            self.display(
                "Open to verify underlying evidence. Use the app for all reports and removal."
            )

            def show(key):
                if self.window.busy or not self.active():
                    return
                self.display("Checking…")
                self.window.run(lambda: self.window.client.life("reports/" + key), self.report)

            for key in page["ids"][:8]:
                ttk.Button(self.actions, text=key, command=lambda k=key: show(k)).pack()

        self.window.run(lambda: self.window.client.life("reports"), choose)

    def experiments(self):
        if not self.active() or self.window.busy:
            return
        self.display("Checking experiments…")

        def show(data):
            if not self.active():
                return
            lines = []
            for item in data["items"]:
                plan = item["plan"]
                lines.extend([plan["question"], plan["change"], plan["outcome"], item["summary"]])
                if item["stopped"]:
                    lines.append("Stopped")
                if item["review_due"]:
                    lines.append("Review date reached")
                lines.extend(d + " · " + result for d, result in sorted(item["log"].items()))
            lines.append("Use the app to start, correct or stop a trial.")
            self.display("\n".join(lines))

            def compare():
                if not self.active() or self.window.busy:
                    return
                q = self.period() | dict(sources=["notes", "sleep"], minutes=420, group="weekdays")
                self.display("Checking the selected dates…")
                self.window.run(lambda: self.window.client.life("pattern", q), pairs)

            def pairs(data):
                lines = [
                    data["summary"],
                    data["caution"],
                    f"Missing nights · {data['missing_nights']} of {data['eligible']} eligible days",
                ]
                for x in data["pairs"]:
                    lines.append(
                        f"{x['day']} · {x['minutes']} min · {x['rating']}/5 · {x['note_id']} v{x['note_revision']} · {x['sleep_id']} v{x['sleep_revision']}"
                    )
                lines.append(data["proposal"] or "No new suggestion.")
                self.display("\n".join(lines))

            ttk.Button(
                self.actions, text="Compare weekday ratings and sleep · 420 min", command=compare
            ).pack()

        self.window.run(lambda: self.window.client.life("trials"), show)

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
