using Autodesk.Revit.UI;
using KipuBim.Connector.Http;
using KipuBim.Connector.Live;

namespace KipuBim.Revit.Live;

/// <summary>Conexión en vivo con un proyecto: recibe los pedidos de resaltado de la Web App.</summary>
internal sealed class LiveSession : IDisposable
{
    private readonly LiveListener _listener;

    public LiveSession(string projectId, string serverUrl, HighlightHandler handler, ExternalEvent externalEvent)
    {
        ProjectId = projectId;
        using var api = new KipuApiClient(serverUrl);
        _listener = new LiveListener(api.LiveUrl(projectId, "revit"));
        _listener.EventReceived += e =>
        {
            if (!e.IsHighlight) return;
            handler.Enqueue(e.ElementIds, e.ColorRgb, e.ZoomToFit);
            externalEvent.Raise(); // Revit lo ejecuta en su hilo cuando esté libre
        };
        _listener.StateChanged += s => State = s;
    }

    public string ProjectId { get; }
    public LiveState State { get; private set; }

    public void Start() => _listener.Start();

    // No se bloquea el hilo de Revit esperando el cierre del socket.
    public void Dispose() => _ = _listener.DisposeAsync().AsTask();
}
