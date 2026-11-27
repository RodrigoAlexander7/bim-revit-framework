using Autodesk.Revit.UI;
using KipuBim.Revit.Commands;
using KipuBim.Revit.Live;
using KipuBim.Ui;

namespace KipuBim.Revit;

/// <summary>
/// Punto de entrada del plugin: crea la pestaña «KipuBIM» en la cinta de Revit y el evento
/// externo que aplica el resaltado que pide la Web App.
/// </summary>
public sealed class App : IExternalApplication
{
    internal const string TabName = "KipuBIM";

    public Result OnStartup(UIControlledApplication application)
    {
        // El ExternalEvent debe crearse en un contexto válido de la API (aquí).
        Services.Initialize(new HighlightHandler());
        try
        {
            application.CreateRibbonTab(TabName);
        }
        catch (Autodesk.Revit.Exceptions.ArgumentException)
        {
            // la pestaña ya existe (otra versión del plugin cargada)
        }

        var sync = application.CreateRibbonPanel(TabName, "Presupuesto 5D");
        AddButton(sync, typeof(SyncCommand), "Sincronizar", "sync",
            "Envía el modelo a KipuBIM: el motor calcula el presupuesto, la auditoría y el Budget Diff.",
            "Extrae ElementId, geometría (m, m², m³), nivel, material y elementos alojados de muros, " +
            "columnas, losas, vigas, cimentación, puertas y ventanas. Nada se modifica en el modelo.");
        AddButton(sync, typeof(OpenWebCommand), "Abrir\nen la web", "web",
            "Abre el proyecto en la Web App de KipuBIM (alertas, Budget Diff, escenarios).");

        var live = application.CreateRibbonPanel(TabName, "Resaltado en vivo");
        Services.LiveButton = AddButton(live, typeof(LiveCommand), "Activar\nresaltado", "live",
            "Al hacer clic en una alerta de la Web App, el elemento se selecciona y se pinta de rojo aquí.",
            "Mantiene una conexión con el servidor mientras está activo.");
        AddButton(live, typeof(ClearHighlightCommand), "Limpiar\nresaltado", "clear",
            "Quita los colores que KipuBIM aplicó en la vista.");

        var project = application.CreateRibbonPanel(TabName, "Proyecto");
        AddButton(project, typeof(LinkProjectCommand), "Vincular\nproyecto", "link",
            "Elige o crea el proyecto de KipuBIM de este archivo.",
            "Se guarda en Gestionar → Información de proyecto → Número de proyecto.");
        AddButton(project, typeof(SettingsCommand), "Configuración", "settings",
            "Dirección del servidor de KipuBIM y preferencias.");
        return Result.Succeeded;
    }

    public Result OnShutdown(UIControlledApplication application)
    {
        Services.Shutdown();
        return Result.Succeeded;
    }

    private static PushButton AddButton(RibbonPanel panel, Type command, string text, string icon,
        string tooltip, string? longDescription = null)
    {
        var data = new PushButtonData(command.FullName, text, command.Assembly.Location, command.FullName)
        {
            ToolTip = tooltip,
            LongDescription = longDescription ?? "",
            Image = Icons.Get(icon, 16),
            LargeImage = Icons.Get(icon, 32),
            AvailabilityClassName = typeof(ProjectDocumentAvailability).FullName,
        };
        if (command == typeof(SettingsCommand)) data.AvailabilityClassName = typeof(AlwaysAvailable).FullName;
        return (PushButton)panel.AddItem(data);
    }
}
