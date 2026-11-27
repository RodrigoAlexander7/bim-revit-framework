using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using KipuBim.Connector.Http;
using KipuBim.Revit.Ui;
using KipuBim.Ui.Dialogs;

namespace KipuBim.Revit.Commands;

/// <summary>Vincular (o cambiar) el proyecto de KipuBIM de este archivo.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class LinkProjectCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var app = commandData.Application;
        try
        {
            using var api = Services.Api();
            var id = ProjectResolver.Resolve(app, app.ActiveUIDocument.Document, api, forceAsk: true);
            if (id is null) return Result.Cancelled;
            Messages.Info($"Archivo vinculado al proyecto «{id}».",
                "Quedó guardado en Gestionar → Información de proyecto → Número de proyecto. Guarda el archivo para conservarlo.");
            return Result.Succeeded;
        }
        catch (KipuApiException e)
        {
            Messages.Error("No se pudo consultar el servidor de KipuBIM.", e.Message);
            return Result.Failed;
        }
    }
}

/// <summary>Activa o detiene el resaltado en vivo desde la Web App.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class LiveCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var app = commandData.Application;
        if (Services.Live is not null)
        {
            Services.StopLive();
            SetButton(active: false);
            return Result.Succeeded;
        }
        try
        {
            using var api = Services.Api();
            var id = ProjectResolver.Resolve(app, app.ActiveUIDocument.Document, api);
            if (id is null) return Result.Cancelled;
            Services.StartLive(id);
            SetButton(active: true);
            Messages.Info("Resaltado en vivo activado.",
                $"Al hacer clic en una alerta del proyecto «{id}» en la Web App, el elemento se seleccionará y se pintará de rojo en la vista activa.");
            return Result.Succeeded;
        }
        catch (KipuApiException e)
        {
            Messages.Error("No se pudo activar el resaltado en vivo.", e.Message);
            return Result.Failed;
        }
    }

    internal static void SetButton(bool active)
    {
        if (Services.LiveButton is not { } b) return;
        b.ItemText = active ? "Detener\nresaltado" : "Activar\nresaltado";
        b.ToolTip = active
            ? "Resaltado en vivo ACTIVO: los clics en la Web App se ven aquí. Pulsa para detenerlo."
            : "Al hacer clic en una alerta de la Web App, el elemento se selecciona y se pinta de rojo aquí.";
    }
}

/// <summary>Quita los colores que KipuBIM aplicó en la vista.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class ClearHighlightCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var uidoc = commandData.Application.ActiveUIDocument;
        Services.Highlighter.Clear(uidoc.Document);
        uidoc.Selection.SetElementIds([]);
        return Result.Succeeded;
    }
}

/// <summary>Abre el proyecto en la Web App.</summary>
[Transaction(TransactionMode.ReadOnly)]
public sealed class OpenWebCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var doc = commandData.Application.ActiveUIDocument.Document;
        using var api = Services.Api();
        var id = ProjectLink.Get(doc);
        Messages.OpenUrl(id is null ? api.ServerUrl : api.WebUrl(id));
        return Result.Succeeded;
    }
}

/// <summary>Servidor y preferencias.</summary>
[Transaction(TransactionMode.ReadOnly)]
public sealed class SettingsCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var ok = Messages.ShowModal(new SettingsWindow(new SettingsViewModel(Services.Settings)), commandData.Application);
        if (ok == true && Services.Live is { } live)
            Services.StartLive(live.ProjectId); // reconecta con el servidor nuevo
        return Result.Succeeded;
    }
}
