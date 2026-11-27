<#
.SYNOPSIS
  Quita los plugins de KipuBIM de Revit (2025/2026) y AutoCAD. No toca la configuración guardada.
#>
$ErrorActionPreference = "Continue"
foreach ($v in "2025", "2026") {
    $addins = Join-Path $env:APPDATA "Autodesk\Revit\Addins\$v"
    Remove-Item (Join-Path $addins "KipuBim.addin") -Force -ErrorAction SilentlyContinue
    Remove-Item (Join-Path $addins "KipuBIM") -Recurse -Force -ErrorAction SilentlyContinue
}
Remove-Item (Join-Path $env:APPDATA "Autodesk\ApplicationPlugins\KipuBIM.bundle") -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Plugins de KipuBIM desinstalados. La configuración sigue en $env:APPDATA\KipuBIM\settings.json"
