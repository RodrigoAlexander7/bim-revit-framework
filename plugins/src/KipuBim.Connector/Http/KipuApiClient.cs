using System.Net;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using KipuBim.Connector.Contract;

namespace KipuBim.Connector.Http;

/// <summary>Error de la API con un mensaje que se puede mostrar tal cual al usuario.</summary>
public sealed class KipuApiException(string message, HttpStatusCode? status = null, string? body = null)
    : Exception(message)
{
    public HttpStatusCode? Status { get; } = status;
    public string? Body { get; } = body;
}

/// <summary>Cliente HTTP del backend de KipuBIM (/api/v1). Lo usan ambos plugins.</summary>
public sealed class KipuApiClient : IDisposable
{
    private readonly HttpClient _http;
    private readonly bool _ownsClient;

    public KipuApiClient(string serverUrl, HttpMessageHandler? handler = null, TimeSpan? timeout = null)
    {
        if (!Uri.TryCreate(serverUrl.TrimEnd('/') + "/", UriKind.Absolute, out var baseUri))
            throw new KipuApiException($"La dirección del servidor «{serverUrl}» no es válida.");
        _http = handler is null ? new HttpClient() : new HttpClient(handler, disposeHandler: false);
        _http.BaseAddress = baseUri;
        _http.Timeout = timeout ?? TimeSpan.FromSeconds(60);
        _http.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        _ownsClient = true;
        ServerUrl = baseUri;
    }

    public Uri ServerUrl { get; }

    public Uri WebUrl(string projectId, string page = "") =>
        new(ServerUrl, $"p/{Uri.EscapeDataString(projectId)}{(page.Length > 0 ? "/" + page : "")}");

    public Uri LiveUrl(string projectId, string clientKind)
    {
        var b = new UriBuilder(ServerUrl) { Scheme = ServerUrl.Scheme == "https" ? "wss" : "ws" };
        b.Path = $"/ws/{Uri.EscapeDataString(projectId)}";
        b.Query = $"client={clientKind}";
        return b.Uri;
    }

    public Task<Health> HealthAsync(CancellationToken ct = default) => GetAsync<Health>("health", ct);

    public Task<List<ProjectSummary>> ListProjectsAsync(CancellationToken ct = default) =>
        GetAsync<List<ProjectSummary>>("api/v1/projects", ct);

    public async Task<ProjectSummary?> FindProjectAsync(string projectId, CancellationToken ct = default)
    {
        try
        {
            return await GetAsync<ProjectSummary>($"api/v1/projects/{Uri.EscapeDataString(projectId)}", ct)
                .ConfigureAwait(false);
        }
        catch (KipuApiException e) when (e.Status == HttpStatusCode.NotFound)
        {
            return null;
        }
    }

    public Task<ProjectSummary> CreateProjectAsync(ProjectCreate body, CancellationToken ct = default) =>
        SendJsonAsync<ProjectSummary>(HttpMethod.Post, "api/v1/projects", body, ct);

    public Task<SyncResult> SyncAsync(SyncPayload payload, bool merge = false, CancellationToken ct = default) =>
        SendJsonAsync<SyncResult>(HttpMethod.Post, merge ? "api/v1/sync?merge=true" : "api/v1/sync", payload, ct);

    public Task<DxfReport> CheckCadAsync(string projectId, string dxfPath, string level, double heightM,
        CancellationToken ct = default) =>
        SendFormAsync<DxfReport>($"api/v1/projects/{Uri.EscapeDataString(projectId)}/cad/check", dxfPath,
            new() { ["level"] = level, ["height_m"] = Num(heightM) }, ct);

    /// <summary>Sube el DXF. Si no cumple las reglas, el backend responde 422 y aquí se devuelve el reporte.</summary>
    public async Task<(CadUploadResult? Result, DxfReport Report)> UploadCadAsync(string projectId, string dxfPath,
        string level, double elevationM, double heightM, double? slabThicknessM, bool strict,
        CancellationToken ct = default)
    {
        var fields = new Dictionary<string, string>
        {
            ["level"] = level,
            ["elevation_m"] = Num(elevationM),
            ["height_m"] = Num(heightM),
            ["strict"] = strict ? "true" : "false",
        };
        if (slabThicknessM is > 0) fields["slab_thickness_m"] = Num(slabThicknessM.Value);
        try
        {
            var r = await SendFormAsync<CadUploadResult>(
                $"api/v1/projects/{Uri.EscapeDataString(projectId)}/cad", dxfPath, fields, ct).ConfigureAwait(false);
            return (r, r.Report);
        }
        catch (KipuApiException e) when (e.Status == HttpStatusCode.UnprocessableEntity && e.Body is not null)
        {
            using var doc = JsonDocument.Parse(e.Body);
            if (doc.RootElement.TryGetProperty("report", out var rep))
                return (null, rep.Deserialize<DxfReport>(Json.Options)!);
            throw;
        }
    }

    // -- plomería --------------------------------------------------------------------- //

    private static string Num(double v) => v.ToString(System.Globalization.CultureInfo.InvariantCulture);

    private async Task<T> GetAsync<T>(string path, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, path);
        return await SendAsync<T>(req, ct).ConfigureAwait(false);
    }

    private async Task<T> SendJsonAsync<T>(HttpMethod method, string path, object body, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(method, path)
        {
            Content = new StringContent(Json.Serialize(body), Encoding.UTF8, "application/json"),
        };
        return await SendAsync<T>(req, ct).ConfigureAwait(false);
    }

    private async Task<T> SendFormAsync<T>(string path, string filePath, Dictionary<string, string> fields,
        CancellationToken ct)
    {
        using var form = new MultipartFormDataContent();
        var bytes = await File.ReadAllBytesAsync(filePath, ct).ConfigureAwait(false);
        var file = new ByteArrayContent(bytes);
        file.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
        form.Add(file, "file", Path.GetFileName(filePath));
        foreach (var (k, v) in fields) form.Add(new StringContent(v), k);
        using var req = new HttpRequestMessage(HttpMethod.Post, path) { Content = form };
        return await SendAsync<T>(req, ct).ConfigureAwait(false);
    }

    private async Task<T> SendAsync<T>(HttpRequestMessage req, CancellationToken ct)
    {
        HttpResponseMessage res;
        try
        {
            res = await _http.SendAsync(req, ct).ConfigureAwait(false);
        }
        catch (TaskCanceledException) when (!ct.IsCancellationRequested)
        {
            throw new KipuApiException($"El servidor {ServerUrl} no respondió a tiempo.");
        }
        catch (HttpRequestException e)
        {
            throw new KipuApiException(
                $"No se pudo conectar con KipuBIM en {ServerUrl}. ¿Está encendido el servidor? ({e.Message})");
        }
        using (res)
        {
            var text = await res.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
            if (!res.IsSuccessStatusCode)
                throw new KipuApiException(Detail(text) ?? $"El servidor respondió {(int)res.StatusCode}.",
                    res.StatusCode, text);
            return Json.Deserialize<T>(text);
        }
    }

    private static string? Detail(string body)
    {
        try
        {
            using var doc = JsonDocument.Parse(body);
            if (doc.RootElement.ValueKind == JsonValueKind.Object
                && doc.RootElement.TryGetProperty("detail", out var d))
                return d.ValueKind == JsonValueKind.String ? d.GetString() : d.ToString();
        }
        catch (JsonException)
        {
            // cuerpo no JSON: se usa el código de estado
        }
        return null;
    }

    public void Dispose()
    {
        if (_ownsClient) _http.Dispose();
    }
}
