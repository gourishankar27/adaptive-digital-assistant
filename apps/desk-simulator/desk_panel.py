"""Offline desktop exercise. No external input, persistence, or device control."""

import tkinter as tk
from dataclasses import replace
from math import cos, radians, sin
from time import monotonic_ns
from tkinter import ttk

from desk_axis import Axis, Context, Frame

INK = "#10242b"
SEA = "#007266"
PAPER = "#eff4f0"
MINT = "#70e2ba"
WHITE = "#ffffff"


HOME = Context(mode="home", private_space=True, delivery=True)
SCENES = {
    "No decision": Context(),
    "Home · permitted": HOME,
    "Home · noisy": replace(HOME, noisy=True),
    "Work": replace(HOME, mode="work"),
    "Public": replace(HOME, mode="public"),
    "Guests": replace(HOME, guests=True),
    "Focus": replace(HOME, focus=True),
    "Quiet hours": replace(HOME, quiet=True),
    "Call": replace(HOME, call=True),
    "Shared room": replace(HOME, shared=True),
    "Private hold": replace(HOME, sensitive=True),
    "Delivery denied": replace(HOME, delivery=False),
}


def clock():
    return monotonic_ns() // 1_000_000


def draw(c, axis):
    """A single rigid head on a plinth. Project a curved face onto the shell."""
    c.delete("all")
    w, h = c.winfo_width(), c.winfo_height()
    k = max(0.05, min(w / 700, h / 315))
    x, y = w * 0.5, h * 0.48
    angle = radians(axis.angle)
    color = MINT if axis.armed else "#b5c8cb"

    def oval(a, b, d, e, fill, outline="", width=1):
        c.create_oval(
            x + a * k, y + b * k, x + d * k, y + e * k, fill=fill, outline=outline, width=width * k
        )

    for i in range(-35, 36, 5):
        a = radians(i)
        c.create_line(
            x + 475 * k * sin(a),
            y + k * (470 * cos(a) - 387),
            x + 488 * k * sin(a),
            y + k * (483 * cos(a) - 387),
            fill="#527078",
            width=2 * k,
        )
        if i % 15 == 0:
            c.create_text(
                x + 511 * k * sin(a),
                y + k * (507 * cos(a) - 387),
                fill="#acc2c8",
                text=f"{i}°",
                font=("Segoe UI", max(8, round(11 * k))),
            )
    c.create_line(
        x + 423 * k * sin(angle),
        y + k * (418 * cos(angle) - 387),
        x + 477 * k * sin(angle),
        y + k * (472 * cos(angle) - 387),
        fill=color,
        width=4 * k,
    )
    oval(-117, 65, 117, 98, "#0a191d")
    oval(-91, 51, 91, 90, "#59757c")
    oval(-91, 46, 91, 81, "#b8cac9")
    oval(-44, 30, 44, 71, "#527078")
    oval(-110, -116, 110, 54, "#9eaea9")
    oval(-109, -118, 109, 47, "#e7ede3")
    oval(-87, -110, 48, -64, "#faf9f1")

    # Each sample lies on the same ellipsoid, then rotates around the vertical.
    def face(u, v):
        a = angle + radians(u)
        b = radians(v)
        return x + 110 * k * cos(b) * sin(a), y + k * (-34 + 83 * sin(b) + 11 * cos(a) * cos(b))

    pts = [face(52 * cos(radians(i)), 39 * sin(radians(i))) for i in range(0, 360, 5)]
    c.create_polygon(*pts, fill="#162d35", outline="#59757c", width=3 * k, smooth=True)
    for center in (-20, 20):
        if axis.cue == "acknowledge":
            points = [face(center + i, 0.11 * i * i - 5) for i in range(-9, 10)]
        elif axis.cue == "rest":
            points = [face(center + i, 5 - 0.03 * i * i) for i in range(-9, 10)]
        else:
            points = [face(center, v) for v in range(-10, 11, 2)]
        c.create_line(
            *points,
            width=max(1, (11 if axis.cue == "neutral" else 6) * k),
            fill=color,
            capstyle=tk.ROUND,
            smooth=True,
        )
    oval(-8, 58, 8, 63, SEA if axis.armed else "#405762")


class Panel:
    def __init__(self, root, now=clock):
        self.root = root
        self.now = now
        self.axis = Axis()
        self.key = None
        root.title("ADA   /   Desk simulator")
        root.configure(bg=PAPER)
        root.minsize(700, 660)
        top = tk.Frame(root, bg=PAPER)
        top.pack(fill="x", padx=20, pady=15)
        tk.Label(top, text="Desk simulator", font=("Segoe UI", 19, "bold"), bg=PAPER, fg=INK).pack(
            side="left"
        )
        self.stop_button = self.button(top, "Stop  ·  Esc", self.stop, "#ab3737")
        self.stop_button.pack(side="right")
        self.canvas = tk.Canvas(root, width=740, height=315, bg=INK, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.readout = tk.Label(root, bg=INK, fg=WHITE, font=("Segoe UI", 12, "bold"), pady=6)
        self.readout.pack(fill="x")
        choices = tk.Frame(root, bg=PAPER)
        choices.pack(pady=(12, 0))
        tk.Label(choices, text="Scenario", bg=PAPER, fg=INK, font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        self.scene = tk.StringVar(root, value="No decision")
        self.selector = ttk.Combobox(
            choices, state="readonly", values=tuple(SCENES), textvariable=self.scene, width=19
        )
        self.selector.pack(side="left", padx=7)
        self.consent = tk.BooleanVar(root, value=False)
        self.enable = tk.Checkbutton(
            choices,
            text="Allow expression",
            variable=self.consent,
            bg=PAPER,
            fg=INK,
            activebackground=PAPER,
            font=("Segoe UI", 11),
        )
        self.enable.pack(side="left", padx=5)
        self.cue = tk.StringVar(root, value="neutral")
        self.cue_menu = ttk.Combobox(
            choices,
            state="disabled",
            textvariable=self.cue,
            values=("neutral", "acknowledge", "rest"),
            width=14,
        )
        self.cue_menu.pack(side="left", padx=6)
        self.bar = tk.Frame(root, bg=PAPER)
        self.bar.pack(pady=(15, 5))
        self.arm_button = self.button(self.bar, "Arm", self.arm, SEA)
        self.arm_button.pack(side="left", padx=4)
        self.targets = []
        for label, value in (("Left  −30°", -30), ("Center", 0), ("Right  +30°", 30)):
            btn = self.button(self.bar, label, lambda n=value: self.point(n))
            btn.pack(side="left", padx=4)
            self.targets.append(btn)
        self.button(self.bar, "Two speakers", self.interrupt).pack(side="left", padx=4)
        tk.Label(
            root,
            text="Synthetic inputs only   /   No device attached   /   Tab and Space to operate",
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 10),
        ).pack(side="bottom", pady=(7, 12))
        root.bind("<Escape>", self.stop)
        root.bind("<Unmap>", self.hide)
        root.protocol("WM_DELETE_WINDOW", self.close)
        row = tk.Frame(root, bg=PAPER)
        row.pack(pady=5)
        self.inject = {}
        self.pulses = True
        for label, cmd in (
            ("Disconnect", self.axis.disconnect),
            ("Sensor fault", self.axis.sensor),
            ("Restart", self.axis.restart),
            ("Drop pulse", self.drop),
            ("Recover", self.recover),
        ):
            b = self.button(row, label, lambda f=cmd: self.inject_fault(f), "#38545b")
            b.pack(side="left", padx=4)
            self.inject[label] = b
        self._painted = None
        for v in (self.scene, self.consent, self.cue):
            v.trace_add("write", self.policy)
        self.refresh()
        self.pulse()

    def policy(self, *_):
        ctx = SCENES.get(self.scene.get(), Context())
        self.axis.set_context(replace(ctx, expressions=self.consent.get()))
        self.cue_menu.configure(state="readonly" if self.consent.get() else "disabled")
        self.paint()

    def pulse(self):
        if self.pulses and self.key is not None:
            self.axis.beat(self.key, self.now())
            self.paint()
        self.root.after(100, self.pulse)

    def drop(self):
        self.pulses = False

    def recover(self):
        self.axis.recover()
        self.pulses = True

    def inject_fault(self, action):
        action()
        self.paint()

    @staticmethod
    def button(parent, label, action, color=INK):
        return tk.Button(
            parent,
            text=label,
            command=action,
            bg=color,
            fg=WHITE,
            disabledforeground="#98abad",
            activebackground="#195e63",
            activeforeground=WHITE,
            font=("Segoe UI", 11, "bold"),
            padx=12,
            pady=7,
            relief="flat",
            highlightthickness=2,
            highlightcolor="#ce7009",
            takefocus=True,
        )

    def hide(self, event):
        if event.widget is self.root:
            self.stop()

    def close(self):
        self.stop()
        self.root.destroy()

    def stop(self, event=None):
        self.axis.stop()
        self.paint()

    def interrupt(self):
        self.axis.ambiguous()
        self.paint()

    def arm(self):
        if not self.axis.armed and self.pulses:
            self.key = self.axis.arm(self.now())
        self.paint()

    def point(self, yaw):
        now = self.now()
        self.axis.receive(
            Frame(self.key, self.axis.seq + 1, now, now + 2200, yaw, self.cue.get()), now
        )
        self.paint()

    def paint(self):
        a = self.axis
        if not a.armed:
            self.key = None
        state = (
            a.armed,
            a.angle,
            a.reason,
            a.cue,
            a.faulted,
            a.permitted,
            self.pulses,
            self.canvas.winfo_width(),
            self.canvas.winfo_height(),
        )
        if self._painted == state:
            return
        self._painted = state
        draw(self.canvas, a)
        flag = "Armed" if a.armed else "Disabled"
        self.readout.configure(
            text=f"{flag}     /     {a.reason.title()}     /     {a.cue.title()}     /     Yaw {a.angle:+05.1f}°"
        )
        interlocked = a.faulted or not self.pulses
        if not a.permitted:
            self.readout.configure(text="Disabled    /    Select a permitted Home scenario")
        if interlocked:
            self.readout.configure(text=f"{flag}   /   {a.reason.title()}   /   Recover before Arm")
        self.arm_button.configure(
            state="disabled" if a.armed or interlocked or not a.permitted else "normal"
        )
        for b in self.targets:
            b.configure(state="normal" if a.armed and not a.moving else "disabled")

    def refresh(self):
        self.axis.tick(self.now())
        self.paint()
        self.root.after(20, self.refresh)


if __name__ == "__main__":
    window = tk.Tk()
    Panel(window)
    window.mainloop()
