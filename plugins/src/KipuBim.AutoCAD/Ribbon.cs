using System.Windows.Controls;
using System.Windows.Input;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.Windows;
using KipuBim.Ui;

namespace KipuBim.AutoCAD;

/// <summary>
/// Pestaña «KipuBIM» de la cinta. Cada botón ejecuta su comando por la línea de comandos,
/// igual que los botones propios de AutoCAD (queda en el historial y se puede repetir con Enter).
/// </summary>
internal static class Ribbon
{
    private const string TabId = "KIPUBIM_TAB";

    public static void Create()
    {
        var ribbon = ComponentManager.Ribbon;
        if (ribbon is null || ribbon.FindTab(TabId) is not null) return;

        var tab = new RibbonTab { Title = "KipuBIM", Id = TabId };
        tab.Panels.Add(Panel("Plano 2D",
            Button("Sincronizar", "sync", "KIPUSYNC",
                "Revisa el plano y lo envía a KipuBIM (capas MUROS, COLUMNAS, LOSAS) para cruzarlo con el modelo 3D."),
            Button("Revisar\nplano", "check", "KIPUREVISAR",
                "Revisa las reglas del plano (polilíneas cerradas, bloques, unidades) y selecciona lo que hay que corregir.")));
        tab.Panels.Add(Panel("Resaltado en vivo",
            Button("Resaltado\nen vivo", "live", "KIPURESALTAR",
                "Activa o detiene la conexión: al hacer clic en una alerta en la Web App, la entidad se selecciona aquí.")));
        tab.Panels.Add(Panel("Proyecto",
            Button("Vincular\nproyecto", "link", "KIPUPROYECTO", "Elige o crea el proyecto de KipuBIM de este dibujo."),
            Button("Abrir\nen la web", "web", "KIPUWEB", "Abre el proyecto en la Web App."),
            Button("Configuración", "settings", "KIPUCONFIG", "Dirección del servidor de KipuBIM.")));
        ribbon.Tabs.Add(tab);
    }

    private static RibbonPanel Panel(string title, params RibbonButton[] buttons)
    {
        var source = new RibbonPanelSource { Title = title };
        foreach (var b in buttons) source.Items.Add(b);
        return new RibbonPanel { Source = source };
    }

    private static RibbonButton Button(string text, string icon, string command, string tooltip) => new()
    {
        Text = text,
        ShowText = true,
        ShowImage = true,
        Size = RibbonItemSize.Large,
        Orientation = Orientation.Vertical,
        Image = Icons.Get(icon, 16),
        LargeImage = Icons.Get(icon, 32),
        ToolTip = new RibbonToolTip { Title = text.Replace('\n', ' '), Content = tooltip, Command = command },
        CommandParameter = command,
        CommandHandler = new SendCommand(),
    };

    /// <summary>Envía el comando a la línea de comandos del dibujo activo.</summary>
    private sealed class SendCommand : ICommand
    {
        public event EventHandler? CanExecuteChanged
        {
            add { }
            remove { }
        }

        public bool CanExecute(object? parameter) => true;

        public void Execute(object? parameter)
        {
            if (parameter is RibbonButton { CommandParameter: string cmd })
                Application.DocumentManager.MdiActiveDocument?.SendStringToExecute($"_{cmd} ", true, false, true);
        }
    }
}
