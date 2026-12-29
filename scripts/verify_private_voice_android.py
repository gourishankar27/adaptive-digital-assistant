"""Phase32 real HTTP/Keystore/restart flow in a separate validation APK."""

import argparse
import os

from verify_password_android import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True)
    parser.add_argument(
        "--suite",
        choices=("long", "shared-session", "password", "wake-session", "continuous"),
        default="long",
    )
    args = parser.parse_args()
    os.environ["ADA_WEB_TEST_VOICE_FIXTURE"] = "1"
    if args.suite == "wake-session":
        os.environ["ADA_SESSION_ACCESS_SECONDS"] = "60"
    emulator = args.device.startswith("emulator-")

    if args.suite == "continuous" and not emulator:
        parser.error("Use a fresh x86_64 emulator with host microphone input disabled")
    native = args.suite in {"wake-session", "continuous"}
    arguments = {"adaTestOrigin": "http://127.0.0.1:19822"}
    if args.suite == "continuous":
        arguments["adaSilentEmulator"] = "yes"

    def grant_virtual_audio_permissions(command):
        # The existing foreground wake indicator needs notification permission
        # on API 33+. This disposable app has no proactive notification opt-in.
        package = "dev.ada.validation.privatevoice.debug"
        command("shell", "pm", "grant", package, "android.permission.RECORD_AUDIO")
        if args.suite == "continuous":
            return
        if int(command("shell", "getprop", "ro.build.version.sdk").stdout.strip()) >= 33:
            command("shell", "pm", "grant", package, "android.permission.POST_NOTIFICATIONS")

    run(
        args.device,
        package="dev.ada.validation.privatevoice.debug"
        if native
        else "dev.ada.validation.voicehttp32.debug",
        test_class="dev.ada.assistant."
        + {
            "long": "LongVoiceUiHttpTest",
            "continuous": "LongVoiceUiHttpTest",
            "shared-session": "SharedPasswordSessionHttpTest",
            "password": "PasswordLoginUiHttpTest",
            "wake-session": "SharedWakeSessionHttpTest",
        }[args.suite],
        stages={
            "long": (
                "checkpointPersistsExactGeneratedSegmentsWithoutSending",
                "recoveredStoryNeedsContextAndExplicitSendThenPreservesLineage",
            ),
            "shared-session": (
                "sharedRotationThenUnknownOutcomeIsDurable",
                "consumedSecretAfterProcessDeathNeverReturnsToHttp",
            ),
            "password": None,
            "continuous": ("bundledMicStaysActiveThroughSilence",),
            "wake-session": ("backgroundWakeRenewsThenRemoteRevocationStopsIt",),
        }[args.suite],
        fixture_bearer=args.suite in {"long", "continuous"},
        physical_model=None if emulator else "SM-S721U1",
        before_stage=grant_virtual_audio_permissions if emulator and native else None,
        instrumentation_arguments=arguments,
        stage_timeout=180 if args.suite == "wake-session" else 120,
    )
