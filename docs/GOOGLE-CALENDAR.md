# Read-only Google Calendar connection

This section covers the original **terminal** reader for a personal Google account.
It uses the configured tool model. When [ASU](ASU.md) is selected, ASU receives
the question and the retrieved event details needed to answer it.

ADA can list calendars, list or search events, and read one event's details. It
cannot create, change, delete or send anything.

## Connect your account

You need the updated source, its Python environment and a configured model provider.

1. Open [Google's setup page for a personal desktop app](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true)
   with the Google account whose calendar ADA should read. Only the account that
   creates this app can sign in to it, and the app type cannot be changed later.
2. Choose a new project, name the client `ADA`, and keep **Desktop app** and **Use
   this client for an AI-powered agent** selected. Accept the terms and continue.
3. Download the client JSON file. Do not put it in the repository or share it.
4. In PowerShell at the repository root, use the real path of that file:

   ```powershell
   .\.venv\Scripts\ada.exe google connect "$HOME\Downloads\client_secret.json"
   ```

5. Approve both read-only calendar permissions in the browser, then check it:

   ```powershell
   .\.venv\Scripts\ada.exe google check
   .\.venv\Scripts\ada.exe google ask "What do I have tomorrow?"
   ```

`check` prints counts only. `ask` prints each calendar request it makes and the
answer. After connecting, delete the downloaded client file.

To stop access, run `ada.exe google disconnect`. It revokes the sign-in at Google and
deletes the local copy. If Google cannot be reached, it tells you to remove the app at
[your Google connections](https://myaccount.google.com/connections).

## Check the model

This uses 28 synthetic questions and never contacts Google:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_calendar_tools.py
```

It tests `ADA_OLLAMA_MODEL` or `ADA_ASU_TOOL_MODEL` according to the provider. A failed case shows what went wrong,
such as `wrong_period`. A custom model build can behave differently from the standard one.

## How access stays read-only

- **Permission:** sign-in requests only `calendar.calendarlist.readonly` and
  `calendar.events.readonly`. ADA revokes and refuses any grant that differs.
- **Tools:** ADA can call four named tools on Google's hosted Calendar MCP server.
  It stops if Google no longer marks one of them as read-only.
- **Storage:** the sign-in is encrypted for your Windows user under
  `%LOCALAPPDATA%\ADA\google`. It is not in the database, `.env`, logs or ADA backups.
- **Event text:** other people can write it, so the model is told to treat it as
  information. The model can still misread an event; no write tool exists here.
- Google receives the dates, search words or event ID that ADA looks up. The chosen
  inference provider receives the model prompt. The terminal reader saves nothing
  to ADA memory or history.

## Limits

- `calendar_events` reads up to 25 events per request and `calendar_search` up to 10,
  in the main calendar. Longer lists are marked incomplete.
- The legacy client drops the tool catalog after a provider reply. No data-bearing result may trigger a second lookup. The old three-call ceiling applies only to identical retries of an empty calendar list. Offline regression checks run with `scripts/evaluate_calendar_tools.py --boundary`.
- Meeting links and attachments are left out of what the model sees.

Google requires AI agents to use its MCP servers or command-line tool instead of its
REST APIs, with enforcement from 1 February 2027. See
[Google's MCP setup](https://developers.google.com/workspace/guides/configure-mcp-servers)
and [usage tiers](https://developers.google.com/workspace/guides/quota-pricing).

## If something fails

| Message | What to do |
| --- | --- |
| `google_storage_unavailable` before the browser opens | PowerShell may be blocking ADA's script. Run `Set-ExecutionPolicy -Scope Process RemoteSigned` in the same terminal and retry. |
| `google_access_rejected` | The client is probably not marked for an AI-powered agent. Create a new one with that box ticked. |
| `google_permission_missing` | Connect again and leave both permission boxes ticked. |
| `google_sign_in_expired` | Run `ada.exe google disconnect`, then connect again. |

## Scoped connected requests

The original terminal account stays separate. The connected service starts disabled. Its calendar grant is per authenticated ADA owner and scope and references an independently enrolled account ID. A voice request needs explicit inclusion in that grant. The server accepts a specific local day, IANA zone, number of days and optional literal filter before fetching anything. Change access to expand a grant. Start a fresh request to expand a query. The maximum is 31 days within roughly a year of today. A zone with an ambiguous or missing midnight needs clarification.

The only permitted continuation is a bounded token for the same [list events](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/list_events) request. Two pages of ten are the absolute ceiling. Each item must overlap the requested interval. The end date of an all-day event is exclusive. Late, stale or malformed responses cannot become a claim that a date is free. Source text has no executable tools, memory, URL fetch or speech path. An encrypted receipt can retain operation, status, origin and expiry. A separate encrypted marker records an accepted read for that grant revision. Provider content, questions and search terms are absent from both.

### Separate desktop enrollment

Leave this off until using a disposable validation account. The signed-in laptop user provisions an independent desktop client outside the repository. Use a dedicated empty Windows folder ending in `ADA-Workspace`, outside sync and backup trees. Set `ADA_WORKSPACE_ROOT` to that absolute directory for the operator and validation server. Set `ADA_CONNECTED_ENABLED=true` on the validation server. The account store uses a protected Windows directory and user-bound DPAPI with distinct owner and purpose context. Use a private interactive terminal and the isolated ADA HTTP loopback port. No password, token, path or email belongs on the command line.

Run `python scripts/connect_workspace.py connect calendar`. Add `--port PORT` when ADA is not on port 8000. Sign in with the ADA user name and password, then give the desktop client path, the Google address to connect and a generic local label. Only the password is hidden while typing. The tool signs in to ADA on this laptop only, keeps that session in memory and signs it out at the end. Verify the browser account. The enrolment checks the same ADA identity and epoch again before saving. ADA separately requests OpenID and verified email for account matching and only Calendar event read permission for the new read surface. The encrypted credential contains the Google subject. No address is used as an identity key. Use `disconnect` in place of `connect` to revoke and remove the binding. Check Google connections manually when revocation is unconfirmed. A second account requires a new binding and consent. Restore does not re-enable a grant.

The [desktop OAuth flow](https://developers.google.com/identity/protocols/oauth2/native-app) uses S256 PKCE and a loopback callback. [Google identity](https://developers.google.com/identity/openid-connect/openid-connect) is rechecked on refresh. Unlike the legacy terminal tool, the scoped adapter uses [Calendar MCP](https://developers.google.com/workspace/calendar/api/guides/configure-mcp-server) stateless discovery and the [July 2026 form protocol](https://developers.google.com/workspace/guides/mcp-elicitation) on every tool exchange. Every request, discovery included, carries the protocol version and client capabilities in `_meta` and repeats its method in the `Mcp-Method` header. A tool call also repeats the tool name in `Mcp-Name`. Google refuses requests without them. An incompatible advertised version, unsupported challenge, unexpected operation or unreadable response blocks the call. Only one-time allow or deny is supported. A second challenge stops. The protected provider state is bound in memory to the exact session, method and arguments. No downgrade or automatic approval. Review [quota and billing tiers](https://developers.google.com/workspace/guides/quota-pricing) before any real enrollment. A quota response stops the request. No paid tier or live account was used.

Synthetic tests cover credentials, access scope, expiry, swap, transport size, argument binding, revocation and failed enrollment. Actual scopes granted, provider annotations, challenges and organizational policy need independent confirmation before enabling a real connection.

### Temporary Calendar

On Android use the message menu → Temporary Calendar, or Settings → Temporary Calendar, then select a scope. On Windows select a chat and choose Temporary. Enable typed reads alone or add voice. Both clients offer seven days per request for a 30-day grant. Choose a date and time zone. Typing a filter restricts the current window. The Android voice button accepts today or tomorrow and shows the result silently. Windows listens for the specific request to check the selected day. No background listening starts here. A Google form shows plain provider text with Allow once or Deny once, separate from ADA access. Stop, leave or lock to clear.

Use this dedicated surface **before entering private words**. With the capability on, specific English mentions of Calendar, Gmail, Drive and common personal schedule queries in ordinary chat prompt a separate request. The server checks fresh turns and complete reviewed transcripts before reservation. Prior replay is unchanged. This routing hint cannot identify every paraphrase or previously saved prefix. Ordinary chat has draft recovery. It cannot invoke these providers. Connected results never enter that channel.

### Questions from Chat

`POST /v1/scopes/{scope_id}/connected/calendar/ask` takes a question of up to 500 characters and answers with the same temporary card as a typed read. It needs the same enabled read permission, account and revision, which are checked before anything else happens. "What do I have today" and "what do I have tomorrow" are read directly. For other wording the configured model gets the question, the local time and a list of dates, and may only pick a first day, a number of days and optional search words. It never sees calendar content, and its choice cannot name an account, a calendar or an action. An unclear choice, or a request to add, change or delete something, reads nothing. The permission still limits the days in one read. The reply shows both the days asked for and the days read, so a client can say when a long question was shortened. A spoken question also needs the voice choice of the permission. The question is not saved.

On Android, a message in an open chat that mentions the calendar, a schedule, meetings or appointments goes to this route when connected accounts are on for the server. So do whole questions about the owner's days, such as "What's in for tomorrow?" or "Am I free on Saturday?", and a short "And Friday?" right after a calendar answer. ADA answers in the chat in normal sentences, such as "You have one thing tomorrow: Dentist, 9:00 to 10:30". The phone writes these sentences itself, so no model sees an event. Each answer stays in its place in the chat until the owner leaves the chat, switches apps or locks the phone. It is not a chat message and is never stored, and ADA's later replies do not know about it.

A question that was spoken is also answered aloud. **Answer aloud when I speak** in Voice turns that off. A long list is cut to six events when read aloud. Playback needs an unlocked phone with ADA in front, no call and no second display.

When reading is off, or off for voice, the question does not leave the phone. ADA says so and offers **Allow and answer**. That one tap allows reading up to 31 days at a time, typed or by voice, for 30 days, and then answers the question. With no calendar account or more than one, it opens the Calendar page instead. If a question covers more days than allowed, ADA answers for the first days and offers the longer period. Nothing but these taps changes a permission from Chat.

A question ADA cannot place, one about mail or Drive that this server does not answer, and one longer than 500 characters get a reply that says so, with **Send as a normal message**. Only that tap sends the words to the chat. Spoken words about the calendar are not kept in a recording checkpoint or voice draft. Drive wording and every calendar change still use the separate page. Mail has [its own questions](#mail-questions-from-chat). The Windows app does not have this yet.

The temporary route returns a direct structured answer. No model receives event fields. The server forgets inline results on delivery. A pending provider form or explicitly requested one-shot stream lives in bounded memory for at most two minutes, with status, dismissal and authorization checks. The client discards the private view on exit. An interrupted dismissal may leave the pending server operation until expiry. A retry requires a fresh query and operation ID. HTTP replies are non-cacheable. There is no encrypted content cache to replay from a backup. The only durable records are grants, content-free receipts and accepted-read markers. See [Workspace data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy).

### One owned creation

Leave `ADA_CALENDAR_CREATION_ENABLED` off outside validation. First complete a scoped read with primary owner access. To prepare a separate write credential with the same verified Google subject, use `calendar_create` instead of `calendar` in the [enrollment procedure](#separate-desktop-enrollment). Review the broader event scope at Google. Keep a separate desktop OAuth client for this purpose. The terminal two-scope sign-in cannot authorize creation. Neither a different subject nor a read-only share qualifies. A disabled or changed read grant invalidates the dependent write grant. Reopen the scope after a successful owner read to see the creation option.

Enabling creation lasts up to 30 days on the supplied clients, within the read grant expiry. This still requires confirmation for **each** event. The simple form accepts an exact title, local start to the minute, IANA time zone and 1–720 minutes. Gaps, folds and offset transitions need a different choice. Check the displayed title, destination, times, visibility and effects. A new preview invalidates the old one for that session. A protected server receipt is reserved before an effect. Restart, lost delivery or consumed approval cannot replay the change. If uncertain, look in the original calendar before taking any new action.

A tap works on an unlocked signed-in device. The extra voice switch exposes a dedicated foreground control only while this preview is visible. Start it deliberately and say yes. No free-form chat, ambient microphone, ordinary transcript, multi-event operation, invitation or other provider decision can confirm an event. Voice is fallible, including replay. The current device reports its foreground and lock state. ADA verifies the live session, operation, owner and expiry server-side but cannot independently attest to hardware state. Google may still display its own allow-once form. That requires a separate tap.

The pinned [create event](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/create_event) operation omits calendarId for the primary calendar and sends private visibility, notificationLevel NONE, useDefaultReminders false and addGoogleMeetUrl false. The adapter checks for advertised control support and validates the returned organizer, title, times, visibility, reminders and prohibited effects. A successful result cannot independently prove that the provider sent no notifications. Unsupported descriptions fail closed. The tested fixtures explicitly include these properties. Live schema, scope behavior and confirmation compatibility remain unverified. No real event was created.

## Conditional moves

The default is off. Complete a primary owner read and a verified creation on a disposable event first. The same subject needs a separate desktop enrollment for calendar_change and a separate app grant. Set ADA_CALENDAR_CHANGES_ENABLED only on the validation deployment with creation and connected sources enabled. Android → Temporary Calendar → select scope → Reschedule. Keep each setup independent. A new read or creation enrollment invalidates the dependent change grant.

[Google MCP update](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/update_event) has no documented version condition. Use the dedicated Calendar v3 [events list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list), [conditional](https://developers.google.com/workspace/calendar/api/guides/version-resources) [PATCH](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch) path only. No MCP fallback. The screen asks for exact title, duration, old and new local times and zone. It checks ownership, conflicts, the original version and limited side effects twice. A fresh tap authorizes start and end only. Send If-Match and sendUpdates=none. Reject ambiguous times, any other conflicting record, missing ETag, non-owner calendars, guests, notices, reminders and extended content. Use Calendar directly for unsupported events. Another event can still appear in the destination window after the last conflict check.

The original event stays in memory for at most a minute for review. After disconnect, expiry, service restart or an unconfirmed result, check the provider manually. If the server reserved a change and cannot confirm its outcome, it blocks further changes across scopes. Return to the original scope after at least two minutes and acknowledge the manual check to unlock. No retry is issued. A 412 means stale. There is no automatic overwrite. See the [implementation contract](../plans/phase-43-gmail-github-and-calendar-changes.md#phase-43-implementation-contract).

## Gmail extracts

Enable only on a disposable test deployment with ADA_CONNECTED_ENABLED and ADA_GMAIL_ENABLED. Follow the [desktop enrollment procedure](#separate-desktop-enrollment) with purpose gmail. Use a dedicated project and [enable Gmail MCP](https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server). The [gmail.readonly scope](https://developers.google.com/workspace/gmail/api/auth/scopes) is restricted. Check the [Workspace rules](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) before any distribution. Enrollment accepts only the identity scopes and that one mail permission. Reconnecting creates a new identity binding. Do not combine Calendar and Gmail permissions. Revoking a shared project grant may also invalidate other tokens. A local toggle describes local consent. The next live read checks the actual Google permission again.

On Android choose Temporary Calendar and Gmail, then Gmail for the selected scope. Grant reads, separately enable voice if desired and specify the dates and subject phrase. The phone sends the phrase and dates to ADA, which uses [thread search](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/search_threads) with a quoted subject filter and [epoch seconds](https://developers.google.com/workspace/gmail/api/guides/filtering). The provider may interpret filters differently. Check timestamps again before displaying anything. Select only matching latest messages from five returned threads, at most three [plain text messages](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/get_message). Google's text conversion can reflect HTML. No rendering, attachment loads or URL navigation. Local sentence frequency selects up to two sentences per message. Reply chains may be imperfectly identified. Check the original sender and date. The extracts are untrusted, partial and never spoken or saved.

Use Stop to clear, or turn off reads in the same panel. The server clears pending mail on grant change. Any already displayed mail on another device expires within two minutes or on backgrounding. A calendar answer in an open chat stays until the owner leaves it. Disconnect the local desktop credential separately. Only controlled fake transports were used. Actual account eligibility, protocol version, provider date syntax and approval behavior need a disposable account check.

### Mail questions from Chat

`POST /v1/scopes/{scope_id}/connected/gmail/ask` works like a [calendar question](#questions-from-chat) under the separate Gmail permission. The model gets the question, the local time and a list of dates. It picks days up to today, and optionally a sender and subject words. It never sees mail, so a message cannot instruct it. The server refuses a choice with any other characters than plain words or an address, builds the Gmail search itself, and checks the inbox label, date, sender and subject of each message again before showing it. A sender written another way, such as "Lopez, Ana", can therefore be missed, and the answer is then marked partial. If a question covers more days than the permission, the newest days are read.

The answer is the same as on the Gmail page: at most three messages with short extracts, made without a model. Questions about sent, unread, spam or attached mail, and any request to write, send or change mail, read nothing. On Android this needs a server that offers mail questions. Only wording that asks about received mail is taken. "Help me write an email" stays an ordinary message. It has only been used with a fake Gmail server. The Windows app does not have this.

## Deletion after a move

Keep ADA_CALENDAR_DELETION_ENABLED off until a disposable account has passed creation and conditional rescheduling. The current change grant must have a verified move. On the temporary Android screen, use Review deleting a private event, then explicitly allow deletion for the same account. It has its own revocation control. Changing the underlying grant invalidates it. No extra Google scope. The [DELETE operation](https://developers.google.com/workspace/calendar/api/v3/reference/events/delete) uses the reviewed ETag, primary calendar and sendUpdates=none. Only one upcoming ordinary private event that ADA can describe completely. Unsupported extra fields, attendees, nonempty descriptions, locations, recurrence, reminders and unknown versions rule out the operation.

Check the title and both times on the screen. Closing it or allowing the one-minute review to expire cancels an untouched preview. Only a fresh unlocked tap can dispatch. Recovery may be impossible. A confirmed 204 clears the interlock. A precondition failure leaves the newer event untouched. Otherwise verify directly in Calendar and use the same reconciliation process as a move. Never assume a lost response means no change.
