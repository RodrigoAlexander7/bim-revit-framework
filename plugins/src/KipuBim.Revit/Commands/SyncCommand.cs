using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using KipuBim.Connector.Http;
using KipuBim.Revit.Extraction;
using KipuBim.Revit.Ui;

namespace KipuBim.Revit.Commands;

/// <summary>«Sincronizar con KipuBIM»: el botón de 1 clic de la demo.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class SyncCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var app = commandData.Application;
        var doc = app.ActiveUIDocument.Document;
        try
        {
            using var api = Services.Api();
            var projectId = ProjectResolver.Resolve(app, doc, api);
            if (projectId is null) return Result.Cancelled;

            var read = RevitModelReader.Read(doc);
            if (read.Elements.Count == 0)
            {
                Messages.Info("No hay elementos para sincronizar.",
                    "KipuBIM lee muros, columnas, losas, vigas, cimentación, puertas y ventanas. " +
                    "Revisa que el modelo los tenga en sus categorías reales (no como modelo genérico).");
                return Result.Cancelled;
            }

            var settings = Services.Settings.Load();
            var name = string.IsNullOrEmpty(doc.PathName) ? doc.Title : System.IO.Path.GetFileName(doc.PathName);
            var vm = new SyncViewModel(api, projectId, name, read, settings.OpenWebAfterSync);
            Messages.ShowModal(new SyncWindow(vm), app);
            if (vm.Done && Services.Live is null)
                Services.StartLive(projectId); // a partir de aquí la web puede resaltar en este modelo
            return Result.Succeeded;
        }
        catch (KipuApiException e)
        {
            Messages.Error("No se pudo sincronizar con KipuBIM.", e.Message);
            return Result.Failed;
        }
    }
}
