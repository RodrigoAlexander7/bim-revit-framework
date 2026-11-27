using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;
using KipuBim.Connector.Extraction;
using KipuBim.Connector.Http;
using KipuBim.Connector.Live;
using AcApp = Autodesk.AutoCAD.ApplicationServices.Application;

namespace KipuBim.AutoCAD;

/// <summary>
/// Resaltado en vivo: cuando la Web App pide ver un elemento del plano («DXF-8C»), se busca
/// la entidad por su handle, se selecciona, se resalta y se encuadra. Los ids del plano son los
/// handles del DWG, que el DXF exportado conserva.
/// </summary>
internal static class Live
{
    private static LiveListener? _listener;

    public static string? ProjectId { get; private set; }
    public static bool Active => _listener is not null;

    public static void Start(string projectId, string serverUrl)
    {
        Stop();
        using var api = new KipuApiClient(serverUrl);
        _listener = new LiveListener(api.LiveUrl(projectId, "autocad"));
        _listener.EventReceived += e =>
        {
            if (!e.IsHighlight) return;
            var ids = e.ElementIds.ToList();
            // La API de AutoCAD solo se usa desde su hilo principal.
            AcApp.DocumentManager.ExecuteInApplicationContext(_ => Apply(projectId, ids, e.ZoomToFit), null);
        };
        _listener.Start();
        ProjectId = projectId;
    }

    public static void Stop()
    {
        if (_listener is null) return;
        _ = _listener.DisposeAsync().AsTask();
        _listener = null;
        ProjectId = null;
    }

    /// <summary>"DXF-8C" → handle 0x8C. Ids de Revit (solo números, sin prefijo) no aplican aquí.</summary>
    private static long? HandleOf(string id) => CadIds.TryParseHandle(id, out var h) ? h : null;

    private static void Apply(string projectId, List<string> ids, bool zoom)
    {
        var doc = AcApp.DocumentManager.MdiActiveDocument;
        if (doc is null || ProjectProperty.Get(doc.Database) != projectId) return;
        var db = doc.Database;
        using var _ = doc.LockDocument();
        var found = new List<ObjectId>();
        foreach (var h in ids.Select(HandleOf).OfType<long>())
        {
            if (db.TryGetObjectId(new Handle(h), out var oid) && !oid.IsErased) found.Add(oid);
        }
        if (found.Count == 0)
        {
            doc.Editor.WriteMessage("\nKipuBIM: el elemento pedido no está en este dibujo.\n");
            return;
        }

        var extents = new Extents3d();
        using (var tr = db.TransactionManager.StartTransaction())
        {
            foreach (var oid in found)
            {
                if (tr.GetObject(oid, OpenMode.ForRead) is not Entity ent) continue;
                ent.Highlight();
                extents.AddExtents(ent.GeometricExtents);
            }
            tr.Commit();
        }
        doc.Editor.SetImpliedSelection([.. found]);
        if (zoom) ZoomTo(doc, extents);
        doc.Editor.WriteMessage($"\nKipuBIM: {found.Count} entidad(es) resaltada(s) desde la Web App.\n");
    }

    private static void ZoomTo(Document doc, Extents3d ext)
    {
        using var view = doc.Editor.GetCurrentView();
        var w = Math.Max(ext.MaxPoint.X - ext.MinPoint.X, 1.0);
        var h = Math.Max(ext.MaxPoint.Y - ext.MinPoint.Y, 1.0);
        view.CenterPoint = new Point2d((ext.MinPoint.X + ext.MaxPoint.X) / 2, (ext.MinPoint.Y + ext.MaxPoint.Y) / 2);
        view.Width = w * 3;
        view.Height = h * 3;
        doc.Editor.SetCurrentView(view);
    }
}
