using System.Collections;
using Autodesk.AutoCAD.DatabaseServices;
using KipuBim.Connector.Projects;

namespace KipuBim.AutoCAD;

/// <summary>
/// El proyecto de KipuBIM se guarda dentro del propio .dwg, como propiedad personalizada
/// «KipuBIM_Proyecto» (comando DWGPROPS → pestaña Personalizado). Así cada dibujo sincroniza
/// siempre a su proyecto.
/// </summary>
internal static class ProjectProperty
{
    public const string Key = "KipuBIM_Proyecto";

    public static string? Get(Database db)
    {
        IDictionaryEnumerator props = db.SummaryInfo.CustomProperties;
        while (props.MoveNext())
        {
            if (string.Equals(props.Key as string, Key, StringComparison.OrdinalIgnoreCase))
            {
                var v = (props.Value as string)?.Trim();
                return ProjectRules.IsValidId(v) ? v : null;
            }
        }
        return null;
    }

    /// <summary>Requiere el documento bloqueado (DocumentLock).</summary>
    public static void Set(Database db, string projectId)
    {
        var builder = new DatabaseSummaryInfoBuilder(db.SummaryInfo);
        builder.CustomPropertyTable[Key] = projectId;
        db.SummaryInfo = builder.ToDatabaseSummaryInfo();
    }
}
