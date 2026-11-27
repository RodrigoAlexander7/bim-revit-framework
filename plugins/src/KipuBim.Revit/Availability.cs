using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace KipuBim.Revit;

/// <summary>Los comandos de modelo solo se habilitan con un proyecto abierto (no en familias).</summary>
public sealed class ProjectDocumentAvailability : IExternalCommandAvailability
{
    public bool IsCommandAvailable(UIApplication applicationData, CategorySet selectedCategories) =>
        applicationData.ActiveUIDocument?.Document is { IsFamilyDocument: false };
}

public sealed class AlwaysAvailable : IExternalCommandAvailability
{
    public bool IsCommandAvailable(UIApplication applicationData, CategorySet selectedCategories) => true;
}
