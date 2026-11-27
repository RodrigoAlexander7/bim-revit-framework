using System.Text.Json.Serialization;

namespace KipuBim.Connector.Contract;

// Contrato de datos (docs/arq/contrato-datos.md). Los nombres JSON son snake_case,
// idénticos a backend/src/kipubim/domain/models.py.

/// <summary>Geometría en metros. Lo que no se conoce va en null: el motor no inventa datos.</summary>
public sealed record Geometry
{
    public double? LengthM { get; init; }
    public double? HeightM { get; init; }
    public double? ThicknessM { get; init; }
    public double? WidthM { get; init; }
    public double? AreaM2 { get; init; }
    public double? LateralAreaM2 { get; init; }
    public double? VolumeM3 { get; init; }
    public double[]? BboxMin { get; init; }
    public double[]? BboxMax { get; init; }
}

public sealed record Element
{
    public required string ElementId { get; init; }
    public string? GlobalId { get; init; }
    public string SourceType { get; init; } = "bim_3d";
    public required string Category { get; init; }
    public string FamilyName { get; init; } = "";
    public string TypeName { get; init; } = "";
    public string? Level { get; init; }
    public string? Material { get; init; }
    public Geometry Geometry { get; init; } = new();
    public List<string> HostedElements { get; init; } = [];
    public Dictionary<string, object> Parameters { get; init; } = [];
}

public sealed record SyncPayload
{
    public required string ProjectId { get; init; }
    public required string Version { get; init; }
    public string Source { get; init; } = "revit_plugin";
    public string? Timestamp { get; init; }
    public required List<Element> Elements { get; init; }
}

public sealed record SyncResult
{
    public string ProjectId { get; init; } = "";
    public string? Version { get; init; }
    public string StoredAs { get; init; } = "";
    public decimal? TotalCostPen { get; init; }
    public int Lines { get; init; }
    public int Unassigned { get; init; }
    public int Alerts { get; init; }
    public decimal? DeltaVsPreviousPen { get; init; }
    public double? DeltaPct { get; init; }
}

public sealed record ProjectSummary
{
    public required string ProjectId { get; init; }
    public string Name { get; init; } = "";
    public string Description { get; init; } = "";
    public List<string> Versions { get; init; } = [];
    public decimal? LatestTotalPen { get; init; }
    public List<string> CadLevels { get; init; } = [];
    public string UpdatedAt { get; init; } = "";

    public override string ToString() => string.IsNullOrWhiteSpace(Name) ? ProjectId : $"{Name}  ({ProjectId})";
}

public sealed record ProjectCreate(string ProjectId, string Name, string Description = "");

public sealed record DxfReport
{
    public string FileName { get; init; } = "";
    public string Units { get; init; } = "";
    public Dictionary<string, int> Layers { get; init; } = [];
    public int Elements { get; init; }
    public bool Ok { get; init; }
    public List<string> Errors { get; init; } = [];
    public List<string> Warnings { get; init; } = [];
}

public sealed record CadUploadResult
{
    public DxfReport Report { get; init; } = new();
    public int StoredElements { get; init; }
    public int PlanElementsTotal { get; init; }
}

/// <summary>Evento que llega por WebSocket (docs/arq/contrato-datos.md §4).</summary>
public sealed record LiveEvent
{
    public string Action { get; init; } = "";
    public List<string> ElementIds { get; init; } = [];
    public int[]? ColorRgb { get; init; }
    public bool ZoomToFit { get; init; } = true;
    public string? Version { get; init; }

    [JsonIgnore]
    public bool IsHighlight => Action == "highlight_elements" && ElementIds.Count > 0;
}

public sealed record Health
{
    public string Status { get; init; } = "";
    public int Apus { get; init; }
}
