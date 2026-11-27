# Plugins de KipuBIM 5D (Revit y AutoCAD)

Conectores de 1 clic para **Revit 2025/2026** y **AutoCAD 2025/2026** (.NET 8). Envían el modelo o el plano al backend de KipuBIM y reciben, en vivo, los pedidos de resaltado de la Web App.

## Estructura

| Proyecto | Plataforma | Qué hace |
| :--- | :--- | :--- |
| `src/KipuBim.Connector` | `net8.0` (cualquier SO) | Núcleo puro: contrato de datos, cliente HTTP, canal en vivo (WebSocket), configuración, conversión de unidades, reglas de proyecto/versión. Sin Revit, AutoCAD ni WPF. |
| `src/KipuBim.Ui` | `net8.0-windows` (WPF) | Diálogos compartidos con estilo nativo de Windows: vincular proyecto y configuración. MVVM sin librerías externas. |
| `src/KipuBim.Revit` | `net8.0-windows` + API Revit 2025 | Pestaña «KipuBIM» en la cinta, lector del modelo, ventana de sincronización, resaltado en vivo (ExternalEvent). |
| `src/KipuBim.AutoCAD` | `net8.0-windows` + API AutoCAD 2025 | Pestaña «KipuBIM» y comandos `KIPU*` en la línea de comandos, revisión del plano, resaltado en vivo. |
| `tests/KipuBim.Connector.Tests` | xUnit | 32 pruebas del núcleo: contrato idéntico al backend (`samples/v1.json`), geometría, cliente HTTP, ids. |

Las APIs de Revit y AutoCAD vienen de NuGet **solo para compilar** (`ExcludeAssets=runtime`); en tiempo de ejecución las provee el programa. Por eso todo compila también en Linux/macOS (`EnableWindowsTargeting`).

## Compilar y probar (cualquier sistema operativo)

```bash
dotnet build plugins/KipuBim.Plugins.sln -c Release
```

```bash
dotnet test plugins/tests/KipuBim.Connector.Tests
```

Las advertencias se tratan como errores (`Directory.Build.props`).

## Instalar en Windows

Requisitos: .NET 8 SDK, Revit 2025/2026 o AutoCAD 2025/2026.

```powershell
powershell -ExecutionPolicy Bypass -File plugins\scripts\install-revit.ps1 -Revit 2025
```

```powershell
powershell -ExecutionPolicy Bypass -File plugins\scripts\install-autocad.ps1
```

Para desinstalar: `plugins\scripts\uninstall.ps1`.

## Uso en Revit

Pestaña **KipuBIM**:

| Botón | Qué hace |
| :--- | :--- |
| **Sincronizar** | Lee el modelo (muros, columnas, losas, vigas, cimentación, puertas, ventanas), muestra cuántos elementos se enviarán, sugiere la siguiente versión (`v1`, `v2`…) y los envía. Muestra el total, la variación y las alertas. |
| **Abrir en la web** | Abre el proyecto en la Web App. |
| **Activar resaltado** | Conexión en vivo: al hacer clic en una alerta en la web, el elemento se selecciona, se enfoca y se pinta de rojo en la vista activa. |
| **Limpiar resaltado** | Quita solo los colores que puso KipuBIM. |
| **Vincular proyecto** | Elige o crea el proyecto del archivo. Se guarda en *Gestionar → Información de proyecto → Número de proyecto*. |
| **Configuración** | Dirección del servidor (`http://localhost:8000` o `http://IP:8000`) con prueba de conexión. |

Decisiones de diseño:
- **El proyecto se guarda dentro del archivo.** El `.rvt` sabe a qué proyecto pertenece: no hay un selector en cada sincronización que permita mezclar dos edificios por error.
- **Solo lectura.** Sincronizar nunca modifica el modelo. Las únicas escrituras son el número de proyecto y los colores del resaltado, cada una en su propia transacción y se pueden deshacer.
- **Categorías por `BuiltInCategory`**, no por el nombre visible, que cambia según el idioma de Revit.
- **ExternalEvent** para el resaltado: la API de Revit solo se usa desde su hilo principal.

## Uso en AutoCAD

Comandos (también como botones en la pestaña **KipuBIM**):

| Comando | Qué hace |
| :--- | :--- |
| `KIPUSYNC` | Pregunta nivel, cota y altura de entrepiso (valores por defecto entre `< >`, Enter para aceptar). Exporta el dibujo a DXF, lo revisa en el servidor y lo carga. Si hay errores, los lista, **selecciona las entidades con problemas** y pregunta si cargar solo las válidas. |
| `KIPUREVISAR` | Solo revisa las reglas del plano y selecciona lo que hay que corregir. |
| `KIPUPROYECTO` | Vincula el dibujo a un proyecto (propiedad personalizada `KipuBIM_Proyecto` en `DWGPROPS`). |
| `KIPURESALTAR` | Activa o detiene el resaltado en vivo desde la Web App. |
| `KIPUWEB` / `KIPUCONFIG` | Abrir la web / dirección del servidor. |

El plugin de AutoCAD **no reimplementa la lectura del plano**: exporta un DXF y lo sube al mismo lector del backend que usa la carga web. Así los dos caminos dan exactamente el mismo resultado. Los ids `DXF-<handle>` coinciden con los handles del DWG, y por eso el resaltado encuentra la entidad exacta.

## Configuración

`%AppData%\KipuBIM\settings.json` (compartida por ambos plugins): servidor, abrir la web al sincronizar y los últimos nivel, cota y altura usados en AutoCAD.
