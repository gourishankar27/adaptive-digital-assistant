"""Optional Windows smoke check. Draw into a withdrawn window with a synthetic clock."""

import tkinter as tk

import desk_panel as p


def verify():
    now = 0
    root = tk.Tk()
    root.withdraw()
    try:
        panel = p.Panel(root, lambda: now)
        root.update_idletasks()
        assert "Disabled" in panel.readout.cget("text")
        assert root.tk.getboolean(panel.stop_button.cget("takefocus"))
        assert root.bind("<Escape>") and root.bind("<Unmap>")
        panel.arm_button.invoke()
        assert not panel.axis.armed
        panel.selector.set("Home · permitted")
        panel.arm_button.invoke()
        panel.targets[2].invoke()
        now = 160
        panel.axis.tick(now)
        panel.paint()
        old = panel.axis.angle
        assert old > 0 and len(panel.canvas.find_all()) > 25
        panel.stop_button.invoke()
        assert not panel.axis.armed
        assert panel.key is None and panel.axis.angle == old and panel.axis.reason == "stopped"
        panel.arm_button.invoke()
        root.event_generate("<Escape>")
        root.update()
        if panel.axis.armed:
            # Withdrawn windows receive no keyboard input. Exercise the registered callback.
            panel.stop(tk.Event())
        assert not panel.axis.armed and panel.axis.angle == old
        print(
            "Hidden controls, drawing, Escape binding and Stop passed",
            root.tk.call("info", "patchlevel"),
        )
        for reason, label in [
            ("sensor", "Sensor fault"),
            ("disconnect", "Disconnect"),
            ("restart", "Restart"),
        ]:
            panel.arm_button.invoke()
            panel.inject[label].invoke()
            assert panel.axis.reason == reason and panel.key is None
            panel.inject["Recover"].invoke()
            assert not panel.axis.armed
        panel.arm_button.invoke()
        panel.targets[0].invoke()
        panel.inject["Drop pulse"].invoke()
        now += 300
        panel.refresh()
        assert not panel.axis.armed and panel.axis.reason == "heartbeat"
        panel.inject["Recover"].invoke()
        assert not panel.axis.armed
        print("Hidden injected fault and recovery controls passed")
        panel.enable.invoke()
        panel.cue_menu.set("acknowledge")
        panel.arm_button.invoke()
        panel.targets[1].invoke()
        assert panel.axis.cue == "acknowledge" and "Acknowledge" in panel.readout.cget("text")
        panel.selector.set("Guests")
        assert not panel.axis.armed and panel.axis.cue == "neutral" and panel.key is None
        panel.selector.set("Home · noisy")
        panel.arm_button.invoke()
        panel.targets[2].invoke()
        assert panel.axis.armed and panel.axis.cue == "neutral"
        panel.selector.set("Work")
        assert not panel.axis.armed and not panel.axis.permitted
        print("Home, noise, guest and work controls passed")
    finally:
        root.destroy()


if __name__ == "__main__":
    verify()
