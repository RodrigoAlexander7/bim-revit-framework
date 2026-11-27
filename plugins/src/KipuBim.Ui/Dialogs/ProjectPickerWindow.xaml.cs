using System.Windows;

namespace KipuBim.Ui.Dialogs;

public partial class ProjectPickerWindow : Window
{
    public ProjectPickerWindow(ProjectPickerViewModel vm)
    {
        InitializeComponent();
        DataContext = vm;
        vm.Closed += ok => DialogResult = ok;
        Loaded += async (_, _) => await vm.LoadAsync();
    }
}
