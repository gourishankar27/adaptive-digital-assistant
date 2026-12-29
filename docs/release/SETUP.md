# Rehearse a local ADA checkout

This guide is for an isolated developer rehearsal. Read the [distribution hold](RIGHTS.md) first. The [personal installation guide](../HOW-TO-USE-ADA.md) describes the older private candidate. Its database and model examples are historical. Never reuse a personal service, active settings, account or database for validation.

## Toolchain and measured scope

The default rehearsal uses a deterministic fixture. For a separate development run with real inference, see [ASU setup and data handling](../ASU.md). Explicit session variables take precedence over the ignored host configuration.

| Layer | Evidence from this run | Still required |
|---|---|---|
| Windows x64 and Python | Windows build 10.0.26300, Python 3.12.10. A new virtual environment installed the applicable 43 pinned Windows packages from [requirements.lock](../../requirements.lock) without extra dependency resolution. | Another tester and a separate clean Windows account. The server lock pins versions without wheel hashes. Archive verified packages separately for offline reproduction. |
| Database | SQLite and isolated PostgreSQL 18 checks, populated upgrades, concurrency and native encrypted restore passed after a [test correction](../../plans/VALIDATION-FOLLOWUP.md). [Schema head](../../src/ada/schema.py) 0024. | Check matching server and client majors. Recovery on a second Windows account or host remains open. |
| Android | JDK 21.0.12.1, wrapper 8.13, AGP 8.11.1, Kotlin 2.2.21, SDK 36, build tools 35.0.0, min 26, target 36. | Emulator UI, physical usability, power and permission checks. Current APK is a validation build. |
| Web | Node 24.12.0, npm 11.6.2, [web lock](../../apps/admin-web/package-lock.json). | Eight Playwright checks passed with dedicated PostgreSQL. Rehearse independently before distribution. |
| Local inference | Default validation uses the deterministic fake provider. No network model credential. | [Model qualification](MODELS.md), real timing and hardware limits. Never advertise a fake response as an assistant benchmark. |

## Fresh loopback rehearsal

Use a new short, local, non-synchronized checkout path in a standard Windows account with a clean shell and no inherited ADA variables, user configuration files or running ADA services. Start PowerShell in the project root. Confirm the checkout contains only reviewed source, the installation path is new, the specified loopback port is free and the interpreter is Python 3.12.10. Do not reuse the folder for an upgrade. See the [Python venv reference](https://docs.python.org/3.12/library/venv.html).

```powershell
$demo = Join-Path ([System.IO.Path]::GetTempPath()) ("ada-check-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $demo -ErrorAction Stop | Out-Null
py -3.12 -m venv (Join-Path $demo 'venv')
$python = Join-Path $demo 'venv/Scripts/python.exe'
& $python -m pip --isolated --disable-pip-version-check install --only-binary=:all: --no-deps --index-url https://pypi.org/simple -r requirements.lock
& $python -m pip check
$env:PYTHONPATH = (Resolve-Path 'src').Path
$env:ADA_DATABASE_URL = 'sqlite:///' + (Join-Path $demo 'demo.db').Replace('\','/')
$env:ADA_PROVIDER = 'fake'
$env:ADA_CONSOLIDATION_WORKER_ENABLED = 'false'
$env:ADA_SCHEDULER_ENABLED = 'false'
$env:ADA_DELETION_WORKER_ENABLED = 'false'
& $python -m alembic heads
& $python -m alembic upgrade head
& $python -m alembic current
& $python -m alembic check
& $python -m ada.cli doctor
& $python -m pytest -q tests/test_release_identity.py tests/test_release_inventory.py
```

Check every exit code before continuing. The expected head is 0024 and doctor must identify the fake provider. That provider echoes test text. Use invented data only. No network inference, cloud API key, Google account or model download is needed.

For a fresh local owner only, capture the one-time bootstrap output in memory in a private interactive terminal. Do not display it or enable transcription. Use a disposable display label and login. Use unique validation credentials. The password command prompts twice without echo. The legacy credential is separate. For any lasting deployment keep it in protected local credential storage. This rehearsal discards it with the disposable database.

```powershell
$display = Read-Host 'Invented display label'
$login = Read-Host 'Invented validation login'
$issued = (& $python -m ada.cli create-user $display) | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$issued.user_id) { throw 'Owner not created' }
& $python -m ada.cli set-password $issued.user_id $login
if ($LASTEXITCODE -ne 0) { throw 'Password was not confirmed' }
Remove-Variable issued
& $python -m uvicorn ada.api:create_app --factory --host 127.0.0.1 --port 58124 --workers 1 --no-access-log
```

Keep this terminal open. In another shell check `Invoke-RestMethod http://127.0.0.1:58124/health/ready`. Expect ready and schema 0024. A 503 means stop and verify the isolated database. An unauthenticated request to /v1/me must fail with 401. A signed-in client must verify its server, owner and capabilities. Never forward PostgreSQL or Ollama.

## Android pairing and web checks

Use a separate disposable emulator with no personal accounts, a new validation ID and a debug APK. The installed test image here was API 37, with no API 26 image. The [API 37 follow-up](../../plans/VALIDATION-FOLLOWUP.md#android-api-37) passed after the initial launch restriction was lifted. The following is for an independently authorized device rehearsal. Substitute the exact serial of the running **emulator**. Do not enumerate or use any physical device. The [ADB reference](https://developer.android.com/tools/adb) describes serial selection and reverse forwarding.

```powershell
$env:ANDROID_SERIAL = Read-Host 'Validation emulator serial'
if ($env:ANDROID_SERIAL -notmatch '^emulator-[0-9]+$') { throw 'Emulator required' }
Push-Location apps/android
try {
    & .\gradlew.bat "-Pandroid.injected.device.serial=$env:ANDROID_SERIAL" '-PadaValidationApplicationId=dev.ada.validation.rehearsal' testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest
    if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
    & adb -s $env:ANDROID_SERIAL reverse tcp:58124 tcp:58124
    if ($LASTEXITCODE -ne 0) { throw 'Forwarding failed' }
    & adb -s $env:ANDROID_SERIAL install app/build/outputs/apk/debug/app-debug.apk
} finally { Pop-Location }
```

Verify the package is the separate validation build before signing in. Use the debug loopback root above. No subpath, query, fragment or saved personal profile. Check the owner label on both clients. Declining microphone, camera and other optional permissions must leave text available. Do not weaken certificate validation if sign-in fails. For separate private devices use a verified [private HTTPS origin](../PRIVATE-NETWORK-CONNECTIVITY.md). Match host, scheme and port before enrollment. Use one new credential per device if device enrollment is explicitly enabled. Revoke it from the owner controls before removing that device.

For the optional admin client run `npm ci`, `npm run contracts:check`, `npm run typecheck`, `npm run lint`, `npm test -- --run` and `npm run build` under apps/admin-web. The app uses authenticated server APIs, an exact HTTPS browser origin and a separate server-side admin grant. Never infer that grant from a login name. Do not point browser tests at the demo or personal service. A failed dedicated database gate is a blocked check.

## Upgrade and offboarding

1. Preserve the current installation and prior build. Stop intake, drain requests and inspect pending journal operations. Take a verified, encrypted backup with matching [PostgreSQL tools](https://www.postgresql.org/docs/18/app-pgdump.html), a current independent deletion ledger and protected configuration. Use the [managed restore procedure](../SECURITY-AND-OPERATIONS.md#managed-archive-version-10). SQLite is a disposable fixture only.
2. Rehearse on a new private database and an empty protected file target. Check the previous head, then upgrade the restored copy and run schema, owner, lock, replay, tombstone and recovery checks before considering a switchover. Never edit a released migration or run an older server against a newer schema.
3. On failure, stop the candidate. Restore the prior compatible build and verified isolated data with the current deletion floor. Re-enroll only after checking grants and quarantine. Never reinstate stale credentials, files, deleted people or expired consents. Keep all optional adapters off until accepted.
4. For offboarding, disable each source, review and confirm managed removal, revoke sessions, devices and connected authorizations, retire copies and check exports separately. Removing an app alone leaves server content. For this disposable rehearsal stop the loopback server, remove only its serial-specific reverse mapping, sign out and retire only its validation install, work folder, virtual environment and synthetic database. Verify the port is closed and no disposable account, stored secret, export or external copy remains. Never use this cleanup on a personal profile.
