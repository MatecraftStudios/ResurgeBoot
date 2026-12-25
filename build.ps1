<#
build.ps1 - Genera ResurgeBoot listo para repartir.

Resultado:
    dist\ResurgeBoot\                 carpeta del programa
        ResurgeBoot.exe               la interfaz (pide administrador)
        engine\resurgeboot_engine.exe el motor (con Python dentro: no hace falta instalarlo)
        engine\_internal\...      bibliotecas, base de datos y código de Dortania/Acidanthera
        README.md, README.en.md, LICENSE.txt, THIRD-PARTY-NOTICES.txt
        SHA256SUMS.txt                sumas SHA-256 de los dos .exe
    dist\ResurgeBoot-<versión>.zip    lo mismo comprimido, SIN carpeta dentro: al abrir el ZIP
                                      se ve ResurgeBoot.exe directamente
    dist\ResurgeBoot-<versión>.zip.sha256   suma SHA-256 del ZIP (para publicarla con la release)

Requisitos para COMPILAR (no para usar ResurgeBoot):
    - Windows 10/11 (trae .NET Framework 4.8 y su compilador de C#).
    - Python 3.12 o superior de python.org (probado con 3.14) en el PATH.
    - Internet la primera vez: descarga el código de Dortania/Acidanthera de
      GitHub (engine\tools\fetch_vendor.py) y PyInstaller de PyPI.

Uso (PowerShell, desde la carpeta del proyecto):
    powershell -ExecutionPolicy Bypass -File build.ps1
    powershell -ExecutionPolicy Bypass -File build.ps1 -SinPruebas   # más rápido

Este script NO toca ningún disco: solo compila y ejecuta pruebas en simulación.

Nota: algunos antivirus (p. ej. Avast) pueden bloquear o retirar los .exe
recién creados con PyInstaller aunque sean inofensivos (falso positivo). Si al
terminar falta algún archivo, revisa tu antivirus.
#>
param([switch]$SinPruebas)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$root = $PSScriptRoot
$version = (Get-Content VERSION -TotalCount 1).Trim()

function Step($text) { Write-Host "`n=== $text" -ForegroundColor Cyan }
function Check($what) { if ($LASTEXITCODE) { throw "Falló: $what (código $LASTEXITCODE)" } }
function Require-File($path, $what) {
    if (-not (Test-Path $path)) {
        throw "Falta $path ($what). Si existía, puede que el antivirus lo haya retirado."
    }
}

# ------------------------------------------------------------------ Python
Step "Python"
$sysPython = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $sysPython) { throw "No se encontró Python. Instálalo desde https://www.python.org/ (marca 'Add to PATH')." }
& python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"
if ($LASTEXITCODE) { throw "Hace falta Python 3.12 o superior." }

# Entorno aislado para compilar (no toca el Python del sistema)
$venv = Join-Path $root "build\venv"
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
    & python -m venv $venv; Check "crear build\venv"
}
& $py -m pip install --disable-pip-version-check -q -r engine\requirements-build.txt; Check "instalar PyInstaller"

# ------------------------------------------------------------------ Código de terceros
Step "Código de Dortania y Acidanthera (engine\vendor)"
$vendorOk = (Test-Path engine\vendor\macrecovery\macrecovery.py) -and
            (@(Get-ChildItem engine\vendor\oclp-*\ocvalidate\ocvalidate.exe -ErrorAction SilentlyContinue).Count -ge 2)
if (-not $vendorOk) {
    & $py engine\tools\fetch_vendor.py; Check "fetch_vendor.py"
} else { Write-Host "Ya descargado." }
# Quitar cachés de Python generados al probar (no deben ir en el paquete)
Get-ChildItem engine -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force

# ------------------------------------------------------------------ Pruebas del motor
if (-not $SinPruebas) {
    Step "Pruebas del motor"
    Push-Location engine
    & $py -m unittest discover -s tests; $code = $LASTEXITCODE
    Pop-Location
    if ($code) { throw "Fallaron las pruebas del motor" }
    Get-ChildItem engine -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
}

# ------------------------------------------------------------------ Motor -> resurgeboot_engine.exe
Step "Empaquetando el motor con PyInstaller"
New-Item -ItemType Directory -Force build | Out-Null
& $py engine\tools\trace_imports.py build\imports.json; Check "trace_imports.py"
Get-ChildItem engine -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
$env:RESURGEBOOT_IMPORTS = Join-Path $root "build\imports.json"
& $py -m PyInstaller --noconfirm --clean --log-level ERROR --distpath build\pyi-dist --workpath build\pyi-work engine\resurgeboot_engine.spec
Check "PyInstaller"
$engineExe = Join-Path $root "build\pyi-dist\resurgeboot_engine\resurgeboot_engine.exe"
Require-File $engineExe "motor empaquetado"

if (-not $SinPruebas) {
    Step "Probando el motor empaquetado (EFI de muestra, sin tocar discos)"
    & $py engine\tools\check_frozen.py $engineExe --rapido; Check "check_frozen.py"
}

# ------------------------------------------------------------------ Interfaz -> ResurgeBoot.exe
Step "Compilando la interfaz"
& (Join-Path $root "ui\build.ps1")
Set-Location $root   # ui\build.ps1 cambia de carpeta
Require-File (Join-Path $root "ui\bin\ResurgeBoot.exe") "interfaz"

# ------------------------------------------------------------------ Paquete final
Step "Montando dist\ResurgeBoot"
$out = Join-Path $root "dist\ResurgeBoot"
# Borrar el paquete anterior (con reintentos: el antivirus a veces bloquea archivos unos segundos)
for ($i = 1; ($i -le 4) -and (Test-Path $out); $i++) {
    # [IO.Directory]::Delete en vez de Remove-Item: este a veces se quedaba colgado.
    try { [IO.Directory]::Delete($out, $true) }
    catch {
        if ($i -eq 4) { throw }
        Write-Host "No se pudo borrar dist\ResurgeBoot (archivo en uso); reintentando en 10 s..."
        Start-Sleep -Seconds 10
    }
}
New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item (Join-Path $root "ui\bin\ResurgeBoot.exe") $out
Copy-Item (Join-Path $root "build\pyi-dist\resurgeboot_engine") (Join-Path $out "engine") -Recurse
Copy-Item (Join-Path $root "LICENSE.txt"), (Join-Path $root "README.md"), (Join-Path $root "README.en.md") $out
& $py engine\tools\make_notices.py (Join-Path $out "THIRD-PARTY-NOTICES.txt"); Check "make_notices.py"

if (-not $SinPruebas) {
    Step "Prueba final: la interfaz encuentra el motor empaquetado"
    $tmp = Join-Path $env:TEMP "resurgeboot-build-selftest.txt"
    & (Join-Path $root "ui\build.ps1") -Dev | Out-Null
    Set-Location $root
    Require-File (Join-Path $root "ui\bin\ResurgeBoot-dev.exe") "interfaz de pruebas"
    # La interfaz usa el motor indicado en RESURGEBOOT_ENGINE (el proceso hijo hereda la variable).
    $env:RESURGEBOOT_ENGINE = Join-Path $out "engine\resurgeboot_engine.exe"
    try {
        $p = Start-Process -FilePath (Join-Path $root "ui\bin\ResurgeBoot-dev.exe") -Wait -PassThru `
            -ArgumentList "--selftest", "`"$(Join-Path $root 'engine\tests\search_cases.json')`"", "`"$tmp`""
    } finally { Remove-Item Env:\RESURGEBOOT_ENGINE }
    Get-Content $tmp -Tail 1
    if ($p.ExitCode) { throw "La prueba de la interfaz con el motor empaquetado falló (ver $tmp)" }
}

Require-File (Join-Path $out "ResurgeBoot.exe") "interfaz en dist"
Require-File (Join-Path $out "engine\resurgeboot_engine.exe") "motor en dist"

# Sumas SHA-256 (formato de "sha256sum": suma, dos espacios, archivo). Sirven para
# comprobar que nadie ha cambiado los archivos y para buscarlos en VirusTotal.
function Get-Sha256Line([string]$file, [string]$name) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLowerInvariant() + "  " + $name
}
$sums = @(
    (Get-Sha256Line (Join-Path $out "ResurgeBoot.exe") "ResurgeBoot.exe"),
    (Get-Sha256Line (Join-Path $out "engine\resurgeboot_engine.exe") "engine/resurgeboot_engine.exe")
)
# Saltos de línea "\n" (no "\r\n") para que "sha256sum -c" funcione también en Linux y macOS.
[IO.File]::WriteAllText((Join-Path $out "SHA256SUMS.txt"), ($sums -join "`n") + "`n")

$zip = Join-Path $root "dist\ResurgeBoot-$version.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
# El antivirus suele analizar los .exe recién copiados y los bloquea unos segundos:
# se reintenta un par de veces antes de dar error.
for ($i = 1; $i -le 4; $i++) {
    # "$out\*" (el contenido, no la carpeta): así ResurgeBoot.exe queda a la vista al abrir el ZIP.
    try { Compress-Archive -Path (Join-Path $out '*') -DestinationPath $zip -ErrorAction Stop; break }
    catch {
        if (Test-Path $zip) { Remove-Item $zip -Force }
        if ($i -eq 4) { throw }
        Write-Host "Archivo en uso (¿antivirus?); reintentando en 10 s..."
        Start-Sleep -Seconds 10
    }
}
$mb = [math]::Round((Get-Item $zip).Length / 1MB)
$zipSum = Get-Sha256Line $zip "ResurgeBoot-$version.zip"
[IO.File]::WriteAllText("$zip.sha256", $zipSum + "`n")
Write-Host "`nOK: dist\ResurgeBoot  y  dist\ResurgeBoot-$version.zip ($mb MB)" -ForegroundColor Green
Write-Host "SHA-256: $zipSum"
