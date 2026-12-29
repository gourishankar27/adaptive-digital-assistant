"""Emulator-only check of what follows a detected "Hello Ada". Uses no microphone audio."""

import argparse
import json
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "dev.ada.validation.privatevoice.debug"
REVIEW = f"{PACKAGE}/dev.ada.assistant.PrivateVoiceReviewActivity"
MAIN = f"{PACKAGE}/dev.ada.assistant.MainActivity"
LISTENING, HEARD, OFF = 3201, 3206, 3205
NATIVE = (
    "feminineNeuralVoiceProducesBoundedAudioAndRecognizesHelloAda",
    "validationProfilesDecodeIdenticalSyntheticFramesWithoutRearming",
    "publicKeywordPositiveAndConfusableNegativeSet",
    "unreachableServerKeepsListeningUntilTheVerifiedExpiryThenSaysSo",
)


class Phone:
    def __init__(self, device):
        if not re.fullmatch(r"emulator-\d+", device):
            raise SystemExit("This check installs an app, so it runs on an emulator only")
        self.adb = [
            str(Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk/platform-tools/adb.exe"),
            "-s",
            device,
        ]
        for prop in ("ro.kernel.qemu", "sys.boot_completed"):
            if self.shell("getprop", prop).strip() != "1":
                raise SystemExit("Select a booted emulator")

    def run(self, *args, timeout=60, check=True):
        return subprocess.run(
            [*self.adb, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=check,
        ).stdout

    def shell(self, *args, **options):
        return self.run("shell", *args, **options)

    def tap(self, label):
        for _ in range(4):
            self.shell("uiautomator", "dump", "/sdcard/ada-view.xml", check=False)
            text = self.run("exec-out", "cat", "/sdcard/ada-view.xml", check=False)
            try:
                nodes = ET.fromstring(text[text.find("<?xml") :]).iter("node")
            except ET.ParseError:
                nodes = ()
            for node in nodes:
                if node.get("text", "").casefold() == label.casefold():
                    left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
                    self.shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
                    return
            self.shell("input", "swipe", "500", "1500", "500", "700")
            time.sleep(1)
        raise RuntimeError(f"Button not found: {label}")

    def front(self):
        found = re.search(
            r"topResumedActivity=.*? (\S+/\S+) ", self.shell("dumpsys", "activity", "activities")
        )
        return found.group(1).replace("/.", "/") if found else ""

    def notices(self):
        """Text of each posted ADA notification, by id."""
        dump = self.shell("dumpsys", "notification", "--noredact")
        rows = {}
        for block in re.split(r"(?=NotificationRecord\()", dump):
            head = re.match(r"NotificationRecord\(\S+ pkg=(\S+) .*? id=(\d+) ", block)
            text = re.search(r"android\.text=String \((.*?)\)\n", block)
            if head and head.group(1) == PACKAGE and text:
                rows.setdefault(int(head.group(2)), text.group(1))
        return rows

    def allow_opening(self, allowed):
        mode = "allow" if allowed else "deny"
        self.shell("appops", "set", PACKAGE, "SYSTEM_ALERT_WINDOW", mode)

    def arm(self):
        # Clear-top and single-top: return to the same review screen under ADA's main screen.
        self.shell("am", "start", "-W", "-f", "0x34000000", "-n", REVIEW)
        time.sleep(1)
        self.tap("Stop wake listening")
        time.sleep(1)
        self.tap("Arm public Hello Ada test")
        for _ in range(40):
            if self.notices().get(LISTENING, "").startswith("Listening locally"):
                return
            time.sleep(0.5)
        raise RuntimeError(f"Hello Ada did not start listening: {self.notices()}")

    def rehearse(self, after_tap):
        """Fires one detection 20 seconds after the tap, past Android's recently-used allowance."""
        self.arm()
        self.tap("Rehearse a detection in 20 seconds")
        started = time.monotonic()
        after_tap()
        time.sleep(max(0, 24 - (time.monotonic() - started)))
        return self.front(), self.notices()


def native(phone):
    failures = []
    for name in NATIVE:
        output = phone.shell(
            *("am", "instrument", "-w", "-r", "-e", "class"),
            f"dev.ada.assistant.PrivateVoiceNativeTest#{name}",
            f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner",
            timeout=300,
            check=False,
        )
        passed = "OK (1 test)" in output and "INSTRUMENTATION_STATUS_CODE: -4" not in output
        extra = re.findall(r"INSTRUMENTATION_STATUS: ((?:synthetic|near)_\w+=\S+)", output)
        print(("PASS " if passed else "FAIL ") + name, *sorted(set(extra)))
        if not passed:
            failures.append(name)
            print(output[-1500:])
    return failures


def expect(failures, name, state, *, opened, line, popup):
    front, notices = state
    problems = []
    if (front == MAIN) != opened:
        problems.append(f"front was {front}")
    if line not in notices.get(LISTENING, ""):
        problems.append(f"line was {notices.get(LISTENING)!r}")
    if (HEARD in notices) != popup:
        problems.append(f"pop-up shown: {HEARD in notices}")
    print("FAIL" if problems else "PASS", name, *problems)
    failures.extend([name] if problems else [])


def launches(phone):
    failures = []
    open_ada = ("am", "start", "-W", "-n", MAIN)
    settings = ("am", "start", "-W", "-a", "android.settings.SETTINGS")

    def home():
        phone.shell("input", "keyevent", "HOME")

    def leave_ada():
        phone.shell(*open_ada)
        home()

    phone.allow_opening(False)
    state = phone.rehearse(home)
    expect(failures, "home, not allowed", state, opened=False, line="tap to open ADA", popup=True)
    phone.allow_opening(True)
    state = phone.rehearse(home)
    expect(failures, "home, allowed", state, opened=True, line="ADA opened", popup=False)
    state = phone.rehearse(lambda: (home(), phone.shell(*settings)))
    expect(failures, "another app, allowed", state, opened=True, line="ADA opened", popup=False)
    state = phone.rehearse(lambda: phone.shell(*open_ada))
    expect(failures, "ADA already open", state, opened=True, line="ADA was open", popup=False)
    state = phone.rehearse(leave_ada)
    expect(failures, "ADA left running", state, opened=True, line="ADA opened", popup=False)
    copies = len(
        re.findall(
            r"\* Hist\s+#\d+: ActivityRecord\{\S+ u0 " + re.escape(MAIN),
            phone.shell("dumpsys", "activity", "activities"),
        )
    )
    print("PASS" if copies == 1 else "FAIL", "copies of ADA's screen:", copies)
    return failures + (["ADA's screen was stacked"] if copies != 1 else [])


def locked(phone):
    """A throwaway PIN gives the emulator a real lock screen; it is removed afterwards."""
    failures = []
    phone.allow_opening(True)
    phone.shell("locksettings", "set-pin", "1234")

    def power():
        phone.shell("input", "keyevent", "POWER")

    def lock():
        power()
        time.sleep(3)
        phone.shell("input", "keyevent", "WAKEUP")

    def unlock():
        phone.shell("input", "keyevent", "WAKEUP")
        phone.shell("wm", "dismiss-keyguard")
        time.sleep(1)
        phone.shell("input", "text", "1234")
        phone.shell("input", "keyevent", "ENTER")
        time.sleep(2)

    def showing():
        return "isKeyguardShowing=true" in phone.shell("dumpsys", "window")

    def vibrations():
        return phone.shell("dumpsys", "vibrator_manager").count(f"usage: NOTIFICATION | {PACKAGE}")

    try:
        for name, enter in (("locked, screen on", lock), ("locked, screen off", power)):
            if showing():
                unlock()
            before = vibrations()
            front, notices = phone.rehearse(enter)
            awake = "mWakefulness=Awake" in phone.shell("dumpsys", "power")
            # The activity under the lock screen stays the review screen, never ADA's main screen.
            expect(
                failures,
                name,
                (front, notices),
                opened=False,
                line="unlock and open ADA",
                popup=False,
            )
            reached = showing() and awake == (name == "locked, screen on")
            buzzed = vibrations() > before
            print(
                "PASS" if reached and buzzed else "FAIL", f"lock state {reached}, vibrated {buzzed}"
            )
            if not (reached and buzzed):
                failures.append(name + " state")
    finally:
        unlock()
        phone.shell("locksettings", "clear", "--old", "1234", check=False)
    return failures


def restart(phone):
    """Android restarts the service after ending the process; that must be visible."""
    phone.shell("am", "force-stop", PACKAGE)
    switch = "<?xml version='1.0' encoding='utf-8' standalone='yes' ?><map><boolean name=\"always_listen\" value=\"true\" /></map>"
    subprocess.run(
        [
            *phone.adb,
            *("shell", "run-as", PACKAGE, "sh", "-c"),
            "'mkdir -p shared_prefs; cat > shared_prefs/ada-hello-ada.xml'",
        ],
        input=switch,
        text=True,
        check=True,
        timeout=20,
    )
    phone.arm()
    phone.shell("input", "keyevent", "HOME")
    time.sleep(3)
    phone.shell("run-as", PACKAGE, "kill", "-9", phone.shell("pidof", PACKAGE).strip())
    for _ in range(45):
        time.sleep(2)
        if OFF in phone.notices():
            print("PASS notice after the process ended:", phone.notices()[OFF])
            return []
    print("FAIL no notice within 90 seconds after the process ended", phone.notices())
    return ["restart notice"]


PARTS = {"native": native, "launches": launches, "locked": locked, "restart": restart}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True)
    parser.add_argument("--part", choices=PARTS, action="append")
    args = parser.parse_args()
    phone = Phone(args.device)
    apks = ROOT / "apps/android/app/build/outputs/apk"
    for folder, expected in (("debug", PACKAGE), ("androidTest/debug", PACKAGE + ".test")):
        metadata = json.loads((apks / folder / "output-metadata.json").read_text(encoding="utf-8"))
        if metadata.get("applicationId") != expected:
            raise SystemExit("Build the separate validation application ID first")
    phone.run("install", "-r", str(apks / "debug/app-debug.apk"), timeout=400)
    phone.run("install", "-r", "-t", str(apks / "androidTest/debug/app-debug-androidTest.apk"))
    for permission in ("RECORD_AUDIO", "POST_NOTIFICATIONS"):
        phone.shell("pm", "grant", PACKAGE, "android.permission." + permission)
    failures = []
    for name, part in PARTS.items():
        if not args.part or name in args.part:
            failures += part(phone)
    fatal = phone.run("logcat", "-d", "-b", "crash", check=False)
    crashes = fatal.count(f"Process: {PACKAGE}")
    print("app crashes logged:", crashes)
    if failures or crashes:
        raise SystemExit("Failed: " + ", ".join(failures or ["app crash"]))
    print("All selected Hello Ada checks passed")


if __name__ == "__main__":
    main()
