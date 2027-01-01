using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record HelpTopic(string Key, string Title, string Description, Page Page, string? Control = null,
    string? Default = null, string? Current = null)
{
    public bool Changed => Current != null && Default != null && Current != Default;
    public string Change => Changed ? $"{Title} · {Current} → {Default}" : "";
    public string Preview => Current == null ? "" :
        $"Current {Current} · Default {Default}\n" + (Changed ? $"To reset, choose {Default} in {Page}." : "Already at the default.");
    public override string ToString() => Title;
}

/// <summary>Public, packaged text. No paths, provider output, user labels or account information.</summary>
public sealed class HelpBook : Observable
{
    public const string Edition = "windows-1";
    private const string Notes = "Shared activity and quiet notices, a decision list in Today, sources under answers, Ctrl+K and the optional edge panel. Check available permissions in Mind.";
    internal static readonly Dictionary<Page,string> Pages = new()
    {
        [Page.Chat] = "Send ordinary messages and read replies. A draft stays unsent until you submit. Use Stop during an answer and check its status before retrying. Chat library opens Private, Incognito and deletion controls.",
        [Page.Today] = "Choose a space and a due date before adding a task or goal. Mark it done to close it. Reopen a completed item from Done today. A deferred decision stays on its original schedule.",
        [Page.Memory] = "Review a suggestion with its evidence. Accept saves the reviewed fact. Reject declines it. Use a supported correction to replace a wrong fact. Reading an item cannot approve it.",
        [Page.Journal] = "Allow journal access for one space, choose a day and review the exact file before saving. Edited files need another review. Disabling access does not remove files already written.",
        [Page.Settings] = "View device preferences, check installation readiness and sign out. Review the changes below. Return a setting to its listed default one at a time. A preview here cannot modify it.",
        [Page.Mind] = "Choose one space. Each optional permission begins off. Read what ADA offered or withheld. Turn off a grant to prevent future use. Pause choices or background work separately across spaces.",
        [Page.Documents] = "Use a permitted space to inspect material and sources. Only reviewed selections can be used as evidence. Remove the source from its original controls to withdraw access.",
        [Page.Laptop] = "Inspect available device operations and their limits. A proposed change needs a separate review. Cancel a preview to leave the target unchanged.",
        [Page.Workshop] = "Review drafts and experiments. Inspect the source before keeping anything. Discard a draft to leave the original unchanged.",
    };
    internal static readonly Dictionary<string,string> Grants = new()
    {
        ["demo"] = "Settings → Demo starts a separate offline session for a fictional pilot. Close the second window to remove its working data. No real accounts or output devices are used.",
        ["recovery"] = "In Settings and Check-up, preview a verified encrypted backup. Rehearsal uses an isolated temporary database. Move ADA shows the offline operator steps. A rehearsal cannot migrate this installation.",
        ["growth"] = "Open Growth in Mind. Select a week and a metric to inspect dates and evidence. Disabled sources are marked. Unrated and failed opportunities are separate. Disable Growth to hide the page.",
        ["routines"] = "Open New routine on Laptop. Choose a name, phrases and reviewed steps. Try it shows the next action. Close stops the run. Inspect receipts before running anything again. Delete a routine with its receipts to forget it.",
        ["resume"] = "Open Laptop and Remember my place. Choose ADA local to track eligible long recordings. Review the saved minute before playback. Disable and clear removes the positions on this PC.",
        ["music"] = "Open Local recordings on Laptop. Pick a folder. Ask to play a named item or a playlist. Review the artist and version, then start. Remove the folder to forget it. External lookup is separate.",
        ["weather"] = "In Settings choose Weather, look up one town, then confirm its region and units. Request weather in Today or Chat. Forget town or disable the permission to clear the local cache. Personal use only.",
        ["commands"] = "In Chat type open Today, stop speaking or ten-minute timer. Review the exact timer, note, mode or player before applying it. Show timers to cancel. Disable in Mind to halt dispatch.",
        ["desktop_wake"] = "In Laptop choose Arm for this session after selecting a chat. A greeting starts an editable draft. Use Pause for an hour or Turn wake off in the window or tray. This never authenticates you.",
        ["mic_check"] = "Open Settings, choose Check my microphone, then Start input check. Only a selected device identifier can be saved. Closing or disabling stops capture. Choose Windows default to clear the preference.",
        ["continue_thought"] = "In Chat use Continuous draft for longer pauses, Continue my thought to edit or Go on reading to resume. Press the mic again to finish. Nothing sends automatically. Disable to discard the checkpoint.",
        ["talk_flow"] = "Type a continuation during the first twenty seconds before a response. Join my thought stops only the silent first attempt and returns an editable draft. Repetition hints require the optional prompt.",
        ["weekly"] = "Choose What changed my mind in Mind after setting your time zone. Choose a due day, review a cause or remove a page. Quiet weeks can be blank.",
        ["customs"] = "Type My build joke is tiny boats follow the lamp in an ordinary chat with memory. Review Shared customs in Mind to keep or retire this topic. Rituals use the same form.",
        ["drawings"] = "Use Draw example on a normal answer, study note or creative edition. Adjust the sample locally, keep or remove it and review a raster copy before export.",
        ["shelf"] = "Mind → Shelf. Leave the brief empty for an open choice, or describe an idea. Keep in chat adds an idea here. Review each revision, put it away or remove it. Optional background creation runs at most every two days. Copy and save require a preview.",
        ["diary"] = "Journal → Days. Open an original or review a rewrite. Separate owner text always wins. Remove a day to prevent rebuilding. Journal files require another explicit preview and confirmation. Disable Days in Mind.",
        ["followups"] = "In Today, open Follow-ups to enable quiet outreach and see decisions. Ask in chat for a dated check-in. Only Yes reveals the question. Pause, defer or retire it here.",
        ["look_up"] = "Set local time, then open Study lookup. Choose an eligible public topic and review the exact request or decline. Project grants can be revoked here.",
        ["notebook"] = "Open Notebook in Mind, enter a question, then record measurements or label a simulation. Withdraw a source or remove the study to reverse it. ADA can explore independent approved study measurements overnight when allowed.",
        ["books"] = "In Documents, select Import book and review the reading order and capacity. Books lets you resume, advance a boundary, inspect attributions or remove the whole volume.",
        ["self_study"] = "Open Study desk in Mind. Select immutable versions and let ADA choose a subject or set a topic. Pause a plan, review original sources or erase it. Background requires a separate grant.",
        ["curiosity_open"] = "Find Things I am curious about in Mind. The existing curiosity policy also applies. Quiet excludes a topic even when pinned. No notifications.",
        ["life"] = "Open Journal for weekly or monthly reviews and an optional bedtime check. Open Mind for personal study, comparisons and existing sensor history. Turn off review or erase individual saved records separately.",
        ["documents"] = "Drop a supported file into Documents, review its space and confirm. Ask about a passage or review removal there. Public searches require a separate preview and approval.",
        ["backup_state"] = "See backup stages in Settings and Check-up. This does not enroll keys or change a schedule. Disable in Mind to hide stage history.",
        ["voice_ready"] = "Prepare Breeze when opening, typing or using the mic with automatic speech on. Another signed-in client can wait briefly. Turn this off to stop anticipating speech.",
        ["step_aside"] = "Use Laptop or the tray to pause heavy work. Existing speech can finish. Release the pause here. Recovery waits for headroom and the cooldown.",
        ["free_memory"] = "Open Laptop, Memory. Select an app, review Free up, then confirm the windows. Only those windows can get a close request. Saving or cancelling stays with you. Protect any listed app on this laptop to keep it open.",
        ["background"] = "Allow scheduled jobs in one space between 1 and 6 am after 20 quiet minutes. Today shows the reason and can pause all background work. Technical arguments and feedback may be reviewed only with their own grants.",
        ["workshop"] = "Choose This went wrong on a normal chat answer. Review fictional selections before saving. Run, export or retire in Workshop. Compare hides versions until rating. Live three months replays a fictional life from a seed.",
        ["opinions"] = "Use Your view on an answer to a typed argument. Open Positions in Mind for evidence, counterexamples and review. Withdraw a reason or drop a view there.",
        ["style"] = "Choose How did this help? on an ordinary typed reply. Use What I am trying in Mind to try a method, withdraw feedback or stop. Only upgraded memory-enabled chats can use a method.",
        ["own_promises"] = "Open Today → ADA owes you. An offer is separate from scheduling. Review reminders before confirming. A delivered inbox item or a verified check can prove completion. Withdraw unneeded offers.",
        ["patterns"] = "In Today choose Possible routines to review a repeated goal or habit. Later waits a week. No suppresses that subject. A preview does not schedule anything.",
        ["routine_activity"] = "Add focus starts, study practice and completed work as routine signals. Turn off to use only approved chats.",
        ["memory_test"] = "Choose Test recall on a fact in Memory. Confirm the question and exact expected value. Mind → Memory checks shows fourteen UTC nights and explains a miss. Retire a question to erase its results.",
        ["night_memory"] = "Chat → Overnight review includes past and future eligible statements from this chat. Memory → Saved last night reviews exact support or undoes a night. Exclude a chat to stop collection.",
        ["auto_memory"]="Off by default. Save eligible statements automatically, up to 50 each UTC night. Review or undo them in Memory. Turn off here to require review again.",
        ["recall"] = "Memory → Recall. Pin relevant current facts or unpin there. Pinned facts remain subject to the normal source and byte limits.",
        ["recall_sleep"]="Choose Lower priority on a fact. Direct requests still work. A personal reference or Wake restores priority. Turn off here.",
        ["recall_link"]="Exploratory chat may show one related source after the reply. Dismiss it, stop its topic in Mind, or turn this switch off.",
        ["memory_checks"] = "Open Memory → Small repairs. Scan up to 100 at a time. Dismiss unchanged concerns or preview hiding one memory with a recovery period. No automatic merges. Turn off here.",
        ["sureness"] = "Memory → Source age shows evidence. Still true records your dated confirmation. In Chat use How do you know? on any saved answer. Turn off here to stop these checks.",
        ["memory_changes"] = "In Memory open What changed for the selected space and day. In chat use Review this chat for attribution. Review undo shows dependencies and later edits. Unavailable evidence stays unavailable.",
        ["forget"] = "Use Memory with one selected space. Review the 30 day recovery window before hiding a fact. Recently forgotten offers restore or reviewed erasure. Old source words remain until separately removed. Release only an exclusion you want ADA to learn again.",
        ["dictionary"] = "Choose a space in Memory and open Words. Preview the term or file, then confirm. Only selected manual terms can be exported to readable text. Remove a term to end its use in future answers.",
    ["global_dictionary"] = "Create a shared term from scratch in Words in your personal settings space. Each receiving space must opt in. Local terms take priority. Turn off here to exclude shared terms.",
        ["corrections"] = "Review what a term means in this space after a correction. Only approved definitions can shape future replies in opted-in chats. Pause, retract feedback or remove in Memory. Reset learning clears them.",
        ["auto_meanings"] = "Save unambiguous definitions from your verified corrections without another review. Changing this affects future definitions. Remove earlier ones from Memory.",
        ["word_fixes"] = "Offer spellings after reviewed dictation. Only confirmed repairs apply to new speech in this space. Inspect or undo markings in chat and remove rules in Memory. Stop use by disabling word repairs.",
        ["scheduling"] = "Today previews inbox reminders for this space. A promise needs outreach and Mind, then separate review. Cancel an active reminder from Today. Turning this feature off leaves existing schedules intact.",
        ["edge_panel"] = "Dock the active chat after enabling the local switch. Hide returns to the previous window. Turn off the local switch to remove the shortcut.",
        ["search"] = "Ctrl+K checks this space for saved items. Escape clears the search and returns to your draft. Commands remain local.",
        ["moves"] = "Your move lists active decisions. Tomorrow or Next week postpones the suggestion. The original item and due date remain unchanged.",
        ["trace"] = "Why displays current source labels and timing information. Check now runs local probes. Testing a model requires another click.",
        ["quiet_notices"] = "Group transient reminders and notices. Dismiss a card to hide it. Open Today to review the actual item.",
        ["status"] = "See one live activity across surfaces and inspect its reason. The basic status indicator remains when details are off.",
        ["honest_friend"] = "Request another view of a decision. Close the assessment to discard it. No decision is applied for you.",
        ["mind"] = "Keep a limited explanation of each optional decision. Pause choices to silence optional contributions while direct chat continues.",
        ["ideas"] = "ADA may offer one alternative during ordinary chat. Dismiss skips it. Keep saves the selected idea for later review.",
        ["time_sense"] = "Choose a time zone to ground dates. Check the suggested change after travel. Clear the override to stop using that zone in replies.",
        ["said_by"] = "Separate typed, dictated, pasted and unknown parts of new messages. Review the text before relying on it. Previous messages stay unchanged.",
        ["goal_coaching_v1"] = "Select a goal and review the tactics and hours first. Pause or decline a suggestion without changing the goal.",
    };
    internal static readonly Dictionary<string,(string Label, string Effect)> Commands = new()
    {
        ["demo_rover"] = ("Demo", "Explore five scripted rover scenes. Reset starts a fresh fictional session."),
        ["practise"] = ("Practise recovery", "Review the managed backup and confirm an isolated restore. Never start the restored installation."),
        ["move_guide"] = ("Move ADA", "Review the transfer manifest, exclusions and separate offline steps."),
        ["town_find"] = ("Look up town", "Send the typed town only to Open-Meteo geocoding. Select a region from the list."),
        ["town_pick"] = ("Town and region", "Review the region and location before saving. No GPS is used."),
        ["temperature"] = ("Fahrenheit", "Choose Fahrenheit or turn off for Celsius. Apply with Use selected town."),
        ["umbrella"] = ("Umbrella threshold", "Choose the minimum displayed daily precipitation probability for an umbrella suggestion."),
        ["town_keep"] = ("Use selected town", "Save one location and units in the protected Windows profile. Request its forecast from Today."),
        ["town_erase"] = ("Forget town", "Remove the saved location and cached forecast and cancel any in-progress lookup."),
        ["input_list"] = ("Check my microphone", "List available recording devices locally. Capture starts only after a second action."),
        ["input_choose"] = ("Microphone input", "Choose an input for this check. Changing selection stops capture."),
        ["input_save"] = ("Use this input for dictation", "Save this device identifier only. Select Windows default and apply to reset."),
        ["input_sentence"] = ("Also check recognition", "Compare the fixed sentence with a local decode. No transcript persists."),
        ["input_run"] = ("Start input check", "Measure seven seconds on this PC. Stop to clear earlier."),
        ["input_stop"] = ("Stop and clear", "Release the input and clear the signal report. The saved input stays selected."),
        ["toggle"] = ("Show or hide", "Show or hide the edge panel. The active chat and its draft stay in place."),
        ["inspect"] = ("Check now", "Requires answer diagnostics. Runs independent local checks. Refresh readings by running it again."),
        ["probe"] = ("Test model", "After you choose this, a fixed synthetic request goes to the configured model. No chat text is included."),
        ["copy"] = ("Copy report", "Copy categorical check results to the Windows clipboard. Replace the clipboard contents to clear them."),
        ["sample"] = ("{Binding Reader.Try}", "Try the configured voice aloud. Use the same control to stop playback."),
        ["signout"] = ("Sign out of this PC", "Clear this desktop session. Save any drafts first. Sign in to use your account again."),
        ["notes"] = ("Release notes", "Read the packaged changes for this client. Acknowledge once on this device. Reopen the notes at any time."),
        ["ack"] = ("Mark as read", "Dismiss the release notice for this version on this laptop. The notes stay available in Settings."),
        ["changes"] = ("Review settings", "Compare current values with defaults without applying any change."),
    };
    internal static readonly Dictionary<string,(string Label, string Initial, string Effect)> Settings = new()
    {
        ["startup"] = ("Start with Windows", "Off", "Starts the desktop at sign-in. This choice does not configure the laptop server."),
        ["notify"] = ("Notifications", "On", "Allow generic Windows notices while the desktop is running. Turning this off leaves reminders in Today."),
        ["shortcut"] = ("Quick ask shortcut", "On", "Registers Ctrl+Alt+A. If another app uses that shortcut, turn it off and use the tray."),
        ["spoken"] = ("Answer aloud when I speak", "On", "Read a direct spoken reply when a voice is available. Turning this off stops current playback."),
        ["read"] = ("Read answers aloud", "Off", "Speak new answers in the active chat. Turn it off to return to manual playback."),
        ["breeze"] = ("Speak with Breeze", "On", "Use the shared engine when available. Switch it off for the configured fallback voice."),
        ["protect"] = ("Hide ADA from screenshots and screen sharing", "On", "Request Windows capture exclusion. Check sharing before opening sensitive text. Some capture tools may ignore the request."),
        ["edge"] = ("Enable edge panel", "Off", "Requires Status and the panel grant for the active chat. Registers a shortcut. Turn it off to hide the panel and free the shortcut."),
        ["side"] = ("Dock on left", "Off", "Moves the panel to the left work area boundary. Turn it off to dock on the right."),
        ["key"] = ("Edge shortcut key", "E", "Choose the final key for Ctrl+Alt. Changing it releases the previous combination. On a collision choose a different key."),
    };

    internal static string Release(string? alternative = null) =>
        !string.IsNullOrWhiteSpace(alternative) && alternative.Length < 1600 && !alternative.Any(char.IsControl)
            ? alternative : Notes;
    private readonly AppModel app;
    internal HelpBook(AppModel app)
    {
        this.app = app;
        Acknowledge = new Command(() =>
        {
            app.Update(p => p with { SeenNotes = Edition });
            Refresh();
        }, () => Unread && !app.Locked && app.IsSignedIn);
        app.Mind.PropertyChanged += (_, e) => { if (e.PropertyName == nameof(MindModel.Options)) Refresh(); };
        app.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName is nameof(AppModel.Link) or nameof(AppModel.Preferences) or nameof(AppModel.Locked)) Refresh();
        };
        foreach (var page in Pages.Keys)
            app.Finder.Register(new DeskLink($"Help for {page}", page, Help: "page." + page));
        foreach (var (id, setting) in Settings)
            app.Finder.Register(new DeskLink("Help for " + setting.Label, Page.Settings, Help: "setting." + id));
        app.Finder.Register(new DeskLink("Release notes", Page.Settings, Help: "release"));
    }

    public Command Acknowledge { get; }
    public string Changes => string.Join("\n", Topics().Where(t => t.Changed).Select(t => t.Change).DefaultIfEmpty("No overrides in the available controls."));
    public string Compatibility => Versions(app.Settings.Version, app.Link == Link.Online ? app.Api?.Session.Capabilities.ApiVersion : null,
        app.Mind.Options.Any(o => !Grants.ContainsKey(o.Option.Feature)));
    public string Summary => Release();
    public bool Unread => app.Preferences.SeenNotes != Edition;
    internal static string Versions(string client, string? protocol, bool unknown) =>
        $"Windows {client} · " + (string.IsNullOrWhiteSpace(protocol) ? "Server version unavailable" :
        (protocol != "v1" || unknown ? "Unsupported server features. Check client compatibility." : "Server API v1"));

    internal void Refresh()
    {
        Raise(nameof(Changes));
        Raise(nameof(Compatibility));
        Raise(nameof(Unread));
    }

    public IEnumerable<HelpTopic> Topics()
    {
        foreach (var (page, text) in Pages)
            if (app.CanOpen(page)) yield return new("page." + page, page.ToString(), text, page);
        yield return new("release", "Release notes", Release(), Page.Settings);
        yield return new("library", "Chat library", "Private chats can consult approved memories but cannot teach new ones. Incognito starts fresh and ends on lock or explicit end. Check the full removal preview before deleting.", Page.Chat);
        yield return new("quick", "Quick Ask", "Ctrl+Alt+A opens the active chat. Pin it to keep it visible. Escape hides it without sending your draft.", Page.Chat);
        yield return new("search", "Search", "Type two characters or more. Choose a permitted space. Enter reads the original result. Escape clears the search.", Page.Chat);
        yield return new("auth", "Sign in", "Select the intended ADA server and sign in. Check connectivity before retrying. Sign out from Settings to remove this desktop session.", Page.Settings);
        if (app.Locked || !app.IsSignedIn) yield break;
        foreach (var (id, setting) in Settings)
        {
            string value = Value(id);
            yield return new("setting." + id, setting.Label, "This laptop · " + setting.Effect, Page.Settings, setting.Label,
                setting.Initial, value);
        }
        foreach (var (id, command) in Commands)
        {
            var label = id == "sample" ? "Test voice" : command.Label;
            yield return new("command." + id, label, command.Effect, Page.Settings, command.Label);
        }
        foreach (var row in app.Mind.Options)
        {
            var option = row.Option;
            if (!Grants.TryGetValue(option.Feature, out var effect))
            {
                yield return new("unsupported." + option.Feature, "Unsupported permission",
                    "This client has no instructions for this server feature. Leave it off and check for an update.", Page.Mind);
                continue;
            }
            var prerequisites = option.Requires.Length == 0 ? "" : " Needs " + string.Join(", ", option.Requires) + ".";
            yield return new("grant." + option.Feature, "Permission · " + option.Feature.Replace('_', ' '),
                "Server · selected space. " + effect + prerequisites + " Disable it in Mind to stop future use. Stored information is managed separately.",
                Page.Mind, option.Label, "Off", option.Enabled ? "On" : "Off");
        }
        if (app.Mind.State is { } state)
        {
            yield return new("pause_choices", "Pause ADA’s own choices", "Across clients. Stops optional contributions in flight. Direct requests and owner reminders continue. Choose Resume in Mind to restore.", Page.Mind, null, "Off", state.PauseChoices ? "On" : "Off");
            yield return new("pause_background", "Pause background work", "Across clients. Suspends idle workers. Resume them in Mind. The direct chat path stays available.", Page.Mind, null, "Off", state.PauseBackground ? "On" : "Off");
        }
    }

    private string Value(string key)
    {
        var s = app.Settings;
        return key switch
        {
            "startup" => s.StartWithWindows ? "On" : "Off",
            "notify" => s.Notify ? "On" : "Off",
            "shortcut" => s.UseShortcut ? "On" : "Off",
            "spoken" => s.AnswerSpoken ? "On" : "Off",
            "read" => s.ReadAloud ? "On" : "Off",
            "breeze" => s.Breeze.Use ? "On" : "Off",
            "protect" => s.HideFromCapture ? "On" : "Off",
            "edge" => s.Edge.Enabled ? "On" : "Off",
            "side" => s.Edge.Left ? "On" : "Off",
            "key" => s.Edge.Key,
            _ => "Unknown"
        };
    }

    internal bool PrepareQuestion(HelpTopic topic)
    {
        if (!app.IsSignedIn || app.Locked || app.Chat.Draft.Length != 0 || app.Listener.On || app.Busy ||
            !Topics().Any(t => t.Key == topic.Key && t.Title == topic.Title) || topic.Key.StartsWith("unsupported.")) return false;
        app.Page = Page.Chat;
        app.Chat.InsertSuggestion($"Can you explain “{topic.Title}” in ADA?");
        return true;
    }
}
