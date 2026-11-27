using System.Collections.Concurrent;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace KipuBim.Revit.Live;

/// <summary>
/// Aplica en Revit lo que pide la Web App: seleccionar, enfocar y pintar de rojo elementos.
/// La API de Revit solo se puede usar desde su hilo principal, por eso el canal en vivo encola
/// el pedido y Revit lo ejecuta aquí cuando está libre (patrón ExternalEvent).
/// </summary>
internal sealed class HighlightHandler : IExternalEventHandler
{
    private readonly ConcurrentQueue<Request> _queue = new();
    private readonly List<ElementId> _painted = [];
    private ElementId? _paintedView;
    private string? _paintedDoc;

    private sealed record Request(IReadOnlyList<string> Ids, Color Color, bool Zoom, bool Clear);

    public void Enqueue(IReadOnlyList<string> ids, int[]? rgb, bool zoom)
    {
        var c = rgb is { Length: 3 } ? new Color((byte)rgb[0], (byte)rgb[1], (byte)rgb[2]) : new Color(220, 38, 38);
        _queue.Enqueue(new Request(ids, c, zoom, Clear: false));
    }

    public void EnqueueClear() => _queue.Enqueue(new Request([], new Color(0, 0, 0), false, Clear: true));

    public string GetName() => "KipuBIM: resaltar elementos";

    public void Execute(UIApplication app)
    {
        var uidoc = app.ActiveUIDocument;
        if (uidoc is null) return;
        // Si llegaron varios pedidos seguidos, solo importa el último.
        Request? last = null;
        while (_queue.TryDequeue(out var r)) last = r;
        if (last is null) return;
        if (last.Clear)
        {
            Clear(uidoc.Document);
            return;
        }
        Apply(uidoc, last);
    }

    private void Apply(UIDocument uidoc, Request req)
    {
        var doc = uidoc.Document;
        var ids = req.Ids
            .Select(s => long.TryParse(s, out var v) ? new ElementId(v) : null)
            .OfType<ElementId>()
            .Where(id => doc.GetElement(id) is not null)
            .ToList();
        if (ids.Count == 0) return; // ids de otro archivo o del plano 2D: no aplican aquí

        Clear(doc);
        var view = uidoc.ActiveGraphicalView;
        if (view is not null && !view.IsTemplate && CanOverride(view))
        {
            var solid = new FilteredElementCollector(doc).OfClass(typeof(FillPatternElement))
                .Cast<FillPatternElement>().FirstOrDefault(f => f.GetFillPattern().IsSolidFill);
            var ogs = new OverrideGraphicSettings()
                .SetProjectionLineColor(req.Color)
                .SetCutLineColor(req.Color)
                .SetProjectionLineWeight(6);
            if (solid is not null)
            {
                ogs.SetSurfaceForegroundPatternId(solid.Id).SetSurfaceForegroundPatternColor(req.Color)
                    .SetCutForegroundPatternId(solid.Id).SetCutForegroundPatternColor(req.Color);
            }
            using var t = new Transaction(doc, "KipuBIM: resaltar");
            t.Start();
            foreach (var id in ids) view.SetElementOverrides(id, ogs);
            t.Commit();
            _painted.AddRange(ids);
            _paintedView = view.Id;
            _paintedDoc = doc.PathName;
        }
        uidoc.Selection.SetElementIds(ids);
        if (req.Zoom) uidoc.ShowElements(ids);
    }

    /// <summary>Quita los colores que puso KipuBIM (y solo esos).</summary>
    public void Clear(Document doc)
    {
        if (_paintedView is null || _paintedDoc != doc.PathName || doc.GetElement(_paintedView) is not View view)
            return;
        using var t = new Transaction(doc, "KipuBIM: limpiar resaltado");
        t.Start();
        var blank = new OverrideGraphicSettings();
        foreach (var id in _painted.Where(id => doc.GetElement(id) is not null))
            view.SetElementOverrides(id, blank);
        t.Commit();
        _painted.Clear();
        _paintedView = null;
    }

    private static bool CanOverride(View view)
    {
        // Una plantilla de vista que controla «Modificaciones de visibilidad/gráficos» bloquea
        // los cambios: en ese caso solo se selecciona y se enfoca.
        if (view.ViewTemplateId == ElementId.InvalidElementId) return true;
        return view.Document.GetElement(view.ViewTemplateId) is not View template
            || !template.GetTemplateParameterIds().Contains(new ElementId(BuiltInParameter.VIS_GRAPHICS_MODEL));
    }
}
