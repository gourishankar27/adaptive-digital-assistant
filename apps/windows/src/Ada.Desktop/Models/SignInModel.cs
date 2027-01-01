using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed class SignInModel : Observable
{
    private readonly AppModel app;
    private string address = "", username = "", problem = "", hint = "";
    private bool working;

    public SignInModel(AppModel app)
    {
        this.app = app;
        Find = new Command(FindAsync);
    }

    public Command Find { get; }
    public string Address { get => address; set => Set(ref address, value); }
    public string Username { get => username; set => Set(ref username, value); }
    public string Problem { get => problem; set => Set(ref problem, value); }
    public string Hint { get => hint; private set => Set(ref hint, value); }
    public bool Working { get => working; private set => Set(ref working, value, also: [nameof(Ready)]); }
    public bool Ready => !working;

    public async Task FindAsync()
    {
        if (app.Fixture is { } fixture)
        {
            Address = fixture.Text;
            Hint = "Isolated ADA test server";
            return;
        }
        if (Working) return;
        Working = true;
        Problem = "";
        Hint = "Looking for ADA on this PC";
        try
        {
            using var limit = new CancellationTokenSource(TimeSpan.FromSeconds(20));
            var found = await ServerFinder.FindAsync(limit.Token);
            if (found is null) Hint = "ADA was not found on this PC. Type the same address your phone uses.";
            else
            {
                Address = found.Text;
                Hint = "Found ADA running on this PC.";
            }
        }
        catch (OperationCanceledException) { Hint = "ADA was not found on this PC. Type the same address your phone uses."; }
        finally { Working = false; }
    }

    public async Task SubmitAsync(string password)
    {
        if (Working) return;
        Hint = "";
        if (!ServerAddress.TryParse(Address, out var server, out var wrong)) { Problem = wrong; return; }
        if (string.IsNullOrWhiteSpace(Username) || password.Length == 0) { Problem = "Enter your username and password."; return; }
        Working = true;
        Problem = "";
        try
        {
            await app.SignInAsync(server, Username.Trim(), password);
            Username = "";
        }
        catch (AdaException error) { Problem = error.Friendly; }
        finally { Working = false; }
    }
}
