using System.Text.Json;
using KipuBim.Connector.Contract;

namespace KipuBim.Connector.Settings;

/// <summary>Preferencias del usuario (dirección del servidor y últimos valores usados).</summary>
public sealed record ConnectorSettings
{
    public const string DefaultServer = "http://localhost:8000";

    public string ServerUrl { get; init; } = DefaultServer;
    public bool OpenWebAfterSync { get; init; } = true;
    public string LastLevel { get; init; } = "Nivel 1";
    public double LastHeightM { get; init; } = 2.8;
    public double LastElevationM { get; init; }
}

/// <summary>Guarda las preferencias en %AppData%\KipuBIM\settings.json (una por usuario).</summary>
public sealed class SettingsStore
{
    private readonly string _path;

    public SettingsStore(string? path = null)
    {
        _path = path ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "KipuBIM", "settings.json");
    }

    public string FilePath => _path;

    public ConnectorSettings Load()
    {
        try
        {
            return File.Exists(_path) ? Json.Deserialize<ConnectorSettings>(File.ReadAllText(_path)) : new();
        }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException)
        {
            return new(); // archivo dañado o inaccesible: valores por defecto, nunca un crash
        }
    }

    public void Save(ConnectorSettings settings)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        var tmp = _path + ".tmp";
        File.WriteAllText(tmp, JsonSerializer.Serialize(settings, Json.Indented));
        File.Move(tmp, _path, overwrite: true);
    }
}
