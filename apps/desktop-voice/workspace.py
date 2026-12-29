"""The owner window. Only UI commands go through this module."""

import math
import tkinter as tk
from tkinter import ttk

BG = "#100d1d"
PANEL = "#1b172c"
CARD = "#27203c"
TEXT = "#faf7ff"
MUTED = "#c7bedb"
VIOLET = "#c8adff"
PURPLE = "#3b2b61"


def brand(root):
    """Transparent violet tile with a four-point star, shared with the notification area."""
    icon = tk.PhotoImage(master=root, width=32, height=32)
    for y in range(32):
        for x in range(32):
            a, b = abs(x - 15.5), abs(y - 15.5)
            if math.hypot(max(a - 7, 0), max(b - 7, 0)) > 8:
                continue
            color = "#%02x%02x%02x" % (118 + x * 3, 76 + y * 2, 232)
            icon.put("#ffffff" if math.sqrt(a) + math.sqrt(b) < 3.9 else color, (x, y))
    root.iconphoto(True, icon)
    root.ada_brand = icon


def theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("TButton", padding=(10, 6), borderwidth=0, relief="flat", background=CARD)
    style.map("TButton", background=[("pressed", "#533a83"), ("active", PURPLE)])
    style.configure(
        "Primary.TButton", background=VIOLET, foreground=BG, font=("Segoe UI Semibold", 10)
    )
    style.map("Primary.TButton", background=[("active", "#ddcaff")])
    style.configure("TLabel", background=BG)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Accent.TLabel", foreground=VIOLET, font=("Segoe UI Semibold", 10))
    style.configure("Brand.TLabel", foreground=TEXT, font=("Segoe UI Semibold", 17))
    style.configure("TNotebook", tabmargins=0, background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=BG, padding=(13, 9), foreground=MUTED)
    style.map("TNotebook.Tab", background=[("selected", PURPLE)], foreground=[("selected", TEXT)])
    style.configure("TCheckbutton", background=BG, foreground=MUTED, padding=4)
    style.map("TCheckbutton", background=[("active", PANEL)])
    for target in ("TEntry", "TCombobox"):
        style.configure(
            target,
            fieldbackground=PANEL,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=CARD,
            lightcolor=CARD,
            darkcolor=CARD,
            insertcolor=TEXT,
            padding=7,
        )
        style.map(
            target,
            fieldbackground=[("readonly", PANEL)],
            foreground=[("readonly", TEXT)],
            bordercolor=[("focus", VIOLET)],
        )
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", PURPLE)
    root.configure(background=BG)
    brand(root)


def button(parent, title, command, main=False):
    widget = ttk.Button(
        parent, text=title, command=command, width=0, style="Primary.TButton" if main else "TButton"
    )
    widget.pack(side="left", padx=3, pady=3)
    return widget


def line(parent):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=2)
    return row


def field(parent, label, width, secret=False):
    field = ttk.Frame(parent)
    field.pack(side="left", padx=4, expand=True, fill="x")
    ttk.Label(field, text=label, style="Muted.TLabel").pack(anchor="w")
    entry = ttk.Entry(field, width=width, show="*" if secret else "")
    entry.pack(fill="x", pady=(4, 8))
    return entry


def text_box(parent, height):
    return tk.Text(
        parent,
        height=height,
        padx=16,
        pady=12,
        width=1,
        wrap="word",
        undo=False,
        font=("Segoe UI", 11),
        background=PANEL,
        foreground=TEXT,
        relief="flat",
        highlightthickness=1,
        highlightbackground=CARD,
        highlightcolor=VIOLET,
        insertbackground=VIOLET,
        selectbackground=PURPLE,
        selectforeground=TEXT,
        spacing3=3,
        exportselection=False,
    )


def build(app, history, suggestion):
    root = app.root
    theme(root)
    root.minsize(760, 580)
    root.geometry("960x760")
    body = ttk.Frame(root, padding=(20, 12))
    body.pack(fill="both", expand=True)
    header = line(body)
    ttk.Label(
        header, text="  ADA", image=root.ada_brand, compound="left", style="Brand.TLabel"
    ).pack(side="left")
    ttk.Label(header, textvariable=app.status, style="Accent.TLabel", wraplength=380).pack(
        side="left", padx=20
    )
    ttk.Button(header, text="Hide to tray", command=app.hide).pack(side="right")
    app.account_toggle = ttk.Button(header, text="Account", command=app.toggle_account)
    app.account_toggle.pack(side="right", padx=8)

    app.account = account = ttk.Frame(body, padding=(0, 10))
    account.pack(fill="x")
    credentials = line(account)
    app.origin = field(credentials, "ADA server  /  HTTPS", 30)
    app.name = field(credentials, "Username", 14)
    app.password = field(credentials, "Password", 14, True)
    app.password.bind("<Return>", lambda _: app.login())
    actions = line(account)
    button(actions, "Sign in", app.login, True)
    button(actions, "Resume saved session", lambda: app.login(True))
    button(actions, "Sign out", app.logout)
    button(actions, "Quit desktop", app.quit)

    app.chat_row = chats = line(body)
    ttk.Label(chats, text="Conversation", style="Muted.TLabel").pack(side="left", padx=(0, 10))
    app.drop = ttk.Combobox(chats, state="readonly")
    app.drop.pack(side="left", fill="x", expand=True, padx=3)
    app.drop.bind("<<ComboboxSelected>>", app.choose)
    button(chats, "Refresh", app.list_chats)
    button(chats, "Check reply", app.recover)
    app.tabs = tabs = ttk.Notebook(body)
    tabs.pack(fill="x", pady=(8, 4))

    def tab(name):
        page = ttk.Frame(tabs, padding=(0, 6))
        tabs.add(page, text=name)
        return page

    talk = tab("Chat")
    actions = line(talk)
    button(actions, "History", lambda: app.run(lambda: history(app.client.events())))
    button(actions, "Style", lambda: app.run(lambda: app.client.preferences()))
    button(actions, "Talk", lambda: app.listen(False))
    if app.validation:
        button(actions, "Arm Hello Ada", lambda: app.listen(True))
    button(actions, "Stop listening", app.cancel)
    ttk.Label(
        talk,
        text="Review dictated words before sending."
        if app.models
        else "Keyboard ready. Local dictation needs a verified speech pack.",
        style="Muted.TLabel",
    ).pack(anchor="w", pady=3)

    plan = tab("Plan")
    actions = line(plan)
    button(actions, "My work", app.work)
    button(actions, "Preview task", lambda: app.plan(False))
    button(actions, "Review promise", app.check_promise)
    button(actions, "As task", lambda: app.preview_promise("task"))
    button(actions, "As goal", lambda: app.preview_promise("goal"))
    button(actions, "Dismiss", app.dismiss_promise)
    actions = line(plan)
    button(actions, "Focus 25 min", lambda: app.set_focus(25))
    button(actions, "End focus", lambda: app.set_focus(0))
    app.focus_suggestion = suggestion()
    app.focus_tick = 0
    app.suggested_until = 0
    app.category_enabled = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        actions,
        text="Suggest focus from the active app while visible",
        variable=app.category_enabled,
    ).pack(side="left", padx=5)

    life = tab("Journal & life")
    actions = line(life)
    button(actions, "Journal", app.journal)
    button(actions, "Preview journal entry", lambda: app.plan(True))
    button(actions, "Life review", app.life)
    app.items = ttk.Combobox(life, state="readonly")
    app.items.pack(fill="x", padx=3)
    app.items.bind("<<ComboboxSelected>>", app.open_entry)

    tools = tab("Tools")
    actions = line(tools)
    for label, command in [
        ("Calendar", app.temporary),
        ("Desktop", app.station),
        ("Study", app.study),
        ("Image", app.picture),
        ("Talk through code", app.debug_selection),
    ]:
        button(actions, label, command)
    ttk.Label(tools, text="Select a conversation to work in its scope.", style="Muted.TLabel").pack(
        anchor="w", pady=3
    )

    modes = tab("Modes & inbox")
    actions = line(modes)
    for mode in ("home", "work", "public", "auto"):
        button(actions, mode.title(), lambda m=mode: app.update_mode(selected=m))
    button(actions, "Pause", lambda: app.update_mode(paused=True))
    button(actions, "Resume", lambda: app.update_mode(paused=False, enabled=True))
    button(actions, "Check mode", lambda: app.update_mode(refresh=True))
    actions = line(modes)
    button(actions, "Inbox", app.outreach_inbox)
    for label, operation in [
        ("Not today", "today"),
        ("Stop topic", "stop"),
        ("Resume topic", "resume"),
    ]:
        button(actions, label, lambda op=operation: app.outreach_topic(op))

    # Pack the composer against the bottom so a short screen never hides the stop/send controls.
    footer = ttk.Frame(body)
    footer.pack(side="bottom", fill="x")
    ttk.Label(footer, textvariable=app.state, style="Accent.TLabel", wraplength=700).pack(
        anchor="w", pady=(6, 0)
    )
    app.input = text_box(footer, 3)
    app.input.pack(fill="x", pady=(6, 5))
    actions = line(footer)
    button(actions, "Send", app.send, True)
    button(actions, "Confirm shown preview", app.confirm)
    ttk.Label(actions, text="Review before sending", style="Muted.TLabel").pack(side="right")
    output = ttk.Frame(body)
    output.pack(fill="both", expand=True, pady=(4, 0))
    app.viewer = text_box(output, 5)
    app.viewer.configure(state="disabled")
    scroll = ttk.Scrollbar(output, orient="vertical", command=app.viewer.yview)
    app.viewer.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    app.viewer.pack(fill="both", expand=True)
    app.promise_card = app.topic_mode = None
    root.bind("<Control-l>", lambda _: app.input.focus_set())
    root.bind("<Control-comma>", lambda _: app.toggle_account())
