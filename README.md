# ADA · private development branch

**Clients** • [Android with Explore and continuous dictation](docs/INTERFACE-PREVIEW.md) • [ADA for Windows](apps/windows/README.md) • [Optional desktop voice and tools](apps/desktop-voice/README.md)

The Windows app stays in the notification area and opens Quick Ask with Ctrl+Alt+A. The Android preview can run alongside a previous installation. Both use the same authenticated server. The historical setup and release labels below describe the earlier build.

The Windows host owns the assistant and memory. Android and the Windows client use authenticated ADA APIs. Start with the [isolated setup](docs/release/SETUP.md) and [fictional demo](docs/release/DEMO.md). The [desk simulator](apps/desk-simulator/README.md) runs separately with no device connection.

**Validation only.** Keep this branch away from personal installations and data. The [checkpoint results](plans/RUN-PROGRESS.md) and [validation follow-up](plans/VALIDATION-FOLLOWUP.md) cover isolated database, browser, emulator and local model results. The tested models have no qualified winner. Follow the [owner checklist](plans/OWNER-TODO.md) for the remaining gates. The release label still identifies the private baseline. Publication remains [on hold](docs/release/RIGHTS.md).

**ASU inference.** The [server configuration guide](docs/ASU.md) covers ASU chat, voice transcripts, tools, structured memory and reviewed images. Selecting this provider sends normal prompts and their personal context to ASU automatically. The [synthetic results](plans/VALIDATION-FOLLOWUP.md#asu-inference) are separate from local GPU qualification.

- [Documentation index](docs/README.md)
- [v1.0 release scope and signing](docs/RELEASE-READINESS.md)
- [Release notes](CHANGELOG.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Actual checks, skips and remaining acceptance](plans/STATUS.md)

## Current versions

| Item | Current value |
|---|---|
| Personal release |1.0.0 candidate |
| Android version code |28 |
| API protocol |v1 — unchanged |
| Database migration | 0024 with 80 application tables |
| Encrypted Android journal | Up to 23, with older readers retained |
| Encrypted backup | v9 database-only and v10 managed, with [historical compatibility](docs/release/REVIEW.md#compatibility-and-recovery) |

Application version1.0 does not rename the API, migrations or journal versions.
Existing accounts, source trust, request IDs, snapshots and completed replay remain.

## Historical personal installation

The commands below describe the earlier private candidate. For this branch use the separate application IDs and test fixtures in the [developer guide](docs/release/SETUP.md). Never run the personal start or installation commands against validation data or use a personal database for rehearsal.

### Choose the right Android build

```powershell
# From the repository root; one-time public model preparation.
.\.venv\Scripts\python.exe scripts/prepare_private_voice.py --download

# Includes local continuous capture and Bella; stages a verified personal APK.
.\scripts\build-android.ps1 -Profile PersonalVoice
```

The staged APK is `dist/android/ada-1.0.0-personalvoice.apk`, debug-signed under
`dev.ada.assistant.debug`. Installation commands and signature-conflict handling
are in the [setup guide](docs/HOW-TO-USE-ADA.md#7-build-and-connect-the-android-app).
No build command automatically installs an APK.

`CoreDebug` excludes native speech. `CoreRelease` produces an **unsigned** standard
APK that must be signed before installation. Native Release remains blocked while
redistribution/device gates are open. Private voice is experimental: enable
**Long-form local recording** explicitly and inspect the recording-mode label.
The ordinary Android recognizer can stop on pauses and retains its60s limit.

### Laptop daily start

With Docker/PostgreSQL and Ollama running, use two PowerShell windows from the
repository root:

```powershell
# Window A — leave open.
.\scripts\start.ps1
```

```powershell
# Window B — leave open.
.\scripts\start-private-proxy.ps1
```

Tailscale Serve forwards private HTTPS to the loopback proxy. On this installation,
Android uses `https://ada.your-tailnet.ts.net`; the dashboard is at
`https://ada.your-tailnet.ts.net/admin/`. Use username/password sign-in.
`ada.your-tailnet.ts.net` is a placeholder; run `tailscale serve status` on the laptop
to see the real address. The [guide](docs/HOW-TO-USE-ADA.md) explains checks and first-time configuration.

### Historical release boundary

The earlier candidate passed its host checks. The remaining S24 FE long-microphone, post-fix locked-wake, lifecycle,
accessibility and extended resource checks were deferred by the owner. Native
speech distribution review also remains open. Optional research/PDF/automation
features retain their separate configuration and consent gates. Text-generation
on the phone remains disabled after quality trials; OCR is off.

Historical phase summaries and old setup commands moved to
[the archive](docs/archive/README.md). Historical validation evidence is preserved
in plans/STATUS.md and plans/WORKLOG.md. No public publication is implied by this
version label.
