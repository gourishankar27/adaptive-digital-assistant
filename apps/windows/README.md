# ADA for Windows

[Chat library, groups, Private, Incognito and deletion](../../docs/CONVERSATION-LIBRARY.md)

A desktop app that stays by the clock. It is a client of your running ADA server, like the phone
app. It does not contain a second ADA, and it never talks to the database or a model directly.

## Open it

1. Build it once: run `./build.ps1` in this folder. The app is written to `dist/windows/ADA.exe`
   at the top of the repository, which Git ignores.
2. Open `ADA.exe`. It needs the .NET 10 Desktop Runtime.
3. Press **Find** to look for ADA on this PC, or type the same address your phone uses.
4. Sign in with the same username and password as your phone.

Closing the window keeps ADA running by the clock. To end it, right-click the icon and choose
**Quit ADA**. Windows may first put the icon behind the small arrow. Drag it next to the clock to
keep it visible.

| Do this | To |
| --- | --- |
| Click the icon, or press Ctrl+Alt+A | Open quick ask from any app |
| Double-click the icon | Open the full window |
| Press Enter, or Shift+Enter | Send, or start a new line |
| Press Ctrl+N, or Ctrl+1 to Ctrl+4 | Start a chat, or switch pages |

**Start with Windows** is off until you turn it on in Settings or from the icon's menu. It adds one
entry for your Windows account and removes it again when you turn it off.

## What it does

- **Chat** shows answers as they are written, with Stop, Try again and the sources behind an answer.
  An answer that was still being written when the app closed is picked up again.
- **Today** lists tasks and goals, sets Home, Work or Public, and starts a focus period.
- **Memory** shows what ADA remembers and asks before anything new is remembered.
- **Journal** shows the exact file before it is saved on the ADA laptop.
- **Read aloud** speaks an answer in ADA's voice. Use the speaker button
  under an answer, or turn on **Read answers aloud** in Settings to hear each new answer while the window is
  open. It is off at first. Reading stops when Windows locks, when you move to another chat and when you
  ask something new. The button is available when either Breeze is ready or [Brooklyn is installed](../../ops/speech-runtime/README.md#brooklyn-adas-voice).
- **Speak with Breeze** is on by default when your signed-in ADA server offers [Breeze](../../ops/speech-runtime/README.md#breeze-on-the-laptop).
  Your desktop and phone share one engine on that server. Windows sends the text to be spoken over the
  authenticated ADA connection and plays the incoming audio. Turning the switch off affects only this PC.
  During startup, while another device is speaking or if Breeze fails before playback starts, Windows reads
  the answer locally with Brooklyn if installed. If sound cuts out partway through, use the speaker button
  to replay the answer. Stop, lock and sign-out cancel playback and any pending fallback.
- **Speak your message** is the microphone in the message box. Press it, talk, and the words appear while you
  speak. Press it again, press Enter, or stay quiet for five seconds to end. Nothing is sent until you
  press Send, so you can correct the words first. ADA then answers aloud; **Answer aloud when I speak** in
  Settings turns that off. The microphone also closes when the window is hidden or minimized, when you open
  another chat and when Windows locks. A recording ends after five minutes. It stays in memory on this PC
  and is never saved or sent. [Install the listening model](../../ops/speech-runtime/README.md#listening-on-the-laptop)
  once; without it there is no microphone. English only.
- **Settings** also lists what your server has switched on. Anything off says so.

"Hello Ada" is not part of this app. Neither are calendar questions; ask those on the phone. Editing or replacing a memory that conflicts
with an older one, reminder rules and connected accounts are still done in the phone app.

## Privacy and sign-in

- Windows Credential Manager holds one renewal token for each server. The password is never saved.
  The short-lived access token stays in memory.
- A renewal token works once. The app checks that ADA is running before it spends one, so starting
  Windows before ADA does not sign you out. If the connection breaks during the renewal itself, the
  app asks for the password instead of sending the same token twice.
- Locking Windows clears private text from the app. Unlocking loads it again.
- The window is hidden from screenshots and screen sharing until you allow it in Settings.
- Notifications never contain private text. The app writes no log.
- Notices use the Windows notification center. While Do not disturb is on, Windows keeps ordinary notices
  there without a banner. Reminders still appear if Windows allows them under **Set priority notifications**.
  To name itself there, ADA adds one entry for your Windows account and a small picture in its settings folder.
- `%LOCALAPPDATA%\ADA Desktop` holds only settings: the address, window size and choices, its picture, and the
  identifier of the last open chat.
- For local voices and recognition, Windows looks for `Brooklyn` and `Parakeet` beside the app or its parent
  folders, then for `voice` and `listening` in the app's data folder. Configure `ADA_BREEZE_FOLDER` on the server.
- Addresses must use HTTPS. Plain HTTP works only for this same PC. Database and model ports are
  refused.

## Layout

| Folder | Contents |
| --- | --- |
| `src/Ada.Client` | Connection, sign-in, live answers and typed routes. No Windows code |
| `src/Ada.Desktop/Shell` | Clock icon, shortcut, startup, Credential Manager, settings file |
| `src/Ada.Desktop/Voice` | Brooklyn, Breeze and Parakeet: the pinned files, their libraries, the sound output, the microphone and what is worth reading |
| `src/Ada.Desktop/Models` | What each page shows and does |
| `src/Ada.Desktop/Views` | WPF pages, the orb and the shared theme |
| `tests/Ada.Client.Tests` | Checks for the parts above, without a network |

The app uses WPF and has no third-party runtime packages. The voice and listening libraries are separate and load only when they match their pinned hashes. The .NET 10 SDK builds the client for Windows x64. The build script restores the solution in locked mode. Use `./build.ps1 -Test` to run tests before packaging. The single-file publish setting belongs to the desktop project so publishing leaves the client library lock file unchanged.

## Check it without your real ADA

```powershell
dotnet restore Ada.Windows.slnx --locked-mode
dotnet test Ada.Windows.slnx --no-restore
```

`scripts/windows_test_server.py` runs a separate ADA on this PC with invented content, a scripted
model and a new SQLite file. Start it from the repository's Python environment with a throwaway
password of your choice, then use a separate profile so your own sign-in and settings stay apart:

```powershell
$env:ADA_WINDOWS_TEST_PASSWORD = Read-Host "Throwaway password"
python scripts/windows_test_server.py --port 18770
dist/windows/ADA.exe --profile test
```

The username is `sam` and the address is `http://127.0.0.1:18770`.

## Check the desktop in isolation

After a locked .NET restore in apps/windows, use the repository Python environment
at the root and run `python scripts/check_windows_fixture.py --output ../ada-check-01`.
Choose a new output directory outside the checkout. This needs a Windows session.
The command creates an off-screen WPF window, signs in with invented accounts, exercises
the views, simulates an app lock, restarts the test server and repeats the checks.
Only synthetic renders remain in the output directory. The database and credentials
are temporary. A 192 DPI render checks drawing quality, not a live monitor transition.

The isolated client accepts only its own loopback fixture, an alphanumeric
`AdaTest` profile with a unique suffix and a matching server identity. The ordinary
app still starts with no arguments or with `--tray`. The isolated path skips the
daily window, startup registration, system tray, credential store and audio workers.
No system lock, real voice, installed application or personal account is needed.
