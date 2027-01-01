using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class MindModel
{
    private OwnerClock? localClock;
    private string? machineZone;
    private string editZone = "";
    public bool HasClock => localClock != null;
    internal string SuggestedZone => localClock?.Zone ?? machineZone ?? "";
    public bool ClockChanged => HasClock && localClock!.Zone != null && machineZone != null && machineZone != localClock.Zone;
    public string CurrentTimeZone => localClock?.Zone == null ? "No time zone selected." :
        $"Using {localClock.Zone} for all spaces where time is allowed.";
    public string OfferedZone => machineZone == null ? "Enter a time zone such as Europe/Paris." :
        ClockChanged ? $"Windows suggests {machineZone}. Your saved choice is still in effect." : $"Windows suggests {machineZone}.";
    public string EditZone { get => editZone; set => Set(ref editZone, value); }

    internal static string? MapZone(string id)
    {
        if (id == "UTC") return id;
        if (TimeZoneInfo.TryConvertWindowsIdToIanaId(id, out var mapped)) return mapped;
        return id.Contains('/') && TimeZoneInfo.TryConvertIanaIdToWindowsId(id, out _) ? id : null;
    }

    internal void ObserveZone(bool startup = false)
    {
        if (app.Locked || app.Link != Link.Online || !Available) return;
        string? observed;
        try
        {
            if (app.Fixture != null) observed = "UTC";
            else
            {
                TimeZoneInfo.ClearCachedData();
                observed = MapZone(TimeZoneInfo.Local.Id);
            }
        }
        catch (Exception ex) when (ex is InvalidTimeZoneException or TimeZoneNotFoundException) { observed = null; }
        if (observed == machineZone) return;
        machineZone = observed;
        Raise(nameof(OfferedZone));
        Raise(nameof(ClockChanged));
        if (!startup && ClockChanged) app.Notice = "Your Windows time zone changed. Review the time setting in Mind.";
    }

    private void ClockView(OwnerClock? value, bool replace = false)
    {
        if (replace || value == null || value.ClockRevision != localClock?.ClockRevision)
            EditZone = value == null ? "" : value.Zone ?? machineZone ?? "";
        localClock = value;
        Raise(nameof(HasClock));
        Raise(nameof(CurrentTimeZone));
        Raise(nameof(OfferedZone));
        Raise(nameof(ClockChanged));
    }

    private async Task SetZoneAsync(string? zone)
    {
        if (app.Api is not { } api || !CanChange || localClock is not { } old || space?.Id is not Guid scope) return;
        var mine = Start();
        try
        {
            await api.ClockAsync(scope, mine.Token, old, zone);
            if (Current(mine, api)) await LoadAsync();
        }
        catch (OperationCanceledException) when (mine.IsCancellationRequested) { }
        catch (AdaException error)
        {
            if (Current(mine, api))
                Message = error.Failure == Failure.Invalid ? "Check the time zone name and try again." : error.Friendly;
        }
        finally
        {
            if (request == mine) { request = null; Working = false; }
            mine.Dispose();
        }
    }
}
