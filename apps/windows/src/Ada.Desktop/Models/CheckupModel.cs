using System.Collections.ObjectModel;
using System.Runtime.InteropServices;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record DiagnosticLine(string Component, string Code, long At,BackupTimes? Nightly=null)
{
    private static string When(long? time)=>time is >0 and <=253402300799999 ?
        DateTimeOffset.FromUnixTimeMilliseconds(time.Value).LocalDateTime.ToString("g"):"no receipt";
    public string Milestones => Nightly is not {} n?"":$"Attempted {When(n.AttemptedAt)} · Completed {When(n.CompletedAt)} · Verified {When(n.VerifiedAt)}\nCopied {When(n.CopiedAt)} · Rehearsed {When(n.RehearsedAt)}";
    public static readonly IReadOnlyDictionary<string, (string Label, string Next)> Names =
        new Dictionary<string, (string, string)>
    {
        ["server"] = ("Server", "Check the connection to the laptop."),
        ["authentication"] = ("Sign-in", "Sign in again."),
        ["schema"] = ("Database", "Check server migration status before updating."),
        ["protocol"] = ("Compatibility", "Check that both builds support this feature."),
        ["model"] = ("Model", "Check the provider configuration. Run the separate test when ready."),
        ["background"] = ("Background", "Check the background switch in Mind."),
        ["reminders"] = ("Reminders", "Check reminders in Today and the scheduler setting."),
        ["voice"] = ("Laptop voice", "Check the local Breeze installation."),
        ["fallback"] = ("Fallback voice", "Check the installed desktop speech pack."),
        ["input"] = ("Voice input", "Check the recognition pack and Windows microphone permission."),
        ["memory"] = ("Memory", "Check available memory in Task Manager."),
        ["gpu"] = ("GPU", "Check utilization in Task Manager."),
        ["disk"] = ("Storage", "Check free space on the server volume."),
        ["backup"] = ("Last verified backup", "Review the managed backup report."),
        ["notices"] = ("Notices", "Check both the ADA and Windows notification settings.")
    };
    public static string Allowed(string code) => code switch
    {
        "ready" or "unknown" or "off" or "limited" or "unavailable" or "timeout" or "configured" or
        "paused" or "busy" or "fixture" or "fixture_pass" or "stale" or "checking" or "expired" => code,
        _ => "unknown"
    };
    public string Label => Names.TryGetValue(Component, out var entry) ? entry.Label : "Other";
    public string State => Allowed(Code) switch
    {
        "ready" => "Ready", "unknown" => "Unknown", "off" => "Off", "limited" => "Limited",
        "unavailable" => "Unavailable", "timeout" => "Timed out", "configured" => "Configured only",
        "paused" => "Paused", "busy" => "In use", "fixture" => "Test fixture", "stale" => "Out of date",
        "fixture_pass" => "Synthetic test passed",
        "expired" => "Sign-in expired", _ => "Checking"
    };
    public string Time => At > 0 ? DateTimeOffset.FromUnixTimeMilliseconds(At).ToLocalTime().ToString("T") : "";
    public string Remedy => Nightly?.Code switch
    {
        "copy_failed"=>"Local verification succeeded. Check the second folder and retry replication.",
        "rehearsal_failed"=>"Check Docker and rehearse in an empty disposable target.",
        "rotation_failed"=>"Review the protected inventory and locked files. Retain all earlier sets.",
        "missing"=>"Review nightly setup and key enrollment on the laptop.",
        "snapshot_failed"=>"Check free space and the database container. Retry the backup.",
        "verification_failed" or "unknown"=>"Keep existing backups. Check the inventory and erasure ledger before retrying.",
        "stale" or "due"=>"Run a protected backup and verify completion.",
        "running"=>"Check the backup task if this persists.",
        _=>StandardRemedy
    };
    private string StandardRemedy => Allowed(Code) switch
    {
        "ready" or "checking" => "",
        "fixture" or "fixture_pass" => "A synthetic test cannot establish live availability.",
        "busy" => "Wait for the current request to finish.",
        "timeout" => "The check exceeded five seconds. Retry this component.",
        "expired" => "Sign in again.",
        _ => Names.TryGetValue(Component, out var entry) ? entry.Next : "Check this installation."
    };
    public static string Report(IEnumerable<DiagnosticLine> rows) => string.Join(Environment.NewLine,
        rows.Where(r => Names.ContainsKey(r.Component)).Select(r => r.Component + " = " + Allowed(r.Code)));
}

public sealed class CheckupModel : Observable
{
    private readonly AppModel app;
    public ReviewPanel Panel=>app.Panel;
    private CancellationTokenSource life = new();
    private Guid request;
    private bool busy;
    private string why = "";

    public CheckupModel(AppModel owner)
    {
        app = owner;
        Inspect = new Command(p => p is MessageRow row ? InspectAsync(row) : Task.CompletedTask);
        Close = new Command(Clear);
        Test = new Command(() => TestAsync(false), () => Enabled && !Busy);
        Generate = new Command(() => TestAsync(true), () => Enabled && !Busy);
        Copy = new Command(CopyReport, () => Enabled && !Busy && Rows.Count > 0);
        app.Mind.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName != nameof(MindModel.Options)) return;
            if (!Enabled) Clear();
            Raise(nameof(Enabled));
        };
    }

    public bool Enabled => app.Mind.Enabled("trace", app.Mind.State?.ScopeId);
    public bool Busy { get => busy; private set => Set(ref busy, value); }
    public ObservableCollection<DiagnosticLine> Rows { get; } = [];
    public Command Inspect { get; }
    public Command Close { get; }
    public Command Test { get; }
    public Command Generate { get; }
    public Command Copy { get; }
    public string Why { get => why; private set => Set(ref why, value); }
    internal Action<string>? SyntheticCopy { get; set; }
    private void CopyReport()
    {
        var report = DiagnosticLine.Report(Rows);
        if (app.Fixture != null) { SyntheticCopy?.Invoke(report); return; }
        try { System.Windows.Clipboard.SetDataObject(report, true); }
        catch (ExternalException) { app.Notice = "The clipboard is busy."; }
    }

    internal static async Task<DiagnosticLine> Bounded(string key, Func<CancellationToken, Task<ProbeReading>> query,
        CancellationToken token, int deadline = 5000)
    {
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(token);
        limit.CancelAfter(deadline);
        try
        {
            var result = await query(limit.Token).WaitAsync(limit.Token);
            return new(key, DiagnosticLine.Allowed(result.Code), result.ObservedAt,key=="backup"?result.Nightly:null);
        }
        catch (OperationCanceledException) { return new(key, "timeout", 0); }
        catch (AdaException e) { return new(key, e.Failure == Failure.SignedOut ? "expired" : "unavailable", 0); }
    }

    private async Task TestAsync(bool generate)
    {
        if (!Enabled || app.Api is not { } api || app.Mind.State is not { } state) return;
        var token = life.Token;
        Busy = true;
        string[] keys = generate ? ["model"] : DiagnosticLine.Names.Keys.ToArray();
        if (!generate) Rows.Clear();
        try
        {
            async Task Check(string key)
            {
                var before = Rows.FirstOrDefault(r => r.Component == key);
                var temp = new DiagnosticLine(key, "checking", 0);
                if (before == null) Rows.Add(temp); else Rows[Rows.IndexOf(before)] = temp;
                var local = key switch
                {
                    "fallback" => app.Reader.HasBrooklyn ? "configured" : "unavailable",
                    "input" => app.Listener.Installed ? "configured" : "unavailable",
                    "notices" => app.Preferences.Notify ? "configured" : "off",
                    _ => null
                };
                var line = local == null ? await Bounded(key, part => api.CheckupAsync(state, key, generate, part), token)
                    : new DiagnosticLine(key, local, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds());
                if (token.IsCancellationRequested || !Enabled || api != app.Api || app.Page != Page.Settings) return;
                int index = Rows.IndexOf(temp);
                if (index >= 0) Rows[index] = line;
            }
            await Task.WhenAll(keys.Select(Check));
        }
        finally { if (!token.IsCancellationRequested) Busy = false; }
    }

    private static string Ms(long? t) => t.HasValue ? $"{t} ms" : "unknown";
    private static string Labels(string[] list) => list.Length == 0 ? "none" : string.Join(", ", list);

    private async Task InspectAsync(MessageRow row)
    {
        if (row.Mine || !row.HasText || row.IsWriting || !app.Chat.Messages.Contains(row)) return;
        if (request == row.RequestId && Why.Length > 0) { Clear(); return; }
        Clear();
        request = row.RequestId;
        app.Ideas.Clear();
        app.Coach.Clear();
        app.Review.Clear();
        await RefreshAsync();
    }

    internal async Task RefreshAsync()
    {
        if (request == Guid.Empty || app.Api is not { } api || app.Chat.ScopeId is not Guid scope) return;
        var token = life.Token;
        try
        {
            var r = await api.WhyAnswerAsync(scope, request, token);
            if (token.IsCancellationRequested || app.Locked || app.Api != api || app.Page != Page.Chat || app.Chat.ScopeId != scope) return;
            var mode = r.Mode switch
            {
                "disabled" => "Memory was off. ", "date_required" => "The search needed a date. ",
                "prompt_upgrade_required" => "This chat uses an older prompt. ", _ => ""
            };
            var notes = r.Notes is { Length: > 0 } ? "Notes for this reply\n" + string.Join("\n", r.Notes) + "\n\n" : "";
            Why = notes + mode + $"Offered to the model · {Labels(r.Offered)}\nCited labels verified against the source list · {Labels(r.Cited)}" +
                $"\n{r.Omitted} omitted · {r.Hidden} unavailable now · {r.Unknown} unrecognized citations · {r.HistoryOmitted} earlier turns omitted" +
                (r.Shortened == true ? " · previous reply shortened" : "") + (r.Truncated ? " · candidate limit reached" : "") +
                $"\nRetrieval {Ms(r.RetrievalMs)} · answer {Ms(r.ResponseMs)}" +
                (r.Legacy ? " · no detailed timing record" :
                    $"\nInput {Ms(r.CaptureMs)} · context {Ms(r.SelectionMs)} · model {Ms(r.ProviderMs)} · first text {Ms(r.FirstMs)} · optional display authorization {Ms(r.OptionalMs)}");
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (!token.IsCancellationRequested)
            {
                Clear();
                app.Notice = "This explanation is unavailable. The answer is unchanged.";
            }
        }
    }

    internal void Clear()
    {
        life.Cancel();
        life.Dispose();
        life = new();
        Rows.Clear();
        Why = "";
        Busy = false;
        request = default;
    }
}
