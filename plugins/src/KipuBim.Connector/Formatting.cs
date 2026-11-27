using System.Globalization;

namespace KipuBim.Connector;

/// <summary>Formato de montos para los mensajes de los plugins (es-PE).</summary>
public static class Formatting
{
    private static readonly CultureInfo Pe = CultureInfo.GetCultureInfo("es-PE");

    public static string Soles(decimal? v) => v is null ? "—" : $"S/ {v.Value.ToString("N2", Pe)}";

    public static string SignedSoles(decimal? v) => v switch
    {
        null => "—",
        > 0 => $"+S/ {v.Value.ToString("N2", Pe)}",
        < 0 => $"−S/ {Math.Abs(v.Value).ToString("N2", Pe)}",
        _ => "S/ 0.00",
    };

    public static string Pct(double? v) => v is null ? "" : $"{(v > 0 ? "+" : "")}{v.Value.ToString("0.0", Pe)} %";
}
