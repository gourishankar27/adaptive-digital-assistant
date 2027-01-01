using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record DecisionRow(Decision Entry)
{
    public string When => DateTimeOffset.FromUnixTimeMilliseconds(Entry.At).ToLocalTime().ToString("g");
    public string Source => Entry.Producer switch
    {
        "goal" => "Goal follow-up",
        "ideas" => "Original suggestion",
        "requested_return" => "Requested return",
        "correction" => "Correction",
        "followup" => "Follow-up",
        "curiosity" => "Question",
        _ => "Optional addition"
    };
    public string Outcome => Entry.Outcome switch
    {
        "eligible" => "The checks passed",
        "authorized" => "Allowed once · display unconfirmed",
        "rendered" => "Displayed",
        "revoked" => "Topic paused",
        "acknowledged" => "Acknowledged",
        "invalidated" => "Withheld after a change",
        "abstained" => "ADA chose to say nothing",
        "invalid" => "Rejected by validation",
        "skipped" => "Skipped before generation",
        "corrected" => "Corrected",
        "timeout" => "Generation timed out",
        _ => "Status unavailable"
    };
    public string Cause => Entry.Cause switch
    {
        "completed_turn" => "After a reply",
        "policy_change" => "Settings changed",
        "owner_feedback" when Entry.Outcome == "rendered" => "Display confirmed by the app",
        "owner_feedback" => "Your feedback",
        "model" => "Model response",
        "quiet_window" => "Background work",
        _ => "Unknown"
    };
    public bool HasExplanation => !string.IsNullOrWhiteSpace(Entry.Explanation);
    public bool CanControl => Entry.CanStop || Entry.CanResume;
    public string Control => Entry.CanStop ? "Stop this topic" : "Allow this topic again";
}

public sealed partial class MindModel
{
    private DecisionPage? timeline;
    private string reason = "";
    public string Reason { get => reason; private set => Set(ref reason, value); }

    private async Task ExplainAsync(object? input)
    {
        if (input is not DecisionRow row || state?.ScopeId is not Guid scope || app.Api is not { } api ||
            timeline?.Items.Contains(row.Entry) != true || !app.Status.Details) return;
        var mine = Start();
        Reason = "";
        try
        {
            var detail = await api.WhyAsync(scope, row.Entry.Id, false, mine.Token);
            if (!Current(mine, api) || !app.Status.Details) return;
            Reason = row.Source + " · " + row.When + "  " + string.Join(" ", detail.Checks)
                + (detail.Assessment == null ? "" : "  ADA’s assessment · " + detail.Assessment);
        }
        catch (OperationCanceledException) when (mine.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (Current(mine, api)) { Timeline(null); Reason = "That decision is no longer available."; }
        }
        finally
        {
            if (request == mine) { request = null; Working = false; }
            mine.Dispose();
        }
    }
    public DecisionRow[] Decisions => timeline?.Items.Select(d => new DecisionRow(d)).ToArray() ?? [];
    public bool HasMore => timeline?.Cursor != null;
    public bool HasDecisions => timeline?.Items.Length > 0;
    public string Summary => timeline is null ? "Allow decision history for this space to see what happens."
        : timeline.Filtered > 0 ? $"{timeline.Filtered} unavailable entries hidden."
        : HasDecisions ? "Recorded checks · newest first" : "No optional decisions in this space yet.";

    private void Timeline(DecisionPage? page)
    {
        timeline = page;
        Reason = "";
        Raise(nameof(Decisions));
        Raise(nameof(Summary));
        Raise(nameof(HasMore));
        Raise(nameof(HasDecisions));
    }

    private async Task ControlAsync(object? parameter)
    {
        if (parameter is not DecisionRow selected || !CanChange || !selected.CanControl ||
            app.Api is not { } api || space?.Id is not Guid scope || state is null ||
            timeline is null || !timeline.Items.Contains(selected.Entry)) return;
        var mine = Start();
        try
        {
            await api.DecisionActionAsync(scope, selected.Entry.Id,
                selected.Entry.CanStop ? "stop_topic" : "resume_topic", state, mine.Token);
            if (Current(mine, api)) await LoadAsync();
        }
        catch (OperationCanceledException) when (mine.IsCancellationRequested) { }
        catch (AdaException error)
        {
            if (Current(mine, api)) { Timeline(null); Message = error.Friendly; }
        }
        finally
        {
            if (request == mine) { request = null; Working = false; }
            mine.Dispose();
        }
    }
}
