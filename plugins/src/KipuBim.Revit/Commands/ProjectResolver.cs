using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using KipuBim.Connector.Http;
using KipuBim.Revit.Ui;
using KipuBim.Ui.Dialogs;

namespace KipuBim.Revit.Commands;

/// <summary>Obtiene el proyecto del archivo; si no está vinculado, pide vincularlo una vez.</summary>
internal static class ProjectResolver
{
    public static string? Resolve(UIApplication app, Document doc, KipuApiClient api, bool forceAsk = false)
    {
        var current = ProjectLink.Get(doc);
        if (current is not null && !forceAsk) return current;

        var raw = ProjectLink.Raw(doc);
        if (!forceAsk && !string.IsNullOrWhiteSpace(raw))
        {
            Messages.Info("El «Número de proyecto» de este archivo no es un identificador de KipuBIM.",
                $"Dice «{raw}». Elige o crea el proyecto en el siguiente diálogo y se reemplazará.");
        }
        var vm = new ProjectPickerViewModel(api, string.IsNullOrEmpty(doc.PathName) ? doc.Title : doc.PathName, current);
        if (Messages.ShowModal(new ProjectPickerWindow(vm), app) != true || vm.Result is null) return null;
        ProjectLink.Set(doc, vm.Result.ProjectId);
        return vm.Result.ProjectId;
    }
}
