using KipuBim.Connector.Extraction;
using KipuBim.Connector.Projects;
using KipuBim.Connector.Settings;
using Xunit;

namespace KipuBim.Connector.Tests;

public class GeometryAndRulesTests
{
    private const double M = 1 / GeometryBuilder.FtToM; // pies en un metro

    [Fact]
    public void Columna_area_lateral_solo_con_caras_verticales()
    {
        // Columna 0.40 × 0.40 × 3.00 m: 4 caras verticales + tapa y fondo.
        var side = 0.4 * M * 3.0 * M;
        var top = 0.4 * M * 0.4 * M;
        var faces = new[]
        {
            new FaceSample(side, 0), new FaceSample(side, 0), new FaceSample(side, 0.0001), new FaceSample(side, -0.02),
            new FaceSample(top, 1), new FaceSample(top, -1),
        };
        var g = GeometryBuilder.Build("Structural Columns", new GeometrySample
        {
            VolumeFt3 = 0.48 * M * M * M,
            HeightFt = 3 * M,
            Faces = faces,
            BboxMinFt = (0, 0, 0),
            BboxMaxFt = (0.4 * M, 0.4 * M, 3 * M),
        });
        Assert.Equal(4.8, g.LateralAreaM2!.Value, 3);
        Assert.Equal(0.48, g.VolumeM3!.Value, 3);
        Assert.Equal(3.0, g.BboxMax![2], 3);
    }

    [Fact]
    public void Muro_usa_ambas_caras_netas_y_losa_no_tiene_area_lateral()
    {
        var wall = GeometryBuilder.Build("Walls", new GeometrySample { AreaFt2 = 17.36 * M * M, LengthFt = 6.2 * M });
        Assert.Equal(34.72, wall.LateralAreaM2!.Value, 2);
        Assert.Equal(6.2, wall.LengthM!.Value, 3);
        var slab = GeometryBuilder.Build("Floors", new GeometrySample
        {
            AreaFt2 = 80 * M * M,
            Faces = [new FaceSample(10, 0)],
        });
        Assert.Null(slab.LateralAreaM2);
        Assert.Equal(80, slab.AreaM2!.Value, 2);
    }

    [Fact]
    public void Lo_desconocido_queda_en_null()
    {
        var g = GeometryBuilder.Build("Walls", new GeometrySample());
        Assert.Null(g.VolumeM3);
        Assert.Null(g.BboxMin);
    }

    [Theory]
    [InlineData("OST_Walls", "Walls")]
    [InlineData("OST_StructuralColumns", "Structural Columns")]
    [InlineData("OST_StructuralFoundation", "Structural Foundations")]
    [InlineData("OST_Ceilings", "Ceilings")]
    public void Categoria_por_builtin_no_por_idioma(string builtIn, string contract) =>
        Assert.Equal(contract, Categories.ToContract(builtIn));

    [Theory]
    [InlineData("DXF-8C", true, 0x8C)]
    [InlineData("DXF-1A2B", true, 0x1A2B)]
    [InlineData("8492", false, 0)]      // id de Revit: no es del plano
    [InlineData("DXF-EXTRA-01", false, 0)]
    [InlineData("DXF-", false, 0)]
    public void Ids_del_plano_a_handle_del_dwg(string id, bool ok, long handle)
    {
        Assert.Equal(ok, CadIds.TryParseHandle(id, out var h));
        Assert.Equal(handle, h);
        if (ok) Assert.Equal(id, CadIds.FromHandle(h));
    }

    [Theory]
    [InlineData("edificio-arequipa-01", true)]
    [InlineData("Edificio Arequipa", false)]
    [InlineData("a", false)]
    [InlineData("-mal", false)]
    public void Valida_el_id_de_proyecto(string id, bool ok) => Assert.Equal(ok, ProjectRules.IsValidId(id));

    [Fact]
    public void Genera_ids_validos_desde_nombres()
    {
        var id = ProjectRules.Slugify("Edificio Multifamiliar — Cayma Nº 3");
        Assert.Equal("edificio-multifamiliar-cayma-n-3", id);
        Assert.True(ProjectRules.IsValidId(id));
    }

    [Theory]
    [InlineData(new string[0], "v1")]
    [InlineData(new[] { "v1" }, "v2")]
    [InlineData(new[] { "v1", "v3", "borrador" }, "v4")]
    public void Sugiere_la_siguiente_version(string[] existing, string expected) =>
        Assert.Equal(expected, ProjectRules.NextVersion(existing));

    [Fact]
    public void Configuracion_se_guarda_y_un_archivo_danado_no_rompe_nada()
    {
        var dir = Directory.CreateTempSubdirectory("kipubim-");
        var store = new SettingsStore(Path.Combine(dir.FullName, "settings.json"));
        Assert.Equal(ConnectorSettings.DefaultServer, store.Load().ServerUrl);
        store.Save(new ConnectorSettings { ServerUrl = "http://192.168.1.20:8000", LastLevel = "Nivel 2" });
        Assert.Equal("Nivel 2", store.Load().LastLevel);
        File.WriteAllText(store.FilePath, "{ esto no es json");
        Assert.Equal(ConnectorSettings.DefaultServer, store.Load().ServerUrl);
        dir.Delete(true);
    }
}
