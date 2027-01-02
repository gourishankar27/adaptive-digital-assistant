using System.Text.Json.Serialization;

namespace Ada.Client;

public sealed record LoginReply(string AccessToken, string RefreshToken, Guid SessionId, long AccessExpiresAt, long ExpiresAt);
public sealed record Me(Guid Id, string Name, long DataEpoch);
public sealed record Health(string Status, string Schema = "");
public sealed record Acknowledgement(string Status);

/// <summary>What this server offers. Anything missing or switched off is shown as off, not broken.</summary>
public sealed record Capabilities
{
    public string ConversationLibrary { get; init; } = "disabled";
    public string ApiVersion { get; init; } = "";
    public string? NewChatPromptVersion { get; init; }
    public string Authority { get; init; } = "";
    public bool Chat { get; init; }
    public bool Streaming { get; init; }
    public string Provider { get; init; } = "";
    public string Model { get; init; } = "";
    public string WorkProtocol { get; init; } = "disabled";
    public string GoalCoaching { get; init; } = "disabled";
    public string CoachingSteps { get; init; } = "disabled";
    public string JournalProtocol { get; init; } = "disabled";
    public string StudyProtocol {get;init;}="disabled";
    public string DebateProtocol {get;init;}="disabled";
    public string StudyQuestions {get;init;}="disabled";
    public string LifeProtocol {get;init;}="disabled";
    public string BedtimeProtocol {get;init;}="disabled";
    public string ObservationProtocol {get;init;}="disabled";
    public string HistoryProtocol {get;init;}="disabled";
    public string RecapWriting {get;init;}="disabled";
    public string PrivateDeletion {get;init;}="disabled";
    public string OutreachProtocol { get; init; } = "disabled";
    public bool OutreachFocus { get; init; }
    public string SchedulingProtocol { get; init; } = "disabled";
    public string LaptopVoice { get; init; } = "disabled";
    public string MemoryProposals { get; init; } = "";
    public bool StructuredMemory { get; init; }
    public string PdfIngestion { get; init; } = "disabled";
    public string WebResearch { get; init; } = "disabled";
    public bool SpaceManagement { get; init; }

    [JsonIgnore] public bool HasWork => WorkProtocol == "ada-work-v1";
    [JsonIgnore] public bool HasJournal => JournalProtocol == "ada-journal-v1";
    [JsonIgnore] public bool HasModes => OutreachProtocol == "ada-outreach-v1";
    [JsonIgnore] public bool HasReminders => SchedulingProtocol == "ada-scheduling-v1";
    [JsonIgnore] public bool HasLaptopVoice => LaptopVoice == "ada-laptop-voice-v1";
}

public sealed record Personality(Guid Id, string Name, string Style, string Warmth, string Detail);
public sealed record PersonalityInput(string Name = "ADA", string Style = "conversational", string Warmth = "warm", string Detail = "balanced");
public sealed record Scope(Guid Id, string Name, string Kind, long CreatedAt);
public sealed record Conversation(Guid Id, string Title, Guid ScopeId, string ScopeKind, long Revision, long CreatedAt);
public sealed record NewConversation(Guid PersonalityId, string Title, Guid? ScopeId);

public sealed record ChatEvent(Guid Id, string Role, string Content, string TrustClass, Guid RequestId, string RequestStatus, long CreatedAt);
public sealed record ChatInput(Guid RequestId, string Content, bool UseMemory, bool UseDocuments);

public sealed record Evidence(Guid SourceVersionId, int SpanStart, int SpanEnd, string Quote, string ContentHash);
public sealed record Citation(string Label, string Subject, string Predicate, string Value, string Kind, bool Conflict, Evidence Evidence);
public sealed record DocumentCitation(string Label, string Filename, int LineStart, int LineEnd, Evidence Evidence);

public sealed record Reply(Guid RequestId, Guid ConversationId, string Status, string? Response, string? ErrorCode, int Attempt)
{
    public IReadOnlyList<Citation> Citations { get; init; } = [];
    public IReadOnlyList<DocumentCitation> DocumentCitations { get; init; } = [];
}

public sealed record StreamStatus(Guid RequestId, Guid ConversationId, int Attempt, bool Available, string StreamState,
    long Sequence, long ReplayAfter, string Provisional, Reply Result);
public sealed record CancelInput(int Attempt);
public sealed record CancelReceipt(Guid RequestId, int Attempt, string Outcome, string ObservedState);

public sealed record SourcePin(Guid SourceVersionId, int Version, string ContentHash, int SpanStart, int SpanEnd);
public sealed record WorkFields(string Kind, string Description, string Status = "planned")
{
    public Guid? GoalId { get; init; }
    public Guid? OriginRequestId { get; init; }
    public string? DueLocal { get; init; }
    public string? Timezone { get; init; }
    public string Fold { get; init; } = "reject";
    public IReadOnlyList<SourcePin> Pins { get; init; } = [];
}
public sealed record WorkItem(Guid Id, Guid ScopeId, int Revision, WorkFields Fields, long? DueAt, bool Overdue, long CreatedAt, long UpdatedAt)
{
    public string Provenance { get; init; } = "";
    public Guid? ScheduleId { get; init; }
}
public sealed record WorkWrite(Guid OperationId, int ExpectedRevision, WorkFields Fields)
{
    public string Review { get; } = "confirm";
    public string ReminderChoice { get; } = "none";
    public string? PreviewHash { get; init; }
}
public sealed record WorkPreview(string PreviewHash, long? DueAt);
public sealed record WorkReceipt(Guid OperationId, string Action, string State, Guid? ItemId, int? Revision);

public sealed record ModePanel(string Selected, string Zone, int QuietStart, int QuietEnd, bool Enabled, bool Paused, bool Speech,
    bool Notices, Guid ScopeId, string Effective, string Reason, long Epoch, int Revision, long FocusUntil);
public sealed record ModeChange(Guid OperationId, long ExpectedEpoch, int ExpectedRevision, string Selected, string Zone,
    int QuietStart, int QuietEnd, bool Enabled, bool Paused, bool Speech, bool Notices);
public sealed record FocusChange(Guid OperationId, long ExpectedEpoch, int ExpectedRevision, int Minutes, bool AllowDue);

public sealed record SchedulePolicy(int Revision, bool Enabled, bool GloballyEnabled);
public sealed record ReminderItem(Guid Id, Guid ScopeId, string Kind, string? Text, string State, long AvailableAt, long ExpiresAt);
public sealed record ReminderAction(Guid OperationId, string Action);
public sealed record ReminderReceipt(Guid OperationId, string Action, string State);

public sealed record Claim(Guid Id, Guid ScopeId, string Subject, string Predicate, string Value, string Kind, string Status,
    long ValidFrom, long CreatedAt, Evidence Evidence, long? SourceCreatedAt = null);

/// <summary>Kept as raw JSON so the exact reviewed suggestion goes back unchanged.</summary>
public sealed record Proposal(Guid Id, Guid ScopeId, string Status, int Revision, System.Text.Json.JsonElement Candidate,
    string ReviewHash, IReadOnlyList<ProposalConflict> Conflicts)
{
    [JsonIgnore] public string Subject => Field("subject");
    [JsonIgnore] public string Predicate => Field("predicate");
    [JsonIgnore] public string Value => Field("value");
    [JsonIgnore] public string Kind => Field("kind");
    private string Field(string name) =>
        Candidate.TryGetProperty(name, out var value) && value.ValueKind == System.Text.Json.JsonValueKind.String ? value.GetString()! : "";
}
public sealed record ProposalConflict(Guid Id, string Value, string Status);
public sealed record ProposalReview(int Revision, string ReviewHash, System.Text.Json.JsonElement Candidate, Guid ReviewId,
    string Decision, string Annotation);
public sealed record ProposalReceipt(Guid Id, Guid ProposalId, string Decision);

public sealed record JournalAccess(Guid ScopeId, long Epoch, long Sequence, int Revision, bool Enabled, int? RetentionDays, string Warning);
public sealed record JournalConsent(Guid OperationId, long ExpectedEpoch, long ExpectedSequence, int ExpectedRevision, bool Enabled)
{
    public string Review { get; } = "confirm";
}
public sealed record JournalSearch(string Query = "", int Offset = 0);
public sealed record JournalHeader(Guid EntryId, string Filename, string Day, string Label);
public sealed record JournalPage(IReadOnlyList<JournalHeader> Items, int Invalid, bool More);
public sealed record JournalEntry(Guid EntryId, string Filename, string Day, string Text);
public sealed record JournalChange(Guid OperationId, long ExpectedEpoch, long ExpectedSequence, int ExpectedRevision,
    Guid EntryId, string Day, string Text)
{
    public string Action { get; } = "create";
    public string Label { get; } = "typed";
}
public sealed record JournalReview(Guid OperationId, string Destination, string Content, bool Overwrite, bool Conflict,
    long IssuedAt, string PreviewHash);
public sealed record JournalConfirm(JournalChange Change, long IssuedAt, string PreviewHash)
{
    public string Review { get; } = "confirm";
}
public sealed record JournalReceipt(Guid OperationId, string State, string Filename);
