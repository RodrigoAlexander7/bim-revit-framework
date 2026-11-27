using System.Windows;

namespace KipuBim.Revit.Ui;

internal sealed partial class SyncWindow : Window
{
    public SyncWindow(SyncViewModel vm)
    {
        InitializeComponent();
        DataContext = vm;
        Loaded += async (_, _) => await vm.LoadAsync();
    }
}
