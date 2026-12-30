"""Rehearse the two clients on the same disposable loopback PostgreSQL fixture."""

import argparse
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

from verify_password_android import run

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "dev.ada.validation.redesign.debug"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", required=True)
    parser.add_argument("--physical-model")
    options = parser.parse_args()
    if not os.environ.get("ADA_TEST_DATABASE_URL"):
        raise SystemExit("Use a disposable ada_phase2_test database.")
    adb = Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk/platform-tools/adb.exe"

    def read(*args):
        return subprocess.check_output(
            [str(adb), "-s", options.device, *args], text=True, timeout=20
        )

    if read("shell", "pm", "list", "packages", "--user", "0", PACKAGE).strip():
        raise SystemExit("The isolated validation package is already present.")
    if "tcp:19822" in read("reverse", "--list"):
        raise SystemExit("The device port is already in use.")

    password = secrets.token_urlsafe(32)
    os.environ.update(
        ADA_CONVERSATION_CONTROLS_ENABLED="true",
        ADA_CONVERSATION_DELETION_ENABLED="true",
        ADA_WEB_TEST_CURIOSITY_FIXTURE="1",
    )
    env = dict(os.environ, ADA_JOINT_FIXTURE_PASSWORD=password)
    env.pop("ADA_TEST_DATABASE_URL")
    env.pop("ADA_TEST_SESSION_SWITCH", None)
    env.pop("ADA_JOINT_SYNC_DIRECTORY", None)
    windows = [
        "dotnet",
        "test",
        "apps/windows/Ada.Windows.slnx",
        "--no-restore",
        "--filter",
        "FullyQualifiedName~LibraryWindowTests",
    ]
    with tempfile.TemporaryDirectory(prefix="ada-chat-sync-") as folder:
        sync = Path(folder)
        worker = None
        stage = 0

        def exchange(command):
            nonlocal worker, stage
            stage += 1
            if stage == 1:
                subprocess.run(windows, cwd=ROOT, check=True, env=env, timeout=120)
            elif stage == 2:
                command("shell", "am", "force-stop", PACKAGE)
                command("reverse", "--remove", "tcp:19822")
            elif stage == 3:
                # Only this package's loopback route is down. Leave device radios alone.
                command("shell", "am", "force-stop", PACKAGE)
                worker = subprocess.Popen(
                    [*windows, "--no-build"],
                    cwd=ROOT,
                    env=dict(env, ADA_JOINT_SYNC_DIRECTORY=folder),
                )
                deadline = time.monotonic() + 45
                while not (sync / "waiting").exists():
                    if worker.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("Windows did not reach the offline checkpoint")
                    time.sleep(0.1)
                command("reverse", "tcp:19822", "tcp:18423")
            else:
                (sync / "reconnect").touch()
                if worker is None or worker.wait(timeout=45):
                    raise RuntimeError("Offline reconciliation failed on Windows")

        try:
            run(
                options.device,
                physical_model=options.physical_model,
                fixture_bearer=True,
                fixture_password=password,
                package=PACKAGE,
                test_class="dev.ada.assistant.ConversationLibraryHttpTest",
                stages=(
                    "privateAndIncognitoStayOutOfNormalChat",
                    "readBackWindowsChanges",
                    "offlineRestartHidesSavedDrafts",
                    "reconnectReconcilesBeforeReopeningUnrelatedDraft",
                ),
                after_stage=exchange,
                instrumentation_arguments={
                    "adaTestOrigin": "http://127.0.0.1:19822",
                    "jointTest": "yes",
                },
            )
            if stage != 4:
                raise RuntimeError("Cross-device verification incomplete")
        finally:
            if worker is not None and worker.poll() is None:
                (sync / "reconnect").touch()
                worker.wait(timeout=45)


if __name__ == "__main__":
    main()
