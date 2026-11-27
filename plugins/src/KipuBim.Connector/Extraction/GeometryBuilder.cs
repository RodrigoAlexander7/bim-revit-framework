namespace KipuBim.Connector.Extraction;

/// <summary>Cara de un sólido ya en unidades internas de Revit (pies, pies²).</summary>
public readonly record struct FaceSample(double AreaFt2, double NormalZ);

/// <summary>Lo que el lector de Revit sabe de un elemento, todavía en unidades internas (pies).</summary>
public sealed record GeometrySample
{
    public double? VolumeFt3 { get; init; }
    public double? LengthFt { get; init; }
    public double? HeightFt { get; init; }
    public double? ThicknessFt { get; init; }
    public double? WidthFt { get; init; }
    /// <summary>Área de una cara según Revit (muros: área neta de vanos; losas: área en planta).</summary>
    public double? AreaFt2 { get; init; }
    public IReadOnlyList<FaceSample> Faces { get; init; } = [];
    public (double X, double Y, double Z)? BboxMinFt { get; init; }
    public (double X, double Y, double Z)? BboxMaxFt { get; init; }
}

/// <summary>
/// Convierte la geometría de Revit (pies) al contrato (metros) y deriva el área lateral.
/// Es código puro: se prueba sin Revit.
/// </summary>
public static class GeometryBuilder
{
    public const double FtToM = 0.3048;
    public const double Ft2ToM2 = FtToM * FtToM;
    public const double Ft3ToM3 = Ft2ToM2 * FtToM;
    /// <summary>Una cara es "vertical" si su normal es casi horizontal (|nz| &lt; 0.1 ≈ 84°).</summary>
    public const double VerticalTolerance = 0.1;

    public static double? Round(double? v, int digits = 4) => v is null ? null : Math.Round(v.Value, digits);

    /// <summary>Suma de las caras verticales (encofrado de columnas y vigas, tarrajeo de muros).</summary>
    public static double LateralAreaFt2(IEnumerable<FaceSample> faces) =>
        faces.Where(f => Math.Abs(f.NormalZ) < VerticalTolerance).Sum(f => f.AreaFt2);

    public static Contract.Geometry Build(string category, GeometrySample s)
    {
        double? lateral = s.Faces.Count > 0 ? LateralAreaFt2(s.Faces) * Ft2ToM2 : null;
        if (category == "Walls" && s.AreaFt2 is { } a)
            lateral = 2 * a * Ft2ToM2; // ambas caras netas (sin vanos), como el tarrajeo
        if (category == "Floors")
            lateral = null; // en losas importa el área en planta, no los cantos
        return new Contract.Geometry
        {
            LengthM = Round(s.LengthFt * FtToM),
            HeightM = Round(s.HeightFt * FtToM),
            ThicknessM = Round(s.ThicknessFt * FtToM),
            WidthM = Round(s.WidthFt * FtToM),
            AreaM2 = Round(s.AreaFt2 * Ft2ToM2),
            LateralAreaM2 = Round(lateral),
            VolumeM3 = Round(s.VolumeFt3 * Ft3ToM3),
            BboxMin = s.BboxMinFt is { } mn ? [R(mn.X), R(mn.Y), R(mn.Z)] : null,
            BboxMax = s.BboxMaxFt is { } mx ? [R(mx.X), R(mx.Y), R(mx.Z)] : null,
        };

        static double R(double ft) => Math.Round(ft * FtToM, 4);
    }
}
