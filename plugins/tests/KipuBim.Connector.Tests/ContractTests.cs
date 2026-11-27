using System.Text.Json;
using KipuBim.Connector.Contract;
using Xunit;

namespace KipuBim.Connector.Tests;

public class ContractTests
{
    private static string Sample(string name) =>
        File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "samples", name));

    [Fact]
    public void Lee_el_payload_del_backend_sin_perder_datos()
    {
        var p = Json.Deserialize<SyncPayload>(Sample("v1.json"));
        Assert.Equal("edificio-arequipa-01", p.ProjectId);
        var wall = p.Elements.Single(e => e.ElementId == "8492");
        Assert.Equal("Walls", wall.Category);
        Assert.Equal(6.2, wall.Geometry.LengthM);
        Assert.Equal(2 * 6.2 * 2.5, wall.Geometry.LateralAreaM2!.Value, 2); // ambas caras del muro
        Assert.Equal(3, wall.Geometry.BboxMin!.Length);
    }

    [Fact]
    public void Escribe_snake_case_igual_que_el_backend()
    {
        var p = new SyncPayload
        {
            ProjectId = "p",
            Version = "v1",
            Elements =
            [
                new Element
                {
                    ElementId = "1",
                    Category = "Walls",
                    Geometry = new Geometry { LateralAreaM2 = 2.5, BboxMin = [0, 0, 0] },
                    Parameters = new() { ["rebar_modeled"] = false },
                },
            ],
        };
        var json = Json.Serialize(p);
        Assert.Contains("\"project_id\":\"p\"", json);
        Assert.Contains("\"lateral_area_m2\":2.5", json);
        Assert.Contains("\"source_type\":\"bim_3d\"", json);
        Assert.Contains("\"rebar_modeled\":false", json); // claves de parámetros intactas
        Assert.DoesNotContain("\"length_m\"", json);     // lo desconocido no se envía
    }

    [Fact]
    public void Lee_montos_decimales_que_llegan_como_texto()
    {
        var r = Json.Deserialize<SyncResult>(
            "{\"project_id\":\"p\",\"version\":\"v2\",\"stored_as\":\"bim_3d\",\"total_cost_pen\":\"91295.54\",\"delta_vs_previous_pen\":\"1924.85\",\"delta_pct\":2.15,\"alerts\":16}");
        Assert.Equal(91295.54m, r.TotalCostPen);
        Assert.Equal(1924.85m, r.DeltaVsPreviousPen);
        Assert.Equal(16, r.Alerts);
    }

    [Fact]
    public void Reconoce_el_evento_de_resaltado()
    {
        var e = Live.LiveListener.Parse(
            "{\"action\":\"highlight_elements\",\"element_ids\":[\"8492\"],\"color_rgb\":[220,38,38],\"zoom_to_fit\":true}")!;
        Assert.True(e.IsHighlight);
        Assert.Equal(["8492"], e.ElementIds);
        Assert.Equal(220, e.ColorRgb![0]);
        Assert.False(Live.LiveListener.Parse("{\"action\":\"project_updated\"}")!.IsHighlight);
        Assert.Null(Live.LiveListener.Parse("no es json"));
    }

    [Fact]
    public void Formatea_soles_para_los_mensajes()
    {
        Assert.Equal("S/ 89,370.69", Formatting.Soles(89370.69m));
        Assert.StartsWith("+S/", Formatting.SignedSoles(1924.85m));
        Assert.StartsWith("−S/", Formatting.SignedSoles(-3m));
        Assert.Equal("+2.2 %", Formatting.Pct(2.15).Replace(',', '.'));
        _ = JsonSerializer.Serialize(1); // referencia explícita al serializador
    }
}
