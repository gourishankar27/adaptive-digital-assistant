using System.Windows;
using System.Windows.Controls;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class DiagramView : UserControl
{
    public DiagramView()=>InitializeComponent();
    private void MeasurePlot(object sender,SizeChangedEventArgs args)
    {
        Frame.Visibility=ExamplePlot.Fits(args.NewSize.Width,178)?Visibility.Visible:Visibility.Collapsed;
    }
}
