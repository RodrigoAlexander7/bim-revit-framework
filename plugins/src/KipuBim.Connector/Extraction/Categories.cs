namespace KipuBim.Connector.Extraction;

/// <summary>
/// Categorías de Revit que se sincronizan, por su BuiltInCategory (no por el nombre visible,
/// que cambia con el idioma de Revit: «Muros» / «Walls»).
/// </summary>
public static class Categories
{
    public static readonly IReadOnlyDictionary<string, string> ByBuiltIn = new Dictionary<string, string>
    {
        ["OST_Walls"] = "Walls",
        ["OST_StructuralColumns"] = "Structural Columns",
        ["OST_Columns"] = "Structural Columns",
        ["OST_Floors"] = "Floors",
        ["OST_StructuralFraming"] = "Structural Framing",
        ["OST_StructuralFoundation"] = "Structural Foundations",
        ["OST_Doors"] = "Doors",
        ["OST_Windows"] = "Windows",
        ["OST_Stairs"] = "Stairs",
        ["OST_Roofs"] = "Roofs",
        ["OST_PlumbingFixtures"] = "Plumbing Fixtures",
        ["OST_GenericModel"] = "Generic Models",
    };

    public static readonly IReadOnlyDictionary<string, string> Spanish = new Dictionary<string, string>
    {
        ["Walls"] = "Muros",
        ["Structural Columns"] = "Columnas",
        ["Floors"] = "Losas",
        ["Structural Framing"] = "Vigas",
        ["Structural Foundations"] = "Cimentación",
        ["Doors"] = "Puertas",
        ["Windows"] = "Ventanas",
        ["Stairs"] = "Escaleras",
        ["Roofs"] = "Cubiertas",
        ["Plumbing Fixtures"] = "Aparatos sanitarios",
        ["Generic Models"] = "Modelos genéricos",
    };

    public static string ToContract(string builtInName) =>
        ByBuiltIn.TryGetValue(builtInName, out var c) ? c : builtInName.Replace("OST_", "");

    public static string Label(string contractCategory) =>
        Spanish.TryGetValue(contractCategory, out var s) ? s : contractCategory;
}
