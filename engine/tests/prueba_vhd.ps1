<#
prueba_vhd.ps1 - Prueba REAL del motor sobre un DISCO VIRTUAL (nunca sobre un disco físico).

Qué hace:
  1. Crea un archivo de disco virtual de 8 GB (VHDX, crece según se usa) en %TEMP%\ResurgeBoot-prueba.
  2. Lo conecta a Windows. Aparece como un disco más, con bus "File Backed Virtual".
  3. Averigua su número de disco PREGUNTÁNDOLE A WINDOWS por ESE archivo (no lo adivina).
  4. Ejecuta el motor en modo real con --permitir-virtual sobre ese disco:
     descarga la recuperación y OCLP (~1,6 GB), formatea el disco virtual y copia todo.
  5. Muestra el resultado (tipo de partición y archivos) y desconecta el disco virtual.

Requisitos: PowerShell COMO ADMINISTRADOR, Python 3 y engine\vendor descargado.
Uso (desde la carpeta ResurgeBoot):
    powershell -ExecutionPolicy Bypass -File engine\tests\prueba_vhd.ps1 -Modelo iMac14,4 -MacOS sequoia
#>
param(
    [string]$Modelo = "iMac14,4",
    [string]$MacOS = "sequoia",
    [int]$TamanoGB = 8
)
$ErrorActionPreference = "Stop"

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Ejecuta este script en un PowerShell abierto como administrador."
}

$engine = Join-Path $PSScriptRoot "..\resurgeboot_engine.py" | Resolve-Path
$carpeta = Join-Path $env:TEMP "ResurgeBoot-prueba"
New-Item -ItemType Directory -Force $carpeta | Out-Null
$vhd = Join-Path $carpeta "prueba.vhdx"

if (Test-Path $vhd) {
    # Si quedó conectado de una prueba anterior, lo desconectamos antes de borrarlo.
    Dismount-DiskImage -ImagePath $vhd -ErrorAction SilentlyContinue | Out-Null
    Remove-Item $vhd -Force
}

# 1-2. Crear y conectar el disco virtual con diskpart (no necesita Hyper-V).
$script = Join-Path $carpeta "crear.txt"
@"
create vdisk file="$vhd" maximum=$($TamanoGB * 1024) type=expandable
select vdisk file="$vhd"
attach vdisk
"@ | Set-Content -Encoding ASCII $script
diskpart /s $script | Out-Host

try {
    # 3. Número de disco del VHDX recién conectado, preguntado a Windows.
    $numero = (Get-DiskImage -ImagePath $vhd | Get-Disk).Number
    $disco = Get-Disk -Number $numero
    if ($disco.BusType -ne "File Backed Virtual") { throw "El disco $numero no es virtual. Abortando." }
    Write-Host "Disco virtual: número $numero, id $($disco.UniqueId)" -ForegroundColor Cyan

    # 4. Motor en modo real SOLO sobre ese disco virtual.
    python $engine crear --modelo $Modelo --macos $MacOS --disco $numero `
        --confirmar-id $disco.UniqueId --real --permitir-virtual `
        --trabajo (Join-Path $carpeta "trabajo") | ForEach-Object {
            $m = $_ | ConvertFrom-Json
            switch ($m.tipo) {
                "progreso" { Write-Host ("[{0,3}%] {1}" -f $m.porcentaje, $m.paso) }
                "error"    { Write-Host "ERROR $($m.codigo): $($m.mensaje)" -ForegroundColor Red }
                "aviso"    { Write-Host "AVISO: $($m.mensaje)" -ForegroundColor Yellow }
                "fin"      { Write-Host "FIN ok=$($m.ok): $($m.resumen)" -ForegroundColor Green }
            }
        }

    # 5. Comprobar el resultado.
    Get-Partition -DiskNumber $numero | Format-Table PartitionNumber, Size, GptType, DriveLetter -AutoSize
    $part = Get-Partition -DiskNumber $numero | Where-Object { $_.GptType -eq "{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}" }
    if ($part) {
        $part | Add-PartitionAccessPath -AssignDriveLetter
        $letra = (Get-Partition -DiskNumber $numero -PartitionNumber $part.PartitionNumber).DriveLetter
        Get-ChildItem "$($letra):\" -Recurse -Force -Depth 2 | Select-Object FullName, Length | Format-Table -AutoSize
        $part | Remove-PartitionAccessPath -AccessPath "$($letra):\"
    } else {
        Write-Host "No se encontró una partición EFI en el disco virtual." -ForegroundColor Red
    }
}
finally {
    Dismount-DiskImage -ImagePath $vhd | Out-Null
    Write-Host "Disco virtual desconectado. Archivo: $vhd (puedes borrarlo)."
}
