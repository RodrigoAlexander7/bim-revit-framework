using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Runtime;
using Autodesk.Windows;
using KipuBim.AutoCAD;

[assembly: ExtensionApplication(typeof(PluginApp))]
[assembly: CommandClass(typeof(Commands))]

namespace KipuBim.AutoCAD;

/// <summary>Carga del plugin: crea la pestaña «KipuBIM» en la cinta cuando AutoCAD la tiene lista.</summary>
public sealed class PluginApp : IExtensionApplication
{
    public void Initialize()
    {
        if (ComponentManager.Ribbon is not null)
            Ribbon.Create();
        else
            ComponentManager.ItemInitialized += OnItemInitialized;

        Application.DocumentManager.MdiActiveDocument?.Editor.WriteMessage(
            "\nKipuBIM 5D cargado. Comandos: KIPUSYNC, KIPUREVISAR, KIPUPROYECTO, KIPURESALTAR, KIPUWEB, KIPUCONFIG.\n");
    }

    private static void OnItemInitialized(object? sender, RibbonItemEventArgs e)
    {
        if (ComponentManager.Ribbon is null) return;
        ComponentManager.ItemInitialized -= OnItemInitialized;
        Ribbon.Create();
    }

    public void Terminate() => Live.Stop();
}
