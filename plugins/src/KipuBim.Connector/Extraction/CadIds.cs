using System.Globalization;

namespace KipuBim.Connector.Extraction;

/// <summary>
/// Ids de los elementos del plano 2D. El backend nombra cada entidad DXF como «DXF-&lt;handle&gt;»
/// y el handle del DXF exportado es el mismo del DWG: así el plugin de AutoCAD encuentra la
/// entidad exacta cuando la Web App pide resaltarla.
/// </summary>
public static class CadIds
{
    public const string Prefix = "DXF-";

    public static bool TryParseHandle(string id, out long handle)
    {
        handle = 0;
        return id.StartsWith(Prefix, StringComparison.Ordinal)
               && long.TryParse(id.AsSpan(Prefix.Length), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out handle)
               && handle > 0;
    }

    public static string FromHandle(long handle) => $"{Prefix}{handle:X}";
}
