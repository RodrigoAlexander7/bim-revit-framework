using System.Net;
using System.Text;
using KipuBim.Connector.Contract;
using KipuBim.Connector.Http;
using Xunit;

namespace KipuBim.Connector.Tests;

public class ApiClientTests
{
    private sealed class FakeHandler(Func<HttpRequestMessage, HttpResponseMessage> respond) : HttpMessageHandler
    {
        public List<(HttpRequestMessage Request, string Body)> Calls { get; } = [];

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            var body = request.Content is null ? "" : await request.Content.ReadAsStringAsync(ct);
            Calls.Add((request, body));
            return respond(request);
        }
    }

    private static HttpResponseMessage Ok(string json, HttpStatusCode code = HttpStatusCode.OK) =>
        new(code) { Content = new StringContent(json, Encoding.UTF8, "application/json") };

    [Fact]
    public async Task Sincroniza_con_el_contrato_y_lee_el_resultado()
    {
        var h = new FakeHandler(_ => Ok("{\"project_id\":\"p\",\"version\":\"v1\",\"stored_as\":\"bim_3d\",\"total_cost_pen\":\"100.50\",\"alerts\":3}"));
        using var api = new KipuApiClient("http://srv:8000", h);
        var r = await api.SyncAsync(new SyncPayload
        {
            ProjectId = "p",
            Version = "v1",
            Elements = [new Element { ElementId = "1", Category = "Walls" }],
        });
        Assert.Equal(100.50m, r.TotalCostPen);
        var (req, body) = h.Calls.Single();
        Assert.Equal("http://srv:8000/api/v1/sync", req.RequestUri!.ToString());
        Assert.Contains("\"element_id\":\"1\"", body);
    }

    [Fact]
    public async Task Proyecto_inexistente_es_null_no_excepcion()
    {
        var h = new FakeHandler(_ => Ok("{\"detail\":\"proyecto 'x' no existe\"}", HttpStatusCode.NotFound));
        using var api = new KipuApiClient("http://srv:8000", h);
        Assert.Null(await api.FindProjectAsync("x"));
    }

    [Fact]
    public async Task Errores_del_servidor_llegan_en_espanol()
    {
        var h = new FakeHandler(_ => Ok("{\"detail\":\"ya existe un proyecto con id 'p'\"}", HttpStatusCode.Conflict));
        using var api = new KipuApiClient("http://srv:8000", h);
        var e = await Assert.ThrowsAsync<KipuApiException>(() => api.CreateProjectAsync(new ProjectCreate("p", "P")));
        Assert.Equal("ya existe un proyecto con id 'p'", e.Message);
        Assert.Equal(HttpStatusCode.Conflict, e.Status);
    }

    [Fact]
    public async Task Sin_servidor_el_mensaje_lo_explica()
    {
        var h = new FakeHandler(_ => throw new HttpRequestException("Connection refused"));
        using var api = new KipuApiClient("http://srv:8000", h);
        var e = await Assert.ThrowsAsync<KipuApiException>(() => api.ListProjectsAsync());
        Assert.Contains("No se pudo conectar", e.Message);
    }

    [Fact]
    public async Task Plano_con_errores_devuelve_el_reporte()
    {
        var h = new FakeHandler(_ => Ok(
            "{\"detail\":\"el plano no cumple las reglas\",\"report\":{\"file_name\":\"a.dxf\",\"ok\":false,\"errors\":[\"capa MUROS: no está cerrada\"],\"elements\":0}}",
            HttpStatusCode.UnprocessableEntity));
        using var api = new KipuApiClient("http://srv:8000", h);
        var tmp = Path.GetTempFileName();
        await File.WriteAllTextAsync(tmp, "0\nEOF\n");
        var (result, report) = await api.UploadCadAsync("p", tmp, "Nivel 1", 0, 2.8, null, strict: true);
        Assert.Null(result);
        Assert.False(report.Ok);
        Assert.Single(report.Errors);
        Assert.Contains("name=level", h.Calls.Single().Body);
        File.Delete(tmp);
    }

    [Fact]
    public void Direcciones_de_la_web_y_del_websocket()
    {
        using var api = new KipuApiClient("http://192.168.1.20:8000/");
        Assert.Equal("http://192.168.1.20:8000/p/casa-1/auditoria", api.WebUrl("casa-1", "auditoria").ToString());
        Assert.Equal("ws://192.168.1.20:8000/ws/casa-1?client=revit", api.LiveUrl("casa-1", "revit").ToString());
        Assert.Throws<KipuApiException>(() => new KipuApiClient("no es una url"));
    }
}
