namespace Ada.Client;

public enum Failure
{
    /// <summary>The request never reached ADA, so nothing happened there.</summary>
    Offline,
    /// <summary>The connection broke after sending. ADA may or may not have acted.</summary>
    Uncertain,
    SignedOut,
    Hidden,
    Changed,
    Expired,
    Invalid,
    TooLarge,
    Busy,
    Server,
    Unexpected,
}

public sealed class AdaException(Failure failure, string code = "", int status = 0, TimeSpan? retryAfter = null, Exception? inner = null)
    : Exception($"{failure} {code}".Trim(), inner)
{
    public Failure Failure { get; } = failure;
    /// <summary>The server's sanitized error code. Never contains message text.</summary>
    public string Code { get; } = code;
    public int Status { get; } = status;
    public TimeSpan? RetryAfter { get; } = retryAfter;

    /// <summary>A sentence for a person, without technical codes.</summary>
    public string Friendly => (Failure, Code) switch
    {
        (_, "invalid_login") => "That username or password is not right.",
        (_, "generation_capacity_busy") => "ADA is still working on another answer. Try again in a moment.",
        (_, "request_in_progress") => "ADA is already answering this.",
        (_, "outreach_changed" or "work_revision_conflict") => "This changed on another device. It has been reloaded.",
        (_, "journal_unsafe_folder") => "The journal folder on your ADA laptop is not private enough to use. Fix its permissions there first.",
        (Failure.Offline, _) => "ADA can't be reached. Check that it is running and Tailscale is connected.",
        (Failure.Uncertain, _) => "The connection dropped before ADA confirmed. Check before trying again.",
        (Failure.SignedOut, _) => "You need to sign in again.",
        (Failure.Hidden, _) => "That is no longer available.",
        (Failure.Changed, _) => "This changed on another device. Reload and try again.",
        (Failure.Expired, "private_content_deleted") => "This conversation or reply was deleted. Refresh your library.",
        (_, "recovery_record_unavailable") => "The backup record needs verification. Reconnect to check the deletion before trying again.",
        (Failure.Expired, _) => "That took too long, so it expired. Try again.",
        (Failure.Invalid, _) => "ADA did not accept that. Check it and try again.",
        (Failure.TooLarge, _) => "That is too long for ADA.",
        (Failure.Busy, _) => "ADA is busy. Try again in a moment.",
        (Failure.Server, _) => "ADA had a problem. Try again in a moment.",
        _ => "ADA sent something this app does not understand. It may need an update.",
    };
}
