# Chat library on Android and Windows

Open **Chat library** on the chat home screen. The same ADA account and server show the same saved conversations and groups. The existing chat composer still starts ordinary chats.

| Start with | What ADA can read | What ADA saves |
|---|---|---|
| Normal | The conversation and sources allowed by your settings | Ordinary chat history and its usual reviewed memory workflow |
| Private | The current thread and approved memories in its memory space | An encrypted thread on the host. No new facts, coaching signals, tasks or training examples from that thread |
| Incognito | Only this temporary exchange | No saved thread, draft, replay record or memory. The exchange stays in this app's memory until ended, locked, signed out or lost with the process |

Private and Incognito accept text only. The dialog names the configured model provider. **The provider receives the prompt**, including previous turns and any approved facts used in Private. ADA cannot control provider retention, keyboard services or anything you copy elsewhere. Switch apps or minimize to hide the conversation. Use **End chat** on Android or **End conversation** on Windows to clear the temporary input and reply. Turning off the Android screen also ends Incognito. If ADA cannot verify the session, reconnect or end it. There is no automatic fallback to ordinary chat.

## Starting a chat on Android

On a server with the conversation library enabled, **New chat** opens a normal
chat right away. ADA supplies a timestamped title and creates a separate private
space. To use an existing space instead, select **Choose a space or customize
chat**, pick the space, then start a chat. A custom title and style are optional.
Existing conversations retain their saved prompt and profile.

With `ADA_ADAPTIVE_TONE=true` the current provider adjusts delivery on each
reply using the message and context already available to that chat. Explicit
corrections take priority. For example, ask for just one step, a detailed
explanation or a chance to vent. The provider can misread cues. This setting
adds no acoustic analysis, separate inference call, saved mood label or new
memory permission. The default for unconfigured servers is off.

## Managing spaces and documents on Android

A space (called a *scope* in the API) limits which documents and memories may
be used together. Automatically created spaces can outlive their original chat
because other conversations or saved material can still use them.

- In **Docs** or **Memory**, use **New space** to name a space and select it.
  **Manage spaces** filters the loaded names. Use **Load more spaces** to
  include older pages. Dates help distinguish repeated names.
- **Delete space** opens a review listing its chats, including Private chats,
  related memories and imported document versions. Cancel to keep it or
  remove items individually. For example, delete a chat separately if you
  want to keep a supported memory and its quote.
- **Delete document and all versions** removes the import from ADA, including
  indexed text. Original files outside ADA remain in place.
- A group, an active import, independent history, saved evidence or other
  dependencies can prevent removal. The review explains the blocker. Resolve
  it separately, then open a new review. A changed selection invalidates the
  previous confirmation. Both controls use the existing reviewed deletion
  switch, audit record and restore protections.

## Filing and memory

A saved chat belongs to at most one group. Use **Manage groups** on Android or the group controls in the Windows library to create a group. Enable **Share memory** for new chats that should use a common space. Review the displayed space when you start a conversation. Changing a group on another device can invalidate a first send. Review the destination and start in the correct space.

**Options** on a saved chat lets you file it in another group or start a Private chat using that chat's memory space. Moving an existing chat changes its filing only. Removing a group leaves its chats ungrouped. It preserves their scopes and memories.

## Removing chats

On Android, use **Delete** beside a normal chat or **Delete chat** from its
menu. This also works for a chat with no messages. Review the contents, then
choose **Delete permanently** to confirm. For Private chats or bulk cleanup,
open **Chat library** and follow these steps.

If the chat contains tool history, the Android review lists the number of
sessions, steps, approval decisions and receipts. Confirmation removes the
listed history and closes any outstanding approval requests without executing
them. A running tool blocks deletion. A change to a run or receipt requires a
fresh review. Clients without tool history review support cannot confirm this
type of deletion.

1. Search by title, group or local date range. Select one or several chats using the checkboxes. Android also supports long press. With a filter applied you can select all matches across pages and uncheck exceptions. A review supports up to 500 selected items.
2. Choose **Review deletion**. Check the actual titles, linked turns, saved work and memory quotes. ADA initially marks related memories for removal. Choose **Keep** to preserve the fact and the exact quoted evidence. Check whole-message and overlapping quotes carefully.
3. Review any affected replies and retries in other conversations. Update the preview after changing decisions. The selection freezes when the server creates the preview. A change to the reviewed data or an expired review requires another preview.
4. Confirm only when the preview is right. There is no undo. Reconnect other devices to clear their local copies. **Kept memories** lets you review and remove a retained fact later.

A separately saved goal keeps its wording and reminder when its source is detached. Independent documents, exports and provider records are outside chat deletion. ADA blocks confirmation for active work, unverifiable evidence, unsupported dependencies or corrections it cannot safely preserve. For example a Private reply using a source from a chat being removed may require reviewing both chats together. ADA never silently adds a second conversation to the selection.

## Host operation and recovery

- Keep one host worker. Use a verified backup and upgrade the isolated target to Alembic revision `0025`. Run `alembic check` before serving traffic. The API remains v1.
- Set `ADA_CONVERSATION_CONTROLS_ENABLED=true` for the library. Clients look for `ada-conversations-v1` in capabilities. Older hosts keep ordinary chat available. Clients never retry a protected turn on a saved ordinary route.
- `ADA_CONVERSATION_DELETION_ENABLED` controls confirmation separately. Both switches default to false. Enable confirmation only after testing the recovery process for the installation. Disabling the controls leaves committed deletion checks in force.
- The Windows host can set `ADA_CONVERSATION_LEDGER_DIRECTORY` to an owner-protected backup directory provisioned with its DPAPI-protected backup key. A pending marker protects the interval between the database commit and a verified, encrypted update to the independent deletion record. A status check or device sync retries interrupted publication. Keep backups and a current independently verified deletion record. A local duplicate on the same disk does not provide disaster recovery.
- Restore to an empty, quarantined target only. Verify the archive, the latest deletion record and the independent minimum before promotion. The recovery code replays supported decisions, verifies the exact preserved excerpts and rejects mismatched evidence. An old snapshot with insufficient evidence cannot be promoted. Existing archives can retain encrypted old bytes until rotated. Never serve a pre-deletion database directly.
- A review token lasts five minutes and requires the same signed-in session. The host never stores the review text in a deletion receipt. A completed operation can be checked by its operation ID. After a lost response, reconnect and check current state before beginning another review.

## Reproducing the joint check

Use a separate PostgreSQL instance with a disposable `ada_phase2_test` database and set `ADA_TEST_DATABASE_URL` for that process only. Restore the Windows solution in locked mode. Build the isolated Android packages from the repository root.

```powershell
dotnet restore apps/windows/Ada.Windows.slnx --locked-mode
./apps/android/gradlew.bat -p apps/android -PadaValidationApplicationId=dev.ada.validation.redesign assembleDebug assembleDebugAndroidTest
python scripts/verify_chat_library.py --device <emulator-id>
```

For authorized hardware also pass `--physical-model <expected-model>`. The harness checks the target application ID, uses a loopback test server, a random schema, a synthetic model and a temporary Windows profile, then removes the test apps and fixture. It needs no personal credentials.

The first stage also exercises one-tap chat creation, an empty chat deletion,
space creation, review cancellation, document import and removal, and space
removal across Docs and Memory. All test items belong to a synthetic account.

The four stages check shared groups, Private history and Incognito, a fresh sign-in after earlier deletions, a disconnected restart, and removal in both directions. Only the test app's USB loopback route and the test Windows client's HTTP handler are disconnected. A Private answer is held after the host commits it. The test releases the answer after Android removes the thread and Windows reconciles. Neither that answer nor the queued request may reappear. A draft in a different chat must survive. The server tests in `tests/test_chat_library.py` separately delay the provider itself. A confirmation attempted during generation must fail. Once the answer arrives, the old preview must still fail and the owner must review the changed conversation again.

### Windows lock and accessibility checks

The normal Windows suite tests delayed responses, automation names, keyboard focus eligibility and scrolling at an enlarged font size. The Android fixture checks Compose controls and labels. A disposable emulator can run the same fixture with a larger system font. Spoken screen-reader use requires separate observation.

For a real Windows session test, save all drafts in **every running ADA profile**. Locking Windows clears temporary conversations and drafts in those profiles. With the operator present, run the following from the repository root in a new PowerShell session.

```powershell
$env:ADA_TEST_SESSION_SWITCH = "1"
try {
    dotnet test apps/windows/Ada.Windows.slnx --no-restore --filter "FullyQualifiedName~LibraryWindowTests"
} finally {
    Remove-Item Env:ADA_TEST_SESSION_SWITCH
}
```

Wait for `waiting-for-session-switch.flag` in the Windows test output directory. Lock Windows, wait five seconds and unlock within three minutes. Tray commands are invoked through their application handlers. The test checks the actual system session event, the cleared transcript and draft, and Quick Ask after unlock. The independent Android screen-off test requires explicit opt-in and briefly turns off that device's display.
