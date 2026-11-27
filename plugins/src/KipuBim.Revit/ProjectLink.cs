using Autodesk.Revit.DB;
using KipuBim.Connector.Projects;

namespace KipuBim.Revit;

/// <summary>
/// El proyecto de KipuBIM vive dentro del propio .rvt, en el campo nativo «Número de proyecto»
/// (Gestionar → Información de proyecto). Así cada archivo sincroniza siempre a su proyecto y
/// nunca se mezclan dos edificios por elegir mal en un selector.
/// </summary>
internal static class ProjectLink
{
    public static string? Get(Document doc)
    {
        var number = doc.ProjectInformation?.Number?.Trim();
        return ProjectRules.IsValidId(number) ? number : null;
    }

    /// <summary>Valor actual aunque no sea un id válido (para explicar qué hay que corregir).</summary>
    public static string? Raw(Document doc) => doc.ProjectInformation?.Number;

    public static void Set(Document doc, string projectId)
    {
        using var t = new Transaction(doc, "KipuBIM: vincular proyecto");
        t.Start();
        doc.ProjectInformation.Number = projectId;
        t.Commit();
    }
}
