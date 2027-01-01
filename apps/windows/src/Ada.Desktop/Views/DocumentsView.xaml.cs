using Ada.Desktop.Models;
using System.Windows;

namespace Ada.Desktop.Views;

public partial class DocumentsView : System.Windows.Controls.UserControl
{
    public DocumentsView()=>InitializeComponent();
    private void Over(object sender,DragEventArgs e)
    {
        e.Handled=true;
        e.Effects=e.Data.GetDataPresent(DataFormats.FileDrop,false)?DragDropEffects.Copy:DragDropEffects.None;
    }
    private async void OnFile(object sender,DragEventArgs e)
    {
        e.Handled=true;
        if(DataContext is MindModel mind && e.Data.GetData(DataFormats.FileDrop,false) is string[] {Length:1} paths)
            await mind.Panel.DropAsync(paths[0]);
    }
}
