using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using KipuBim.Connector.Extraction;
using Categories = KipuBim.Connector.Extraction.Categories;
using DbElement = Autodesk.Revit.DB.Element;
using KElement = KipuBim.Connector.Contract.Element;

namespace KipuBim.Revit.Extraction;

/// <summary>Resumen de lo leído, para mostrarlo antes de sincronizar.</summary>
internal sealed record ReadResult(List<KElement> Elements, Dictionary<string, int> ByCategory, List<string> Skipped);

/// <summary>
/// Lee el modelo abierto y lo traduce al contrato. Solo lee: nunca modifica el modelo.
/// Las categorías se identifican por BuiltInCategory (independiente del idioma de Revit) y
/// toda la conversión de unidades vive en <see cref="GeometryBuilder"/> (código probado).
/// </summary>
internal static class RevitModelReader
{
    private static readonly BuiltInCategory[] Synced =
    [
        BuiltInCategory.OST_Walls,
        BuiltInCategory.OST_StructuralColumns,
        BuiltInCategory.OST_Columns,
        BuiltInCategory.OST_Floors,
        BuiltInCategory.OST_StructuralFraming,
        BuiltInCategory.OST_StructuralFoundation,
        BuiltInCategory.OST_Doors,
        BuiltInCategory.OST_Windows,
        BuiltInCategory.OST_Stairs,
        BuiltInCategory.OST_Roofs,
        BuiltInCategory.OST_PlumbingFixtures,
        BuiltInCategory.OST_GenericModel,
    ];

    public static ReadResult Read(Document doc)
    {
        var hosted = HostedByHost(doc);
        var rebarWeightKg = new Dictionary<ElementId, double>();
        foreach (var r in new FilteredElementCollector(doc).OfClass(typeof(Rebar)).Cast<Rebar>())
        {
            var hostId = r.GetHostId();
            if (hostId == ElementId.InvalidElementId) continue;
            double volFt3 = 0;
            try { volFt3 = r.Volume; } catch { /* barra sin volumen calculado */ }
            var kg = volFt3 * GeometryBuilder.Ft3ToM3 * 7850.0;
            rebarWeightKg[hostId] = rebarWeightKg.GetValueOrDefault(hostId) + kg;
        }
        var options = new Options { ComputeReferences = false, DetailLevel = ViewDetailLevel.Fine };

        var elements = new List<KElement>();
        var byCategory = new Dictionary<string, int>();
        var skipped = new List<string>();

        var collector = new FilteredElementCollector(doc)
            .WherePasses(new ElementMulticategoryFilter(Synced))
            .WhereElementIsNotElementType();

        foreach (var e in collector)
        {
            if (e is FamilyInstance { SuperComponent: not null }) continue; // anidados: los cuenta su padre
            if (e.Category is null) continue;
            var category = Categories.ToContract(e.Category.BuiltInCategory.ToString());
            var bbox = e.get_BoundingBox(null);
            if (bbox is null)
            {
                skipped.Add($"#{e.Id.Value} ({Categories.Label(category)}): sin geometría visible.");
                continue;
            }
            var type = doc.GetElement(e.GetTypeId()) as ElementType;
            var sample = Sample(e, category, bbox, options);
            var hasRebar = rebarWeightKg.TryGetValue(e.Id, out var rKg);
            var parameters = new Dictionary<string, object>
            {
                ["rebar_modeled"] = hasRebar,
                ["revit_category"] = e.Category.Name,
            };
            if (hasRebar && rKg > 0)
                parameters["rebar_weight_kg"] = Math.Round(rKg, 2);
            elements.Add(new KElement
            {
                ElementId = e.Id.Value.ToString(System.Globalization.CultureInfo.InvariantCulture),
                GlobalId = e.UniqueId,
                Category = category,
                FamilyName = type?.FamilyName ?? "",
                TypeName = type?.Name ?? e.Name,
                Level = LevelName(doc, e),
                Material = MaterialName(doc, e, type),
                Geometry = GeometryBuilder.Build(category, sample),
                HostedElements = hosted.TryGetValue(e.Id, out var kids) ? kids : [],
                Parameters = parameters,
            });
            byCategory[category] = byCategory.GetValueOrDefault(category) + 1;
        }
        return new ReadResult(elements, byCategory, skipped);
    }

    private static GeometrySample Sample(DbElement e, string category, BoundingBoxXYZ bbox, Options options)
    {
        var faces = new List<FaceSample>();
        double solidVolume = 0;
        foreach (var solid in Solids(e.get_Geometry(options)))
        {
            solidVolume += solid.Volume;
            foreach (Face f in solid.Faces)
                faces.Add(new FaceSample(f.Area, Normal(f).Z));
        }

        double? P(BuiltInParameter bip) =>
            e.get_Parameter(bip) is { HasValue: true, StorageType: StorageType.Double } p ? p.AsDouble() : null;

        var volume = P(BuiltInParameter.HOST_VOLUME_COMPUTED) ?? (solidVolume > 0 ? solidVolume : null);
        double? length = null, height = null, thickness = null, area = null;
        switch (e)
        {
            case Wall w:
                length = P(BuiltInParameter.CURVE_ELEM_LENGTH) ?? (w.Location as LocationCurve)?.Curve.Length;
                height = P(BuiltInParameter.WALL_USER_HEIGHT_PARAM) ?? bbox.Max.Z - bbox.Min.Z;
                thickness = w.Width;
                area = P(BuiltInParameter.HOST_AREA_COMPUTED);
                break;
            case Floor:
                area = P(BuiltInParameter.HOST_AREA_COMPUTED);
                thickness = P(BuiltInParameter.FLOOR_ATTR_THICKNESS_PARAM);
                break;
            case RoofBase:
                area = P(BuiltInParameter.HOST_AREA_COMPUTED);
                thickness = P(BuiltInParameter.ROOF_ATTR_THICKNESS_PARAM);
                break;
            default:
                if (category == "Structural Framing")
                    length = P(BuiltInParameter.INSTANCE_LENGTH_PARAM) ?? P(BuiltInParameter.CURVE_ELEM_LENGTH);
                else
                    height = bbox.Max.Z - bbox.Min.Z;
                break;
        }

        return new GeometrySample
        {
            VolumeFt3 = volume,
            LengthFt = length,
            HeightFt = height,
            ThicknessFt = thickness,
            AreaFt2 = area,
            Faces = faces,
            BboxMinFt = (bbox.Min.X, bbox.Min.Y, bbox.Min.Z),
            BboxMaxFt = (bbox.Max.X, bbox.Max.Y, bbox.Max.Z),
        };
    }

    private static IEnumerable<Solid> Solids(GeometryElement? geometry)
    {
        if (geometry is null) yield break;
        foreach (var obj in geometry)
        {
            switch (obj)
            {
                case Solid { Volume: > 1e-9 } s:
                    yield return s;
                    break;
                case GeometryInstance gi:
                    foreach (var s in Solids(gi.GetInstanceGeometry())) yield return s;
                    break;
            }
        }
    }

    private static XYZ Normal(Face f)
    {
        if (f is PlanarFace pf) return pf.FaceNormal;
        var box = f.GetBoundingBox();
        return f.ComputeNormal(new UV((box.Min.U + box.Max.U) / 2, (box.Min.V + box.Max.V) / 2));
    }

    private static string? LevelName(Document doc, DbElement e)
    {
        var id = e.LevelId;
        if (id == ElementId.InvalidElementId)
        {
            foreach (var bip in new[] { BuiltInParameter.FAMILY_LEVEL_PARAM, BuiltInParameter.INSTANCE_REFERENCE_LEVEL_PARAM,
                         BuiltInParameter.SCHEDULE_LEVEL_PARAM })
            {
                if (e.get_Parameter(bip)?.AsElementId() is { } lid && lid != ElementId.InvalidElementId)
                {
                    id = lid;
                    break;
                }
            }
        }
        return (doc.GetElement(id) as Level)?.Name;
    }

    private static string? MaterialName(Document doc, DbElement e, ElementType? type)
    {
        var id = ElementId.InvalidElementId;
        if (type is HostObjAttributes host && host.GetCompoundStructure() is { } cs)
        {
            // Capa estructural (núcleo) del muro o la losa; si no hay, la primera capa.
            var layers = cs.GetLayers();
            var core = layers.FirstOrDefault(l => l.Function == MaterialFunctionAssignment.Structure) ?? layers.FirstOrDefault();
            if (core is not null) id = core.MaterialId;
        }
        if (id == ElementId.InvalidElementId)
            id = e.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)?.AsElementId() ?? ElementId.InvalidElementId;
        if (id == ElementId.InvalidElementId)
            id = e.GetMaterialIds(false).FirstOrDefault() ?? ElementId.InvalidElementId;
        return (doc.GetElement(id) as Material)?.Name;
    }

    /// <summary>Puertas y ventanas por muro anfitrión (para descontar vanos y trazar la relación).</summary>
    private static Dictionary<ElementId, List<string>> HostedByHost(Document doc)
    {
        var map = new Dictionary<ElementId, List<string>>();
        var openings = new FilteredElementCollector(doc)
            .WherePasses(new ElementMulticategoryFilter([BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows]))
            .WhereElementIsNotElementType()
            .OfType<FamilyInstance>();
        foreach (var fi in openings)
        {
            if (fi.Host is null) continue;
            if (!map.TryGetValue(fi.Host.Id, out var list)) map[fi.Host.Id] = list = [];
            list.Add(fi.Id.Value.ToString(System.Globalization.CultureInfo.InvariantCulture));
        }
        return map;
    }
}
