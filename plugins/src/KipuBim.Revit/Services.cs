using Autodesk.Revit.UI;
using KipuBim.Connector.Http;
using KipuBim.Connector.Settings;
using KipuBim.Revit.Live;

namespace KipuBim.Revit;

/// <summary>
/// Raíz de composición del plugin: los comandos de Revit se instancian por reflexión, así que
/// las dependencias compartidas (configuración, sesión en vivo) se publican aquí una sola vez.
/// </summary>
internal static class Services
{
    private static HighlightHandler? _handler;
    private static ExternalEvent? _event;

    public static SettingsStore Settings { get; } = new();
    public static LiveSession? Live { get; private set; }
    public static PushButton? LiveButton { get; set; }

    public static HighlightHandler Highlighter => _handler ?? throw new InvalidOperationException("Plugin no iniciado.");

    public static void Initialize(HighlightHandler handler)
    {
        _handler = handler;
        _event = ExternalEvent.Create(handler);
    }

    public static KipuApiClient Api() => new(Settings.Load().ServerUrl);

    public static LiveSession StartLive(string projectId)
    {
        Live?.Dispose();
        Live = new LiveSession(projectId, Settings.Load().ServerUrl, Highlighter, _event!);
        Live.Start();
        return Live;
    }

    public static void StopLive()
    {
        Live?.Dispose();
        Live = null;
    }

    public static void Shutdown() => StopLive();
}
