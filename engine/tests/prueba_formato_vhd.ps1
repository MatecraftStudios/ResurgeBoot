<#
prueba_formato_vhd.ps1 - Prueba RÁPIDA del formateo sobre un DISCO VIRTUAL (nunca un disco físico).

No descarga nada (tarda menos de un minuto). Comprueba la parte que falló en el
pendrive real: borrar, crear la partición EFI, esperar al volumen, formatear en
FAT32, copiar un archivo y quitar la letra. Al final verifica que:
  - la partición es de tipo "EFI System Partition" y FAT32,
  - el archivo copiado está dentro,
  - no le queda letra (el Explorador no la muestra ni pide formatearla),
  - el texto de diskpart sale con tildes correctas.

Uso, en PowerShell COMO ADMINISTRADOR, desde la carpeta ResurgeBoot:
    powershell -ExecutionPolicy Bypass -File engine\tests\prueba_formato_vhd.ps1
#>
$ErrorActionPreference = "Stop"
$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Ejecuta este script en un PowerShell abierto como administrador."
}
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"

$carpeta = Join-Path $env:TEMP "ResurgeBoot-prueba-formato"
New-Item -ItemType Directory -Force $carpeta | Out-Null
$vhd = Join-Path $carpeta "formato.vhdx"
if (Test-Path $vhd) {
    Dismount-DiskImage -ImagePath $vhd -ErrorAction SilentlyContinue | Out-Null
    Remove-Item $vhd -Force
}
# Disco virtual de 2 GB, con una partición NTFS previa para comprobar que se borra.
$script = Join-Path $carpeta "crear.txt"
@"
create vdisk file="$vhd" maximum=2048 type=expandable
select vdisk file="$vhd"
attach vdisk
convert mbr
create partition primary
format fs=ntfs quick label=ANTIGUO
"@ | Set-Content -Encoding ASCII $script
diskpart /s $script | Out-Null

$fallos = 0
function Comprobar($ok, $texto) {
    if ($ok) { Write-Host "  OK    $texto" -ForegroundColor Green }
    else     { Write-Host "  FALLO $texto" -ForegroundColor Red; $script:fallos++ }
}

try {
    $numero = (Get-DiskImage -ImagePath $vhd | Get-Disk).Number
    $disco = Get-Disk -Number $numero
    if ($disco.BusType -ne "File Backed Virtual") { throw "El disco $numero no es virtual. Abortando." }
    Write-Host "Disco virtual: número $numero" -ForegroundColor Cyan

    $salida = & python (Join-Path $PSScriptRoot "prueba_formato_vhd.py") $numero $disco.UniqueId 2>&1 |
        ForEach-Object { "$_" }
    $mensajes = foreach ($l in $salida) {
        if ($l.StartsWith("{")) { try { ($l | ConvertFrom-Json).mensaje } catch { $l } } else { $l }
    }
    $mensajes | ForEach-Object { Write-Host "    $_" }

    Write-Host "`nComprobaciones:" -ForegroundColor Cyan
    Comprobar ($salida -contains "RESULTADO=OK") "el motor terminó sin errores"
    $parts = @(Get-Partition -DiskNumber $numero)
    Comprobar ((Get-Disk -Number $numero).PartitionStyle -eq "GPT") "tabla de particiones GPT"
    Comprobar ($parts.Count -eq 2) "dos particiones (hay $($parts.Count))"
    Comprobar (-not ($parts | Where-Object { $_.DriveLetter })) "sin letras al terminar"
    $esp = $parts | Where-Object { $_.GptType -eq "{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}" }
    $datos = $parts | Where-Object { $_.GptType -eq "{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}" }
    Comprobar ($null -ne $esp) "partición 1 de tipo EFI System Partition"
    Comprobar ($null -ne $datos) "partición 2 de datos normal (visible en macOS)"
    foreach ($par in @(@($esp, "OPENCORE", "efi"), @($datos, "RESURGE", "datos"))) {
        $part, $etiqueta, $nombre = $par
        if (-not $part) { continue }
        $part | Add-PartitionAccessPath -AssignDriveLetter
        $part = Get-Partition -DiskNumber $numero -PartitionNumber $part.PartitionNumber
        # DriveInfo funciona también con particiones EFI (Get-Volume no las muestra).
        $info = New-Object IO.DriveInfo "$($part.DriveLetter)"
        Comprobar ($info.DriveFormat -eq "FAT32") "$etiqueta en FAT32 (es: $($info.DriveFormat))"
        Comprobar ($info.VolumeLabel -eq $etiqueta) "etiqueta $etiqueta (es: $($info.VolumeLabel))"
        Comprobar ((Get-Content "$($part.DriveLetter):\prueba.txt" -ErrorAction SilentlyContinue) -eq "ResurgeBoot prueba $nombre") "archivo copiado en $etiqueta"
        $part | Remove-PartitionAccessPath -AccessPath "$($part.DriveLetter):\"
    }
    $dp = ($mensajes | Where-Object { $_ -like "*DiskPart*" }) -join " "
    Comprobar ($dp -notmatch "versi[^ó]n|partici[^ó]n") "tildes de diskpart bien decodificadas"
}
finally {
    Dismount-DiskImage -ImagePath $vhd | Out-Null
    Remove-Item $vhd -Force -ErrorAction SilentlyContinue
}
if ($fallos) { Write-Host "`nRESULTADO: $fallos comprobaciones fallaron" -ForegroundColor Red; exit 1 }
Write-Host "`nRESULTADO: todo OK" -ForegroundColor Green
