# Windows actions

The Windows owner controls one local test folder for one scope. The API cannot browse the machine. The desktop signs into the owner API, asks to share a specific root and polls for a closed set of actions. No incoming listener, shell, model tool or Windows service session is introduced. Both the requesting device and the original Windows login must still be valid. Use ADA_STATION_ENABLED only in an isolated installation. A lost grant requires enrollment again.

| Action | Requirement |
|---|---|
| Find names, search approved text, summarize one text file | Direct input inside the selected grant. Return temporary text to the requesting session. |
| Show an inert file or open the pinned calculator | Explicit enrollment and a private unlocked display. Uncertain displays require review. Locked displays never launch. |
| Open a workspace | An exact tap on the current effect preview. No project startup hooks, service startup or dependencies. |
| Change files, send, delete, upload, transfer or disclose outside ADA | No adapter here can perform these operations. A future adapter would require complete contents, destination, side effects and a tap. |
| Generic command, elevation, secret store, credential, security change, arbitrary link or plugin | Refused before extraction. A tap cannot override this. |

A desktop enrollment lasts at most 30 minutes with a 15-second liveness check. Jobs expire within 90 seconds. An opaque encrypted receipt records each reserved operation. The server keeps relative inputs only in memory. A new grant cannot recover a previous pending action. The agent's existing read-only approval mechanism is unchanged.

## Read a shared folder

Use a dedicated folder of invented UTF-8 .txt and .md files on local NTFS. Do not include personal, synced, security, system, backup or credential data. On the signed-in [Windows owner client](../apps/desktop-voice/README.md), select a conversation, choose Desktop, select only the needed actions, choose a folder and confirm. The helper panel must stay open. On Android open Windows actions from Settings and select the same scope. Use a short name or text query, or type an exact case-sensitive path such as notes/Example.txt. Select Summary for up to three short leading sentences. This is a local extract, not a generated conclusion. Suspicious names, unprintable text, invalid encodings and common secret patterns are rejected. These checks cannot identify every sensitive note. Never share an unreviewed folder.

The Windows client accepts a fixed drive only. It [opens each component](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) without following [reparse points](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-points), holds ancestors against rename, verifies the [final path](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfinalpathnamebyhandlew) and compares [file identities and link count](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/ns-fileapi-by_handle_file_information). It rejects alternate [data streams](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-findfirststreamw), long or ambiguous names and files above 64 KiB. One search visits at most 256 entries and returns at most 12 names. It validates even a name match with a bounded local read. There is no persistent index. Partial output does not prove absence.

Only the requesting login can fetch text once. After a lost response use the operation status if available. Stop sharing to revoke the grant. Cancel clears a queued operation. A lost helper response may produce an unknown outcome. The closed desktop stops polling even if offline revocation fails. Revoke an orphaned grant from Android before enrolling again.

## Visible actions

Enable these separately at enrollment. The desktop must be interactive, unlocked and running unelevated. The private display choice permits a direct request for View or Calculator. A shared display cannot show a document or workspace. A calculator on a shared display requires a separate preview. The calculator path is fixed to the system directory and its local executable digest is pinned at enrollment. The launcher supplies no command line arguments, shell or project working directory. It requests a launch and cannot establish that an operating-system application displayed successfully. A missing or changed executable blocks it.

Workspace always requires a tap. It opens a local ADA editor and lists up to 12 approved names from the selected folder. The empty scratch area is discarded on close. No project state loads or writes. Start no hooks, terminals, code or services. This is the bounded workspace preset. Use the folder label and version in the preview to check the target. View displays the exact inspected text without a link handler. Close the sharing panel or lock Windows to clear its child windows.

One minute is the maximum review time. A tap is valid for one operation, desktop session, origin session, grant, action, target version and description of effects. The helper checks the target again, spends a final permit, then displays it locally. A screen can lock between the last check and output. The operating system can also defer a launch. On any uncertainty, check the desktop yourself. The server never retries a launch automatically. An operation that outlives its volatile state resolves to a known terminal receipt or unknown on the next status read.
