namespace Ada.Desktop.Shell;

/// <summary>One ADA per profile and Windows sign-in. Opening it again brings the running one forward.</summary>
public sealed class SingleInstance : IDisposable
{
    private readonly EventWaitHandle signal;
    private readonly RegisteredWaitHandle? wait;

    public SingleInstance(string profile, Action opened)
    {
        signal = new EventWaitHandle(false, EventResetMode.AutoReset, $@"Local\ADA.desktop.{profile}", out var first);
        IsFirst = first;
        if (first) wait = ThreadPool.RegisterWaitForSingleObject(signal, (_, _) => opened(), null, Timeout.Infinite, executeOnlyOnce: false);
        else signal.Set();
    }

    public bool IsFirst { get; }

    public void Dispose()
    {
        wait?.Unregister(null);
        signal.Dispose();
    }
}
