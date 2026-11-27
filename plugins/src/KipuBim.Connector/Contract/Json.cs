using System.Text.Json;
using System.Text.Json.Serialization;

namespace KipuBim.Connector.Contract;

/// <summary>Opciones JSON únicas para hablar con el backend (snake_case, sin nulos innecesarios).</summary>
public static class Json
{
    public static readonly JsonSerializerOptions Options = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DictionaryKeyPolicy = null,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
        PropertyNameCaseInsensitive = true,
        NumberHandling = JsonNumberHandling.AllowReadingFromString,
        WriteIndented = false,
    };

    /// <summary>Igual que <see cref="Options"/> pero legible (archivos de configuración).</summary>
    public static readonly JsonSerializerOptions Indented = new(Options) { WriteIndented = true };

    public static string Serialize<T>(T value) => JsonSerializer.Serialize(value, Options);

    public static T Deserialize<T>(string json) =>
        JsonSerializer.Deserialize<T>(json, Options)
        ?? throw new JsonException($"Respuesta vacía al leer {typeof(T).Name}.");
}
