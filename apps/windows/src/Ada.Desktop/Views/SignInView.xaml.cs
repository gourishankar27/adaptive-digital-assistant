using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class SignInView : UserControl
{
    public SignInView() => InitializeComponent();

    private void OnKey(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter) Submit(sender, e);
    }

    private async void Submit(object sender, RoutedEventArgs e)
    {
        if (DataContext is not SignInModel model) return;
        var password = Password.Password;
        Password.Clear(); // Kept only for this one request.
        await model.SubmitAsync(password);
    }
}
