<#
build.ps1 - Compila la interfaz de ResurgeBoot (ResurgeBoot.exe) sin instalar nada.

Usa el compilador de C# que trae Windows 10/11 con .NET Framework 4.8:
    C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe

Uso (desde la carpeta ui):
    powershell -ExecutionPolicy Bypass -File build.ps1          # versión normal (pide administrador)
    powershell -ExecutionPolicy Bypass -File build.ps1 -Dev     # versión de pruebas (sin UAC)

Resultado:
    ui\bin\ResurgeBoot.exe       (normal)
    ui\bin\ResurgeBoot-dev.exe   (pruebas: no pide administrador; solo sirve para simular)
#>
param([switch]$Dev)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$fw  = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319"
$csc = Join-Path $fw "csc.exe"
if (-not (Test-Path $csc)) { throw "No se encontró csc.exe de .NET Framework 4.8 en $fw" }

New-Item -ItemType Directory -Force obj, bin | Out-Null

# 1. Herramienta para convertir .resx -> .resources
& $csc /nologo /target:exe /out:obj\ResxToResources.exe /r:System.Windows.Forms.dll tools\ResxToResources.cs
if ($LASTEXITCODE) { throw "Falló la compilación de ResxToResources" }

# 2. Textos (español e inglés) -> recursos incrustados en el .exe
$resArgs = @()
foreach ($lang in "es", "en") {
    $out = "obj\ResurgeBoot.Strings.$lang.resources"
    & obj\ResxToResources.exe "resources\Strings.$lang.resx" $out
    if ($LASTEXITCODE) { throw "Falló la conversión de Strings.$lang.resx" }
    $resArgs += "/resource:$out,ResurgeBoot.Strings.$lang.resources"
}

# 3. Datos del programa (versión, nombre) que Windows muestra en Propiedades > Detalles
$version = (Get-Content (Join-Path $PSScriptRoot "..\VERSION") -TotalCount 1).Trim()
# Windows solo admite números en la versión del archivo: "0.1.0-beta.1" -> "0.1.0".
# El texto completo (con "-beta.1") se guarda en InformationalVersion y es el que se ve en "Acerca de".
$numeric = ($version -split '-')[0]
@"
using System.Reflection;
[assembly: AssemblyTitle("ResurgeBoot")]
[assembly: AssemblyProduct("ResurgeBoot")]
[assembly: AssemblyDescription("USB installer for macOS on unsupported Macs (uses OpenCore Legacy Patcher). Not affiliated with Dortania or Apple.")]
[assembly: AssemblyCopyright("Copyright (c) 2026 ResurgeBoot contributors - BSD 3-Clause")]
[assembly: AssemblyVersion("$numeric.0")]
[assembly: AssemblyFileVersion("$numeric.0")]
[assembly: AssemblyInformationalVersion("$version")]
"@ | Set-Content -Encoding UTF8 obj\AssemblyInfo.cs

# 4. Programa
if ($Dev) { $manifest = "app.dev.manifest"; $exe = "bin\ResurgeBoot-dev.exe" }
else      { $manifest = "app.manifest";     $exe = "bin\ResurgeBoot.exe" }

$sources = @(Get-ChildItem src\*.cs | ForEach-Object { $_.FullName }) + (Resolve-Path obj\AssemblyInfo.cs).Path
& $csc /nologo /target:winexe /optimize+ /platform:anycpu "/out:$exe" "/win32manifest:$manifest" `
    /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll `
    /r:System.Web.Extensions.dll @resArgs @sources
if ($LASTEXITCODE) { throw "Falló la compilación de ResurgeBoot" }
Write-Host "OK: $exe" -ForegroundColor Green
