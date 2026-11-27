using System.Net.WebSockets;
using System.Text;
using System.Text.Json;
using KipuBim.Connector.Contract;

namespace KipuBim.Connector.Live;

public enum LiveState
{
    Disconnected,
    Connecting,
    Connected,
}

/// <summary>
/// Escucha el WebSocket del proyecto y avisa cuando la Web App pide resaltar elementos.
/// Se reconecta solo (espera exponencial). Corre en un hilo de fondo: quien lo use debe
/// volver al hilo de su aplicación (ExternalEvent en Revit, Idle/Dispatcher en AutoCAD).
/// </summary>
public sealed class LiveListener : IAsyncDisposable
{
    private readonly Uri _url;
    private readonly Func<ClientWebSocket> _socketFactory;
    private CancellationTokenSource? _cts;
    private Task? _loop;

    public LiveListener(Uri url, Func<ClientWebSocket>? socketFactory = null)
    {
        _url = url;
        _socketFactory = socketFactory ?? (() => new ClientWebSocket());
    }

    public event Action<LiveEvent>? EventReceived;
    public event Action<LiveState>? StateChanged;

    public LiveState State { get; private set; } = LiveState.Disconnected;
    public bool IsRunning => _loop is { IsCompleted: false };

    public void Start()
    {
        if (IsRunning) return;
        _cts = new CancellationTokenSource();
        _loop = Task.Run(() => RunAsync(_cts.Token));
    }

    public async Task StopAsync()
    {
        if (_cts is null) return;
        await _cts.CancelAsync().ConfigureAwait(false);
        try
        {
            if (_loop is not null) await _loop.ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
            // detenido a pedido
        }
        _cts.Dispose();
        _cts = null;
        SetState(LiveState.Disconnected);
    }

    private async Task RunAsync(CancellationToken ct)
    {
        var attempt = 0;
        while (!ct.IsCancellationRequested)
        {
            using var ws = _socketFactory();
            try
            {
                SetState(LiveState.Connecting);
                await ws.ConnectAsync(_url, ct).ConfigureAwait(false);
                SetState(LiveState.Connected);
                attempt = 0;
                await ReceiveAsync(ws, ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                break;
            }
            catch (Exception e) when (e is WebSocketException or IOException or InvalidOperationException)
            {
                // servidor caído o red inestable: se reintenta
            }
            SetState(LiveState.Connecting);
            var delay = TimeSpan.FromMilliseconds(Math.Min(10_000, 500 * Math.Pow(2, attempt++)));
            try
            {
                await Task.Delay(delay, ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }
    }

    private async Task ReceiveAsync(ClientWebSocket ws, CancellationToken ct)
    {
        var buffer = new byte[16 * 1024];
        var message = new StringBuilder();
        while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
        {
            var r = await ws.ReceiveAsync(buffer, ct).ConfigureAwait(false);
            if (r.MessageType == WebSocketMessageType.Close) return;
            message.Append(Encoding.UTF8.GetString(buffer, 0, r.Count));
            if (!r.EndOfMessage) continue;
            if (Parse(message.ToString()) is { } e) EventReceived?.Invoke(e);
            message.Clear();
        }
    }

    internal static LiveEvent? Parse(string json)
    {
        try
        {
            return JsonSerializer.Deserialize<LiveEvent>(json, Json.Options);
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private void SetState(LiveState s)
    {
        if (State == s) return;
        State = s;
        StateChanged?.Invoke(s);
    }

    public async ValueTask DisposeAsync() => await StopAsync().ConfigureAwait(false);
}
