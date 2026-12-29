using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Windows.Input;

namespace Ada.Desktop.Models;

public abstract class Observable : INotifyPropertyChanged
{
    public event PropertyChangedEventHandler? PropertyChanged;

    protected bool Set<T>(ref T field, T value, [CallerMemberName] string? name = null, params string[] also)
    {
        if (EqualityComparer<T>.Default.Equals(field, value)) return false;
        field = value;
        Raise(name);
        foreach (var other in also) Raise(other);
        return true;
    }

    protected void Raise([CallerMemberName] string? name = null)
    {
        PropertyChanged?.Invoke(this, new(name));
        CommandManager.InvalidateRequerySuggested(); // Buttons otherwise only recheck after a click or key press.
    }
}

/// <summary>A button action. While an async action runs, the button cannot start it again.</summary>
public sealed class Command(Func<object?, Task> run, Func<object?, bool>? can = null) : ICommand
{
    private bool running;

    public Command(Action run, Func<bool>? can = null)
        : this(_ => { run(); return Task.CompletedTask; }, can is null ? null : _ => can()) { }
    public Command(Func<Task> run, Func<bool>? can = null) : this(_ => run(), can is null ? null : _ => can()) { }

    public event EventHandler? CanExecuteChanged
    {
        add => CommandManager.RequerySuggested += value;
        remove => CommandManager.RequerySuggested -= value;
    }

    public bool CanExecute(object? parameter) => !running && (can?.Invoke(parameter) ?? true);

    public async void Execute(object? parameter)
    {
        if (!CanExecute(parameter)) return;
        running = true;
        CommandManager.InvalidateRequerySuggested();
        try { await run(parameter); }
        finally
        {
            running = false;
            CommandManager.InvalidateRequerySuggested();
        }
    }
}
