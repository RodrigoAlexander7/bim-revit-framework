using System.Globalization;
using KipuBim.Connector;
using KipuBim.Connector.Contract;
using KipuBim.Connector.Extraction;
using KipuBim.Connector.Http;
using KipuBim.Connector.Projects;
using KipuBim.Revit.Extraction;
using KipuBim.Ui.Mvvm;

namespace KipuBim.Revit.Ui;

internal sealed record CategoryRow(string Category, int Count);

/// <summary>Diálogo «Sincronizar con KipuBIM»: revisar qué se envía, elegir versión y enviar.</summary>
internal sealed class SyncViewModel : ObservableObject
{
    private readonly KipuApiClient _api;
    private readonly ReadResult _read;
    private string _projectName;
    private string _version = "v1";
    private string _status = "";
    private bool _busy;
    private bool _done;
    private string _resultTotal = "";
    private string _resultDelta = "";
    private string _resultAlerts = "";
    private bool _openWeb;
    private bool _mergeWithExisting;
    private string _latestExistingVersion = "";
    private string _suggestedNextVersion = "v1";

    public SyncViewModel(KipuApiClient api, string projectId, string fileName, ReadResult read, bool openWeb)
    {
        _api = api;
        _read = read;
        ProjectId = projectId;
        FileName = fileName;
        _projectName = projectId;
        _openWeb = openWeb;
        Categories = read.ByCategory
            .OrderByDescending(kv => kv.Value)
            .Select(kv => new CategoryRow(Connector.Extraction.Categories.Label(kv.Key), kv.Value))
            .ToList();
        SyncCommand = new AsyncRelayCommand(SyncAsync, () => !Done && ProjectRules.IsValidId(ProjectId) && Version.Length > 0);
        OpenWebCommand = new RelayCommand(() => Messages.OpenUrl(_api.WebUrl(ProjectId)));
    }

    public string ProjectId { get; }
    public string FileName { get; }
    public string Server => _api.ServerUrl.ToString();
    public IReadOnlyList<CategoryRow> Categories { get; }
    public int Total => _read.Elements.Count;
    public string SkippedText => _read.Skipped.Count == 0
        ? ""
        : $"{_read.Skipped.Count} elemento(s) no se enviarán:\n" + string.Join("\n", _read.Skipped.Take(8))
          + (_read.Skipped.Count > 8 ? "\n…" : "");
    public bool HasSkipped => _read.Skipped.Count > 0;
    public AsyncRelayCommand SyncCommand { get; }
    public RelayCommand OpenWebCommand { get; }

    public string ProjectName
    {
        get => _projectName;
        private set => Set(ref _projectName, value);
    }

    public string Version
    {
        get => _version;
        set => Set(ref _version, value.Trim());
    }

    public string Status
    {
        get => _status;
        private set => Set(ref _status, value);
    }

    public bool Busy
    {
        get => _busy;
        private set => Set(ref _busy, value);
    }

    public bool Done
    {
        get => _done;
        private set
        {
            if (Set(ref _done, value)) OnPropertyChanged(nameof(Editing));
        }
    }

    public bool Editing => !Done;

    public bool OpenWebAfterSync
    {
        get => _openWeb;
        set => Set(ref _openWeb, value);
    }

    public bool CanMerge => !string.IsNullOrEmpty(_latestExistingVersion);

    public bool MergeWithExisting
    {
        get => _mergeWithExisting;
        set
        {
            if (Set(ref _mergeWithExisting, value))
            {
                if (value && CanMerge)
                {
                    Version = _latestExistingVersion;
                    Status = $"Modo federado: se agregará esta disciplina a {_latestExistingVersion} sin borrar lo existente.";
                }
                else
                {
                    Version = _suggestedNextVersion;
                }
            }
        }
    }

    public string ResultTotal
    {
        get => _resultTotal;
        private set => Set(ref _resultTotal, value);
    }

    public string ResultDelta
    {
        get => _resultDelta;
        private set => Set(ref _resultDelta, value);
    }

    public string ResultAlerts
    {
        get => _resultAlerts;
        private set => Set(ref _resultAlerts, value);
    }

    public async Task LoadAsync()
    {
        Busy = true;
        Status = "Consultando el proyecto en el servidor…";
        try
        {
            var p = await _api.FindProjectAsync(ProjectId);
            if (p is null)
            {
                Status = "El proyecto todavía no existe en el servidor: se creará al sincronizar.";
                Version = "v1";
            }
            else
            {
                ProjectName = string.IsNullOrWhiteSpace(p.Name) ? p.ProjectId : p.Name;
                _latestExistingVersion = p.Versions.Count > 0 ? p.Versions[^1] : "";
                _suggestedNextVersion = ProjectRules.NextVersion(p.Versions);
                OnPropertyChanged(nameof(CanMerge));
                Version = _suggestedNextVersion;
                Status = p.Versions.Count == 0
                    ? "Primera sincronización de este proyecto."
                    : $"Versiones en el servidor: {string.Join(", ", p.Versions)}. Se enviará como {Version} (o marca «Agregar disciplina» para federar en {_latestExistingVersion}).";
            }
        }
        catch (KipuApiException e)
        {
            Status = e.Message;
        }
        finally
        {
            Busy = false;
        }
    }

    private async Task SyncAsync()
    {
        Busy = true;
        Status = $"Enviando {Total} elementos…";
        try
        {
            var payload = new SyncPayload
            {
                ProjectId = ProjectId,
                Version = Version,
                Source = "revit_plugin",
                Timestamp = DateTimeOffset.Now.ToString("o", CultureInfo.InvariantCulture),
                Elements = _read.Elements,
            };
            var r = await _api.SyncAsync(payload, merge: MergeWithExisting);
            ResultTotal = Formatting.Soles(r.TotalCostPen);
            ResultDelta = r.DeltaVsPreviousPen is null
                ? (MergeWithExisting ? $"Disciplina federada en {Version}" : "Primera versión")
                : $"{Formatting.SignedSoles(r.DeltaVsPreviousPen)} ({Formatting.Pct(r.DeltaPct)}) vs. la versión anterior";
            ResultAlerts = $"{r.Alerts} alerta(s) de auditoría · {r.Lines} líneas trazables"
                           + (r.Unassigned > 0 ? $" · {r.Unassigned} elemento(s) sin partida" : "");
            Status = MergeWithExisting ? $"Disciplina combinada en {Version}." : $"Versión {Version} sincronizada.";
            Done = true;
            if (OpenWebAfterSync) Messages.OpenUrl(_api.WebUrl(ProjectId));
        }
        catch (KipuApiException e)
        {
            Status = e.Message;
        }
        finally
        {
            Busy = false;
        }
    }
}
