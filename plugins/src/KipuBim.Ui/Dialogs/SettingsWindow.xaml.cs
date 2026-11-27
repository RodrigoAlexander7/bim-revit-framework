using System.Windows;

namespace KipuBim.Ui.Dialogs;

public partial class SettingsWindow : Window
{
    public SettingsWindow(SettingsViewModel vm)
    {
        InitializeComponent();
        DataContext = vm;
        vm.Closed += ok => DialogResult = ok;
    }
}
