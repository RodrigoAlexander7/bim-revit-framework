using KipuBim.Connector.Http;
using KipuBim.Connector.Settings;
using KipuBim.Ui.Mvvm;

namespace KipuBim.Ui.Dialogs;

/// <summary>Dirección del servidor de KipuBIM y preferencias, con prueba de conexión.</summary>
public sealed class SettingsViewModel : ObservableObject
{
    private readonly SettingsStore _store;
    private string _serverUrl;
    private bool _openWeb;
    private string _status = "";

    public SettingsViewModel(SettingsStore store)
    {
        _store = store;
        var s = store.Load();
        _serverUrl = s.ServerUrl;
        _openWeb = s.OpenWebAfterSync;
        TestCommand = new AsyncRelayCommand(TestAsync);
        SaveCommand = new RelayCommand(Save);
    }

    public AsyncRelayCommand TestCommand { get; }
    public RelayCommand SaveCommand { get; }
    public string FilePath => _store.FilePath;

    public string ServerUrl
    {
        get => _serverUrl;
        set => Set(ref _serverUrl, value.Trim());
    }

    public bool OpenWebAfterSync
    {
        get => _openWeb;
        set => Set(ref _openWeb, value);
    }

    public string Status
    {
        get => _status;
        private set => Set(ref _status, value);
    }

    private async Task TestAsync()
    {
        Status = "Probando…";
        try
        {
            using var api = new KipuApiClient(ServerUrl, timeout: TimeSpan.FromSeconds(5));
            var h = await api.HealthAsync();
            Status = $"✔ Conectado. Catálogo con {h.Apus} partidas.";
        }
        catch (KipuApiException e)
        {
            Status = "✖ " + e.Message;
        }
    }

    private void Save()
    {
        _store.Save(_store.Load() with { ServerUrl = ServerUrl, OpenWebAfterSync = OpenWebAfterSync });
        Closed?.Invoke(true);
    }

    public event Action<bool>? Closed;
}
