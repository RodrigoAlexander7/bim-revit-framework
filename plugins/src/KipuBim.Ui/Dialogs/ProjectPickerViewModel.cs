using System.Collections.ObjectModel;
using KipuBim.Connector.Contract;
using KipuBim.Connector.Http;
using KipuBim.Connector.Projects;
using KipuBim.Ui.Mvvm;

namespace KipuBim.Ui.Dialogs;

/// <summary>Elegir un proyecto del servidor o crear uno nuevo, para vincularlo al archivo abierto.</summary>
public sealed class ProjectPickerViewModel : ObservableObject
{
    private readonly KipuApiClient _api;
    private ProjectSummary? _selected;
    private bool _creating;
    private string _newName = "";
    private string _newId = "";
    private bool _idEdited;
    private string _status = "";
    private bool _busy;

    public ProjectPickerViewModel(KipuApiClient api, string fileName, string? currentId)
    {
        _api = api;
        FileName = fileName;
        CurrentId = currentId;
        _newName = System.IO.Path.GetFileNameWithoutExtension(fileName);
        _newId = ProjectRules.Slugify(_newName);
        RefreshCommand = new AsyncRelayCommand(LoadAsync);
        ConfirmCommand = new AsyncRelayCommand(ConfirmAsync, () => CanConfirm);
    }

    public string FileName { get; }
    public string? CurrentId { get; }
    public string Server => _api.ServerUrl.ToString();
    public ObservableCollection<ProjectSummary> Projects { get; } = [];
    public AsyncRelayCommand RefreshCommand { get; }
    public AsyncRelayCommand ConfirmCommand { get; }

    /// <summary>Proyecto elegido o creado (resultado del diálogo).</summary>
    public ProjectSummary? Result { get; private set; }

    public ProjectSummary? Selected
    {
        get => _selected;
        set => Set(ref _selected, value);
    }

    public bool Creating
    {
        get => _creating;
        set
        {
            if (Set(ref _creating, value)) OnPropertyChanged(nameof(Choosing));
        }
    }

    public bool Choosing
    {
        get => !_creating;
        set => Creating = !value;
    }

    public string NewName
    {
        get => _newName;
        set
        {
            if (!Set(ref _newName, value) || _idEdited) return;
            _newId = ProjectRules.Slugify(value);
            OnPropertyChanged(nameof(NewId));
            OnPropertyChanged(nameof(IdHint));
        }
    }

    public string NewId
    {
        get => _newId;
        set
        {
            _idEdited = true;
            if (Set(ref _newId, value.Trim())) OnPropertyChanged(nameof(IdHint));
        }
    }

    public string IdHint => ProjectRules.IsValidId(NewId)
        ? "Este identificador se guardará en el archivo."
        : "Solo minúsculas, números y guiones (ej. edificio-cayma).";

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

    private bool CanConfirm => !Busy && (Creating
        ? ProjectRules.IsValidId(NewId) && !string.IsNullOrWhiteSpace(NewName)
        : Selected is not null);

    public async Task LoadAsync()
    {
        Busy = true;
        Status = "Buscando proyectos en el servidor…";
        try
        {
            var list = await _api.ListProjectsAsync();
            Projects.Clear();
            foreach (var p in list) Projects.Add(p);
            Selected = Projects.FirstOrDefault(p => p.ProjectId == CurrentId) ?? Projects.FirstOrDefault();
            Creating = Projects.Count == 0;
            Status = Projects.Count == 0 ? "El servidor no tiene proyectos todavía: crea uno." : $"{Projects.Count} proyecto(s) en {Server}";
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

    private async Task ConfirmAsync()
    {
        Busy = true;
        try
        {
            Result = Creating
                ? await _api.CreateProjectAsync(new ProjectCreate(NewId, NewName.Trim()))
                : Selected;
            Closed?.Invoke(true);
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

    /// <summary>La vista se cierra cuando el ViewModel lo pide (sin referencias a WPF aquí).</summary>
    public event Action<bool>? Closed;
}
