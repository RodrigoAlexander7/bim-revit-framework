using System.Diagnostics;
using System.Windows;
using System.Windows.Interop;
using Autodesk.Revit.UI;

namespace KipuBim.Revit.Ui;

/// <summary>Mensajes con el TaskDialog nativo de Revit y utilidades de ventanas.</summary>
internal static class Messages
{
    public static void Info(string main, string? detail = null)
    {
        var td = new TaskDialog("KipuBIM") { MainInstruction = main, MainContent = detail ?? "", TitleAutoPrefix = false };
        td.Show();
    }

    public static void Error(string main, string? detail = null)
    {
        var td = new TaskDialog("KipuBIM")
        {
            MainInstruction = main,
            MainContent = detail ?? "",
            MainIcon = TaskDialogIcon.TaskDialogIconError,
            TitleAutoPrefix = false,
        };
        td.Show();
    }

    /// <summary>Las ventanas WPF quedan sobre la ventana de Revit (modales, centradas).</summary>
    public static bool? ShowModal(Window window, UIApplication app)
    {
        _ = new WindowInteropHelper(window) { Owner = app.MainWindowHandle };
        return window.ShowDialog();
    }

    public static void OpenUrl(Uri url) =>
        Process.Start(new ProcessStartInfo(url.ToString()) { UseShellExecute = true });
}
