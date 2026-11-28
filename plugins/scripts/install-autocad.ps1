<#
.SYNOPSIS
  Compila e instala el plugin de KipuBIM en AutoCAD 2025/2026/2027 como paquete de carga automática.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File plugins\scripts\install-autocad.ps1
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$project = Join-Path $root "src\KipuBim.AutoCAD\KipuBim.AutoCAD.csproj"

Write-Host "Compilando KipuBim.AutoCAD (Release)..." -ForegroundColor Cyan
dotnet build $project -c Release | Out-Host
if ($LASTEXITCODE -ne 0) { throw "La compilación falló." }

$bin = Join-Path $root "src\KipuBim.AutoCAD\bin\Release\net8.0-windows"
$bundle = Join-Path $env:APPDATA "Autodesk\ApplicationPlugins\KipuBIM.bundle"
$contents = Join-Path $bundle "Contents"

if (Get-Process acad -ErrorAction SilentlyContinue) {
    Write-Warning "AutoCAD está abierto: ciérralo para que tome la nueva versión del plugin."
}

New-Item -ItemType Directory -Force -Path $contents | Out-Null
Copy-Item "$bin\*.dll" $contents -Force
Copy-Item "$bin\*.deps.json" $contents -Force -ErrorAction SilentlyContinue
Copy-Item "$bin\PackageContents.xml" $bundle -Force

Write-Host ""
Write-Host "Listo. Paquete instalado en $bundle" -ForegroundColor Green
Write-Host "Abre AutoCAD: aparecerá la pestaña «KipuBIM» y los comandos KIPUSYNC, KIPUREVISAR, KIPUPROYECTO,"
Write-Host "KIPURESALTAR, KIPUWEB y KIPUCONFIG. Si AutoCAD avisa por la carga de un archivo de un tercero,"
Write-Host "elige «Cargar siempre» (o agrega la carpeta del paquete a TRUSTEDPATHS)."
