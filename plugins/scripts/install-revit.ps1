<#
.SYNOPSIS
  Compila e instala el plugin de KipuBIM en Revit 2025 o 2026 (solo para el usuario actual).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File plugins\scripts\install-revit.ps1 -Revit 2025
#>
param(
    [ValidateSet("2025", "2026", "2027")]
    [string]$Revit = "2025"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$project = Join-Path $root "src\KipuBim.Revit\KipuBim.Revit.csproj"

Write-Host "Compilando KipuBim.Revit (Release)..." -ForegroundColor Cyan
dotnet build $project -c Release | Out-Host
if ($LASTEXITCODE -ne 0) { throw "La compilación falló." }

$bin = Join-Path $root "src\KipuBim.Revit\bin\Release\net8.0-windows"
$addins = Join-Path $env:APPDATA "Autodesk\Revit\Addins\$Revit"
$target = Join-Path $addins "KipuBIM"

if (Get-Process Revit -ErrorAction SilentlyContinue) {
    Write-Warning "Revit está abierto: cierra Revit para que tome la nueva versión del plugin."
}

New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item "$bin\*.dll" $target -Force
Copy-Item "$bin\*.deps.json" $target -Force -ErrorAction SilentlyContinue
Copy-Item "$bin\KipuBim.addin" $addins -Force

Write-Host ""
Write-Host "Listo. Plugin instalado en $target" -ForegroundColor Green
Write-Host "Abre Revit ${Revit}: aparecerá la pestaña «KipuBIM» en la cinta."
Write-Host "La primera vez Revit pregunta si confía en el complemento: elige «Cargar siempre»."
