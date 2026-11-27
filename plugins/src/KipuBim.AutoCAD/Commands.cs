using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Runtime;
using KipuBim.Connector.Contract;
using KipuBim.Connector.Http;
using KipuBim.Connector.Settings;
using KipuBim.Ui.Dialogs;
using AcApp = Autodesk.AutoCAD.ApplicationServices.Application;

namespace KipuBim.AutoCAD;

/// <summary>
/// Comandos de KipuBIM. Siguen el estilo nativo de AutoCAD: preguntas en la línea de comandos,
/// valores por defecto entre &lt;&gt; (Enter para aceptar) y resultados en el historial.
/// </summary>
public sealed partial class Commands
{
    private static readonly SettingsStore Settings = new();

    [GeneratedRegex("#([0-9A-F]+)\\b")]
    private static partial Regex HandleInMessage();

    // -- KIPUPROYECTO ------------------------------------------------------------------- //

    [CommandMethod("KIPUBIM", "KIPUPROYECTO", CommandFlags.Modal)]
    public void LinkProject()
    {
        var doc = AcApp.DocumentManager.MdiActiveDocument;
        if (doc is null) return;
        Guard(doc, () => ResolveProject(doc, forceAsk: true));
    }

    // -- KIPUREVISAR -------------------------------------------------------------------- //

    [CommandMethod("KIPUBIM", "KIPUREVISAR", CommandFlags.Modal)]
    public void Review()
    {
        var doc = AcApp.DocumentManager.MdiActiveDocument;
        if (doc is null) return;
        Guard(doc, () =>
        {
            var ed = doc.Editor;
            var projectId = ProjectProperty.Get(doc.Database) ?? "revision";
            var s = Settings.Load();
            using var api = new KipuApiClient(s.ServerUrl);
            var dxf = ExportDxf(doc);
            try
            {
                ed.WriteMessage("\nKipuBIM: revisando el plano…");
                var report = Run(() => api.CheckCadAsync(projectId, dxf, s.LastLevel, s.LastHeightM));
                Print(ed, report);
                SelectProblems(doc, report);
            }
            finally
            {
                File.Delete(dxf);
            }
        });
    }

    // -- KIPUSYNC ----------------------------------------------------------------------- //

    [CommandMethod("KIPUBIM", "KIPUSYNC", CommandFlags.Modal)]
    public void Sync()
    {
        var doc = AcApp.DocumentManager.MdiActiveDocument;
        if (doc is null) return;
        Guard(doc, () =>
        {
            var ed = doc.Editor;
            var projectId = ResolveProject(doc, forceAsk: false);
            if (projectId is null) return;

            var s = Settings.Load();
            var level = AskString(ed, "Nivel de esta planta", s.LastLevel);
            if (level is null) return;
            var elevation = AskDouble(ed, "Cota del nivel en metros", s.LastElevationM, allowZero: true);
            if (elevation is null) return;
            var height = AskDouble(ed, "Altura de entrepiso en metros", s.LastHeightM, allowZero: false);
            if (height is null) return;
            Settings.Save(s with { LastLevel = level, LastElevationM = elevation.Value, LastHeightM = height.Value });

            using var api = new KipuApiClient(s.ServerUrl);
            var dxf = ExportDxf(doc);
            try
            {
                ed.WriteMessage($"\nKipuBIM: revisando el plano para «{projectId}»…");
                var check = Run(() => api.CheckCadAsync(projectId, dxf, level, height.Value));
                Print(ed, check);
                var strict = true;
                if (!check.Ok)
                {
                    SelectProblems(doc, check);
                    if (check.Elements == 0 || !AskYesNo(ed, $"¿Cargar solo los {check.Elements} elementos válidos?"))
                    {
                        ed.WriteMessage("\nKipuBIM: no se cargó nada. Corrige lo marcado y vuelve a ejecutar KIPUSYNC.\n");
                        return;
                    }
                    strict = false;
                }
                var (result, _) = Run(() => api.UploadCadAsync(projectId, dxf, level, elevation.Value, height.Value,
                    null, strict));
                if (result is null)
                {
                    ed.WriteMessage("\nKipuBIM: el servidor rechazó el plano.\n");
                    return;
                }
                ed.WriteMessage($"\nKipuBIM: {result.StoredElements} elemento(s) cargados en {level} " +
                                $"({result.PlanElementsTotal} en todo el plano del proyecto).");
                ed.WriteMessage($"\nKipuBIM: auditoría 2D/3D lista en {api.WebUrl(projectId, "auditoria")}\n");
                if (s.OpenWebAfterSync) Open(api.WebUrl(projectId, "auditoria"));
                if (!Live.Active) Live.Start(projectId, s.ServerUrl);
            }
            finally
            {
                File.Delete(dxf);
            }
        });
    }

    // -- KIPURESALTAR ------------------------------------------------------------------- //

    [CommandMethod("KIPUBIM", "KIPURESALTAR", CommandFlags.Modal)]
    public void ToggleLive()
    {
        var doc = AcApp.DocumentManager.MdiActiveDocument;
        if (doc is null) return;
        Guard(doc, () =>
        {
            if (Live.Active)
            {
                Live.Stop();
                doc.Editor.WriteMessage("\nKipuBIM: resaltado en vivo DETENIDO.\n");
                return;
            }
            var projectId = ResolveProject(doc, forceAsk: false);
            if (projectId is null) return;
            Live.Start(projectId, Settings.Load().ServerUrl);
            doc.Editor.WriteMessage(
                $"\nKipuBIM: resaltado en vivo ACTIVO para «{projectId}». Haz clic en una alerta del plano en la Web App.\n");
        });
    }

    // -- KIPUWEB / KIPUCONFIG ----------------------------------------------------------- //

    [CommandMethod("KIPUBIM", "KIPUWEB", CommandFlags.Modal)]
    public void OpenWeb()
    {
        var doc = AcApp.DocumentManager.MdiActiveDocument;
        using var api = new KipuApiClient(Settings.Load().ServerUrl);
        var id = doc is null ? null : ProjectProperty.Get(doc.Database);
        Open(id is null ? api.ServerUrl : api.WebUrl(id));
    }

    [CommandMethod("KIPUBIM", "KIPUCONFIG", CommandFlags.Modal)]
    public void Config()
    {
        var ok = AcApp.ShowModalWindow(new SettingsWindow(new SettingsViewModel(Settings)));
        if (ok == true && Live.ProjectId is { } id) Live.Start(id, Settings.Load().ServerUrl);
    }

    // -- ayudas -------------------------------------------------------------------------- //

    private static string? ResolveProject(Document doc, bool forceAsk)
    {
        var current = ProjectProperty.Get(doc.Database);
        if (current is not null && !forceAsk) return current;
        using var api = new KipuApiClient(Settings.Load().ServerUrl);
        var vm = new ProjectPickerViewModel(api, doc.Name, current);
        if (AcApp.ShowModalWindow(new ProjectPickerWindow(vm)) != true || vm.Result is null) return null;
        using (doc.LockDocument()) ProjectProperty.Set(doc.Database, vm.Result.ProjectId);
        doc.Editor.WriteMessage(
            $"\nKipuBIM: dibujo vinculado a «{vm.Result.ProjectId}» (DWGPROPS → Personalizado). Guarda el dibujo para conservarlo.\n");
        return vm.Result.ProjectId;
    }

    /// <summary>Exporta el dibujo a un DXF temporal: el servidor usa el mismo lector que la carga web.</summary>
    private static string ExportDxf(Document doc)
    {
        var path = Path.Combine(Path.GetTempPath(), $"kipubim-{Guid.NewGuid():N}.dxf");
        doc.Database.DxfOut(path, 16, DwgVersion.Current);
        return path;
    }

    private static void Print(Editor ed, DxfReport r)
    {
        var layers = string.Join(", ", r.Layers.Select(kv => $"{kv.Key} {kv.Value}"));
        ed.WriteMessage($"\nKipuBIM: {r.Elements} elemento(s) medibles — {(layers.Length > 0 ? layers : "ninguna capa estándar")} — unidades: {r.Units}");
        foreach (var e in r.Errors) ed.WriteMessage($"\n  [ERROR] {e}");
        foreach (var w in r.Warnings) ed.WriteMessage($"\n  [AVISO] {w}");
        ed.WriteMessage(r.Ok ? "\n  [OK] El plano cumple las reglas.\n" : "\n");
    }

    /// <summary>Selecciona las entidades mencionadas en los errores para corregirlas al toque.</summary>
    private static void SelectProblems(Document doc, DxfReport r)
    {
        var handles = r.Errors.SelectMany(e => HandleInMessage().Matches(e).Select(m => m.Groups[1].Value)).Distinct();
        var ids = new List<ObjectId>();
        foreach (var h in handles)
        {
            if (long.TryParse(h, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out var v)
                && doc.Database.TryGetObjectId(new Handle(v), out var oid))
                ids.Add(oid);
        }
        if (ids.Count == 0) return;
        doc.Editor.SetImpliedSelection([.. ids]);
        doc.Editor.WriteMessage($"\nKipuBIM: {ids.Count} entidad(es) con problemas quedaron seleccionadas.\n");
    }

    private static string? AskString(Editor ed, string message, string @default)
    {
        var r = ed.GetString(new PromptStringOptions($"\n{message} <{@default}>: ") { AllowSpaces = true });
        if (r.Status != PromptStatus.OK) return null;
        return string.IsNullOrWhiteSpace(r.StringResult) ? @default : r.StringResult.Trim();
    }

    private static double? AskDouble(Editor ed, string message, double @default, bool allowZero)
    {
        var o = new PromptDoubleOptions($"\n{message} <{@default.ToString("0.00", CultureInfo.InvariantCulture)}>: ")
        {
            AllowNone = true,
            AllowZero = allowZero,
            AllowNegative = allowZero,
        };
        var r = ed.GetDouble(o);
        return r.Status switch
        {
            PromptStatus.OK => r.Value,
            PromptStatus.None => @default,
            _ => null,
        };
    }

    private static bool AskYesNo(Editor ed, string message)
    {
        var o = new PromptKeywordOptions($"\n{message} [Sí/No] <No>: ") { AllowNone = true };
        o.Keywords.Add("Sí");
        o.Keywords.Add("No");
        var r = ed.GetKeywords(o);
        return r.Status == PromptStatus.OK && r.StringResult == "Sí";
    }

    private static T Run<T>(Func<Task<T>> call) => Task.Run(call).GetAwaiter().GetResult();

    private static void Open(Uri url) => Process.Start(new ProcessStartInfo(url.ToString()) { UseShellExecute = true });

    /// <summary>Cualquier error de red se explica en la línea de comandos, sin cuadros de error genéricos.</summary>
    private static void Guard(Document doc, Action action)
    {
        try
        {
            action();
        }
        catch (KipuApiException e)
        {
            doc.Editor.WriteMessage($"\nKipuBIM: {e.Message}\n");
        }
        catch (Autodesk.AutoCAD.Runtime.Exception e)
        {
            doc.Editor.WriteMessage($"\nKipuBIM: AutoCAD no pudo completar la operación ({e.ErrorStatus}).\n");
        }
    }
}
