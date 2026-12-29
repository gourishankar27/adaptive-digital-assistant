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