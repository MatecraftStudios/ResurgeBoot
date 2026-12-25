"""
usb.py - Encontrar pendrives y prepararlos (borrar, particionar, formatear).

ESTE ES EL MÓDULO PELIGROSO: aquí se borran discos. Por eso tiene varias capas
de seguridad, y todas se comprueban otra vez justo antes de borrar:

  1. Solo se aceptan discos con bus USB/SD y que Windows considera
     "Removable Media" (pendrives y lectores de tarjetas). Los discos duros o
     SSD externos aparecen como "fijos" y se excluyen siempre.
  2. Nunca el disco del sistema, ni el de arranque, ni el que contiene la
     unidad de Windows (%SystemDrive%), ni discos sin conexión o de solo lectura.
  3. Para borrar hay que pasar el identificador único del disco (UniqueId) que
     la interfaz mostró al usuario y que este confirmó. Si el disco cambió (se
     desenchufó y se puso otro), los identificadores no coinciden y se cancela.
  4. Modo simulación (dry-run): enseña exactamente qué se haría, sin escribir.

Para pruebas existe "permitir_virtual": acepta discos virtuales (archivos .vhd/
.vhdx montados, bus "File Backed Virtual"). La interfaz nunca lo activa.

Cómo queda el pendrive (Rufus-style, todo con herramientas de Windows):
  - Tabla de particiones GPT.
  - Partición 1 "OPENCORE", FAT32, 2,5 GB: OpenCore y la recuperación de macOS.
    Al final se marca como "EFI System Partition" (ESP), igual que el pendrive
    donde OCLP instala OpenCore en macOS. Es la que el Mac muestra como
    "EFI Boot". macOS oculta las particiones EFI: no sale en el Finder.
  - Partición 2 "RESURGE", FAT32 normal, el resto (máximo 31 GiB: Windows no
    formatea en FAT32 más de 32 GB): OpenCore-Patcher.pkg e instrucciones.
    macOS la muestra en el Finder.
  - Las dos se crean como particiones de datos sin letra (Windows no deja
    formatear particiones EFI en pendrives) y sin letra automática, para que no
    aparezca el aviso "Hay que formatear el disco". Se les pone letra solo para
    copiar y se quita al terminar.
"""

import ctypes
import json
import os
import shutil
import string
import subprocess
import tempfile
import time
from pathlib import Path

from .protocol import EngineError, aviso, log
from .i18n import t

ESP_GUID = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"   # tipo GPT "EFI System Partition"
DATA_GUID = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"  # tipo GPT "Basic Data" (datos normal)
# El pendrive lleva DOS particiones FAT32:
#  1. "OPENCORE" (tipo EFI): OpenCore y la recuperación de macOS. Es la que el
#     Mac muestra como "EFI Boot". macOS la oculta (no sale en el Finder).
#  2. "RESURGE" (partición normal): OpenCore-Patcher.pkg y las instrucciones.
#     macOS la muestra en el Finder para poder instalar OCLP después.
EFI_PARTITION_MB = 2560          # recuperación (~1 GB) + EFI (~60 MB) + margen
MAX_DATA_PARTITION_MB = 31 * 1024  # Windows no formatea en FAT32 más de 32 GB
EFI_LABEL = "OPENCORE"
DATA_LABEL = "RESURGE"
VOLUME_LABEL = EFI_LABEL
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Rutas absolutas a las herramientas de Windows: así nunca se ejecuta por error
# otro programa con el mismo nombre que esté en el PATH.
_SYSTEM32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
POWERSHELL = str(_SYSTEM32 / "WindowsPowerShell" / "v1.0" / "powershell.exe")
DISKPART = str(_SYSTEM32 / "diskpart.exe")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# --------------------------------------------------------------------------
# Listado de discos (solo lectura)
# --------------------------------------------------------------------------

_PS_LIST = r"""
$ErrorActionPreference = 'Stop'
$sysLetter = $env:SystemDrive.Substring(0,1)
$sysDisk = (Get-Partition -DriveLetter $sysLetter).DiskNumber
$wmi = @{}
Get-CimInstance Win32_DiskDrive | ForEach-Object { $wmi[[int]$_.Index] = $_ }
$out = @()
foreach ($d in Get-Disk) {
  $w = $wmi[[int]$d.Number]
  $vols = @()
  foreach ($p in (Get-Partition -DiskNumber $d.Number -ErrorAction SilentlyContinue)) {
    $v = $p | Get-Volume -ErrorAction SilentlyContinue
    $vols += [pscustomobject]@{ Letter = [string]$p.DriveLetter; Label = [string]$v.FileSystemLabel; FileSystem = [string]$v.FileSystem }
  }
  $out += [pscustomobject]@{
    Number = [int]$d.Number; FriendlyName = [string]$d.FriendlyName; SerialNumber = [string]$d.SerialNumber
    UniqueId = [string]$d.UniqueId; Size = [int64]$d.Size; BusType = [string]$d.BusType
    IsSystem = [bool]$d.IsSystem; IsBoot = [bool]$d.IsBoot; IsOffline = [bool]$d.IsOffline
    IsReadOnly = [bool]$d.IsReadOnly; PartitionStyle = [string]$d.PartitionStyle
    MediaType = [string]$w.MediaType; HoldsSystemDrive = ([int]$d.Number -eq [int]$sysDisk)
    Volumes = $vols
  }
}
ConvertTo-Json -InputObject @($out) -Depth 4 -Compress
"""


def _powershell(script: str) -> str:
    # Sin esto, PowerShell 5.1 escribe en la página OEM al redirigir la salida
    # y los nombres con tildes llegarían rotos.
    script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n" + script
    res = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    if res.returncode != 0:
        raise EngineError("POWERSHELL", t("e_powershell", detalle=res.stderr.strip()[:500]))
    return res.stdout


def _all_disks() -> list:
    data = json.loads(_powershell(_PS_LIST) or "[]")
    return data if isinstance(data, list) else [data]


def _drive_letters(volumes: list) -> list:
    """
    Letras (C, D...) de las particiones de un disco. Una partición sin letra llega
    de PowerShell como el carácter nulo ("\x00"), no como texto vacío: se descarta.
    (Pasaba con el pendrive creado por ResurgeBoot, cuyas dos particiones no tienen letra.)
    """
    return [v["Letter"] for v in volumes
            if len(v.get("Letter") or "") == 1 and v["Letter"].isascii() and v["Letter"].isalpha()]


def _rejection_reason(d: dict, permitir_virtual: bool) -> str:
    """Devuelve por qué NO se puede usar este disco, o "" si se puede."""
    if d["IsSystem"] or d["IsBoot"] or d["HoldsSystemDrive"]:
        return t("d_sistema")
    if d["IsOffline"]:
        return t("d_offline")
    if d["IsReadOnly"]:
        return t("d_solo_lectura")
    if d["Size"] <= 0:
        return t("d_sin_medio")
    virtual = d["BusType"] == "File Backed Virtual"
    if virtual:
        return "" if permitir_virtual else t("d_virtual")
    if d["BusType"] not in ("USB", "SD", "MMC"):
        return t("d_bus", bus=d['BusType'])
    if d["MediaType"] != "Removable Media":
        return t("d_fijo")
    return ""


def list_removable(permitir_virtual: bool = False) -> list:
    """Lista de discos que se pueden usar, con datos para mostrar al usuario."""
    usable = []
    for d in _all_disks():
        motivo = _rejection_reason(d, permitir_virtual)
        if motivo:
            log(t("l_excluido", numero=d['Number'], nombre=d['FriendlyName'], motivo=motivo))
            continue
        letras = _drive_letters(d.get("Volumes") or [])
        usable.append({
            "numero": d["Number"],
            "nombre": d["FriendlyName"].strip(),   # algunos pendrives traen espacios delante (" PHILIPS USB")
            "tamano": d["Size"],
            "bus": d["BusType"],
            "id": d["UniqueId"],
            "serie": d["SerialNumber"],
            "letras": letras,
            "virtual": d["BusType"] == "File Backed Virtual",
        })
    return usable


def find_and_check(numero: int, id_confirmado: str, permitir_virtual: bool) -> dict:
    """
    Vuelve a leer los discos y comprueba que 'numero' sigue siendo el MISMO
    pendrive que el usuario confirmó y que sigue cumpliendo las reglas.
    """
    for d in _all_disks():
        if d["Number"] != numero:
            continue
        motivo = _rejection_reason(d, permitir_virtual)
        if motivo:
            raise EngineError("DISCO_NO_PERMITIDO", t("e_disco_no_permitido", numero=numero, motivo=motivo))
        if not id_confirmado or d["UniqueId"] != id_confirmado:
            raise EngineError("DISCO_CAMBIADO", t("e_disco_cambiado"))
        return d
    raise EngineError("DISCO_NO_ENCONTRADO", t("e_disco_no_encontrado", numero=numero))


# --------------------------------------------------------------------------
# Preparación del pendrive
# --------------------------------------------------------------------------

def layout_mb(disk_size: int) -> tuple:
    """
    Tamaños en MB de las dos particiones: (EFI, datos).
    La de datos ocupa el resto del disco (menos 16 MB de margen), máximo 31 GiB.
    """
    total = disk_size // (1024 * 1024) - 16
    return EFI_PARTITION_MB, max(0, min(MAX_DATA_PARTITION_MB, total - EFI_PARTITION_MB))


def _free_letters(n: int) -> list:
    usadas = {d[0].upper() for d in os.listdrives()} if hasattr(os, "listdrives") else set()
    if not usadas:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        usadas = {string.ascii_uppercase[i] for i in range(26) if bitmask & (1 << i)}
    libres = [l for l in reversed(string.ascii_uppercase[3:]) if l not in usadas]  # de Z hacia D
    if len(libres) < n:
        raise EngineError("SIN_LETRAS", t("e_sin_letras"))
    return libres[:n]


def ps_prepare_script(numero: int, efi_mb: int, data_mb: int, unique_id: str) -> str:
    """
    PowerShell que borra el pendrive y crea las dos particiones. Devuelve (en la
    salida) sus números: RESURGEBOOT_PARTICION (EFI) y RESURGEBOOT_DATOS.

    - Antes de tocar nada vuelve a comprobar que el disco es el confirmado
      (UniqueId) y que no es del sistema: segunda barrera por si algo cambió
      entre la comprobación de Python y este momento.
    - La partición se crea como partición de DATOS normal. Windows no permite
      formatear particiones de tipo EFI en medios extraíbles (error 0x8004255A,
      "No se admite la operación en medios extraíbles"), por eso el tipo EFI se
      intenta poner solo al final.
    - New-Partition sin -AssignDriveLetter no da letra, y además se marca la
      partición como "sin letra automática": así el Explorador no ve un volumen
      sin formato y no muestra su aviso "Hay que formatear el disco".
    - Tamaños: los pedidos; la de datos, como mucho el hueco libre real.
    """
    # Las marcas RESURGEBOOT_* salen con 'exit 0': si PowerShell terminara con error,
    # Python solo vería un fallo genérico y no sabría que el disco cambió.
    uid = unique_id.replace("'", "''")
    return f"""
$ErrorActionPreference = 'Stop'
$d = Get-Disk -Number {numero}
if ([string]$d.UniqueId -ne '{uid}') {{ Write-Output 'RESURGEBOOT_DISCO_CAMBIADO'; exit 0 }}
if ($d.IsSystem -or $d.IsBoot) {{ Write-Output 'RESURGEBOOT_DISCO_SISTEMA'; exit 0 }}
if ($d.IsReadOnly) {{ Set-Disk -Number {numero} -IsReadOnly $false }}
if ([string]$d.PartitionStyle -ne 'RAW') {{
  Clear-Disk -Number {numero} -RemoveData -RemoveOEM -Confirm:$false
}}
# En algunos pendrives Clear-Disk deja el disco ya inicializado (GPT o MBR) en
# vez de "RAW", y entonces Initialize-Disk falla. Se actúa según el estado REAL.
try {{ Update-Disk -Number {numero} }} catch {{ }}
$d = Get-Disk -Number {numero}
switch ([string]$d.PartitionStyle) {{
  'RAW'   {{ Initialize-Disk -Number {numero} -PartitionStyle GPT }}
  'GPT'   {{ }}
  default {{ Set-Disk -Number {numero} -PartitionStyle GPT }}
}}
# Quitar cualquier partición que haya quedado (p. ej. la "reservada" de Microsoft).
Get-Partition -DiskNumber {numero} -ErrorAction SilentlyContinue | Remove-Partition -Confirm:$false
try {{ Update-Disk -Number {numero} }} catch {{ }}
$d = Get-Disk -Number {numero}
if ([string]$d.PartitionStyle -ne 'GPT') {{ throw "El disco no quedó en GPT (está en $($d.PartitionStyle))." }}
$p = New-Partition -DiskNumber {numero} -Size ([int64]{efi_mb} * 1MB) -GptType '{{{DATA_GUID}}}'
try {{ Set-Partition -DiskNumber {numero} -PartitionNumber $p.PartitionNumber -NoDefaultDriveLetter $true }} catch {{ }}
$d = Get-Disk -Number {numero}
$libre = [math]::Floor(([int64]$d.LargestFreeExtent - 1MB) / 1MB) * 1MB
$size = [math]::Min([int64]{data_mb} * 1MB, $libre)
$q = New-Partition -DiskNumber {numero} -Size $size -GptType '{{{DATA_GUID}}}'
try {{ Set-Partition -DiskNumber {numero} -PartitionNumber $q.PartitionNumber -NoDefaultDriveLetter $true }} catch {{ }}
Write-Output ('RESURGEBOOT_PARTICION=' + $p.PartitionNumber)
Write-Output ('RESURGEBOOT_DATOS=' + $q.PartitionNumber)
"""


def ps_volume_ready_script(numero: int, particion: int) -> str:
    """'rescan' de Windows (Update-HostStorageCache) y ¿existe ya el volumen?"""
    return f"""
$ErrorActionPreference = 'Stop'
# El rescan ayuda, pero si falla seguimos mirando igualmente.
try {{ Update-HostStorageCache }} catch {{ }}
$p = Get-Partition -DiskNumber {numero} -PartitionNumber {particion}
# El volumen existe cuando la partición tiene una ruta \\\\?\\Volume{{...}}\\ (señal más fiable
# que Get-Volume, que a veces no muestra los volúmenes de particiones EFI).
$conRuta = @($p.AccessPaths | Where-Object {{ $_ -like '\\\\?\\Volume*' }}).Count -gt 0
$v = $p | Get-Volume -ErrorAction SilentlyContinue
if ($conRuta -or $v) {{ Write-Output 'RESURGEBOOT_VOLUMEN=SI' }} else {{ Write-Output 'RESURGEBOOT_VOLUMEN=NO' }}
"""


def ps_format_script(numero: int, particion, label: str = EFI_LABEL) -> str:
    """Formatea en FAT32 la partición indicada (sin necesitar letra)."""
    return f"""
$ErrorActionPreference = 'Stop'
Get-Partition -DiskNumber {numero} -PartitionNumber {particion} |
  Format-Volume -FileSystem FAT32 -NewFileSystemLabel '{label}' -Force -Confirm:$false | Out-Null
Write-Output 'RESURGEBOOT_FORMATO=OK'
"""


def ps_assign_letter_script(numero: int, particion, letra: str) -> str:
    return f"""
$ErrorActionPreference = 'Stop'
Add-PartitionAccessPath -DiskNumber {numero} -PartitionNumber {particion} -AccessPath '{letra}:\\'
Write-Output 'RESURGEBOOT_LETRA=OK'
"""


def diskpart_format_script(numero: int, particion, letra: str = "", label: str = EFI_LABEL) -> str:
    """
    Plan B si Format-Volume falla: formatear con diskpart seleccionando la
    partición explícitamente (diskpart pasa el foco también a su volumen).
    """
    lineas = [
        "rescan",
        f"select disk {numero}",
        f"select partition {particion}",
        f'format fs=fat32 quick label="{label}"',
    ]
    if letra:
        lineas.append(f"assign letter={letra}")
    return "\n".join(lineas + [""])


def diskpart_assign_script(numero: int, particion, letra: str) -> str:
    return "\n".join([f"select disk {numero}", f"select partition {particion}", f"assign letter={letra}", ""])


def diskpart_finish_script(numero: int, particion, letra: str) -> str:
    """Quita la letra: Windows vacía la caché y el pendrive queda listo para el Mac."""
    return "\n".join([
        f"select disk {numero}",
        f"select partition {particion}",
        f"remove letter={letra}",
        "",
    ])


def diskpart_esp_script(numero: int, particion) -> str:
    """Intenta marcar la partición como EFI (en pendrives Windows puede negarse)."""
    return "\n".join([
        f"select disk {numero}",
        f"select partition {particion}",
        f"set id={ESP_GUID} override",
        "",
    ])


def _oem_encoding() -> str:
    """
    Página de códigos OEM de Windows (850 en español, 437 en inglés...). Es la
    que usan diskpart y otras herramientas de consola al escribir en un archivo
    o tubería; si se lee como UTF-8 salen cosas como "versi<n".
    """
    try:
        return f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    except Exception:
        return "cp850"


def decode_console(data: bytes) -> str:
    return data.decode(_oem_encoding(), errors="replace")


def _run_diskpart(script: str, check: bool = True):
    """Ejecuta un guion de diskpart. Devuelve (código de salida, texto)."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="ascii") as f:
        f.write(script)
        path = f.name
    try:
        res = subprocess.run([DISKPART, "/s", path], capture_output=True, creationflags=_NO_WINDOW)
    finally:
        os.unlink(path)
    texto = decode_console(res.stdout)
    for linea in texto.splitlines():
        if linea.strip():
            log(f"[diskpart] {linea.strip()}")
    if check and res.returncode != 0:
        raise EngineError("DISKPART", t("e_diskpart", codigo=res.returncode))
    return res.returncode, texto


def _marker(salida: str, nombre: str) -> str:
    """Valor de una línea 'RESURGEBOOT_NOMBRE=valor' de la salida de PowerShell."""
    for linea in salida.splitlines():
        if linea.startswith(f"RESURGEBOOT_{nombre}="):
            return linea.split("=", 1)[1].strip()
    return ""


# Tiempos de espera (segundos). Las pruebas los reducen.
VOLUME_WAIT_S = 15
LETTER_WAIT_S = 15
FORMAT_ATTEMPTS = 3


def _wait_for_volume(numero: int, particion: int, sleep=time.sleep) -> None:
    """
    Tras crear la partición, Windows tarda en crear su volumen (en pendrives
    reales, a veces varios segundos; en discos virtuales es instantáneo). Si se
    formatea antes, diskpart dice "No hay un volumen seleccionado".
    """
    for intento in range(VOLUME_WAIT_S):
        if _marker(_powershell(ps_volume_ready_script(numero, particion)), "VOLUMEN") == "SI":
            if intento:
                log(t("l_volumen_listo", segundos=intento))
            return
        sleep(1)
    raise EngineError("SIN_VOLUMEN", t("e_sin_volumen_part", particion=particion, segundos=VOLUME_WAIT_S))


def _filesystem(letra: str) -> str:
    """
    Sistema de archivos de una letra ("FAT32", "NTFS"...) o "" si no está montada.
    Se pregunta directamente a Windows: Get-Volume no muestra las particiones EFI.
    """
    nombre = ctypes.create_unicode_buffer(64)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        f"{letra}:\\", None, 0, None, None, None, nombre, len(nombre))
    return nombre.value if ok else ""


def _wait_for_letter(letra: str, sleep=time.sleep) -> None:
    for _ in range(LETTER_WAIT_S):
        if _filesystem(letra).upper() == "FAT32":
            return
        sleep(1)
    raise EngineError("SIN_VOLUMEN", t("e_sin_volumen", letra=letra))


def _format_once(numero: int, particion: int, label: str) -> bool:
    """Un intento de formateo: primero PowerShell (Format-Volume) y, si falla, diskpart."""
    try:
        if _marker(_powershell(ps_format_script(numero, particion, label)), "FORMATO") == "OK":
            return True
    except EngineError as e:
        log(t("l_format_volume_fallo", detalle=e.mensaje[:300]))
    codigo, _ = _run_diskpart(diskpart_format_script(numero, particion, label=label), check=False)
    if codigo != 0:
        log(t("l_diskpart_codigo", codigo=codigo, hex=f"{codigo & 0xFFFFFFFF:08X}"))
    return codigo == 0


def _format_partition(numero: int, particion: int, label: str, sleep) -> None:
    """Espera al volumen y formatea en FAT32 (hasta 3 intentos)."""
    for intento in range(1, FORMAT_ATTEMPTS + 1):
        _wait_for_volume(numero, particion, sleep)
        if _format_once(numero, particion, label):
            return
        if intento == FORMAT_ATTEMPTS:
            raise EngineError("FORMATO", t("e_formato", intentos=FORMAT_ATTEMPTS))
        log(t("l_reintento_formato", intento=intento + 1, total=FORMAT_ATTEMPTS))
        sleep(2)


def _assign_letter(numero: int, particion: int, letra: str) -> None:
    try:
        if _marker(_powershell(ps_assign_letter_script(numero, particion, letra)), "LETRA") == "OK":
            return
    except EngineError as e:
        log(t("l_letra_ps_fallo", detalle=e.mensaje[:300]))
    codigo, _ = _run_diskpart(diskpart_assign_script(numero, particion, letra), check=False)
    if codigo != 0:
        raise EngineError("DISKPART", t("e_diskpart", codigo=f"{codigo} / 0x{codigo & 0xFFFFFFFF:08X}"))


def format_drive(numero: int, efi_mb: int, data_mb: int, unique_id: str, sleep=time.sleep) -> dict:
    """
    Borra, particiona y formatea. Devuelve un diccionario con las dos particiones:
      {"efi": (número, letra), "datos": (número, letra)}

    1. PowerShell: comprobar disco, borrar, GPT y crear las dos particiones (sin letra).
    2. Para cada una: esperar a que Windows cree el volumen (rescan cada segundo,
       hasta 15 s) y formatear FAT32 (Format-Volume y, si falla, diskpart).
    3. Poner una letra a cada una solo para copiar, y esperar a que estén montadas.
    """
    if not is_admin():
        raise EngineError("SIN_ADMIN", t("e_sin_admin"))

    try:
        salida = _powershell(ps_prepare_script(numero, efi_mb, data_mb, unique_id))
    except EngineError as e:
        if e.codigo != "POWERSHELL":
            raise
        raise EngineError("PARTICION", t("e_particion", detalle=e.mensaje))
    if "RESURGEBOOT_DISCO_CAMBIADO" in salida:
        raise EngineError("DISCO_CAMBIADO", t("e_disco_cambiado"))
    if "RESURGEBOOT_DISCO_SISTEMA" in salida:
        raise EngineError("DISCO_NO_PERMITIDO", t("e_disco_no_permitido", numero=numero, motivo=t("d_sistema")))
    v_efi, v_datos = _marker(salida, "PARTICION"), _marker(salida, "DATOS")
    if not (v_efi.isdigit() and v_datos.isdigit()):
        raise EngineError("PARTICION", t("e_particion", detalle=salida.strip()[-300:]))
    p_efi, p_datos = int(v_efi), int(v_datos)
    log(t("l_particion_creada", particion=f"{p_efi} ({EFI_LABEL}), {p_datos} ({DATA_LABEL})"))

    _format_partition(numero, p_efi, EFI_LABEL, sleep)
    _format_partition(numero, p_datos, DATA_LABEL, sleep)

    l_efi, l_datos = _free_letters(2)
    _assign_letter(numero, p_efi, l_efi)
    _assign_letter(numero, p_datos, l_datos)
    _wait_for_letter(l_efi, sleep)
    _wait_for_letter(l_datos, sleep)
    return {"efi": (p_efi, l_efi), "datos": (p_datos, l_datos)}


def finish_drive(numero: int, partes: dict) -> None:
    """
    Quita las letras (Windows escribe todo lo pendiente al desmontar) y marca la
    primera partición como EFI, igual que el pendrive de OCLP (así la arrancó el
    iMac de la primera prueba real). La de datos queda normal: macOS la muestra.
    Si Windows no deja marcarla como EFI, queda como FAT32 normal y se avisa.
    """
    p_efi, l_efi = partes["efi"]
    p_datos, l_datos = partes["datos"]
    _run_diskpart(diskpart_finish_script(numero, p_datos, l_datos))
    _run_diskpart(diskpart_finish_script(numero, p_efi, l_efi))
    codigo, _ = _run_diskpart(diskpart_esp_script(numero, p_efi), check=False)
    if codigo == 0:
        log(t("l_esp_ok"))
    else:
        aviso(t("a_esp_no", hex=f"{codigo & 0xFFFFFFFF:08X}"))


def copy_tree_with_progress(src: Path, dst: Path, on_bytes) -> None:
    """Copia una carpeta entera, llamando on_bytes(n) por cada bloque copiado."""
    for root, _dirs, files in os.walk(src):
        rel = Path(root).relative_to(src)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for name in files:
            copy_file_with_progress(Path(root) / name, dst / rel / name, on_bytes)


def copy_file_with_progress(src: Path, dst: Path, on_bytes) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        while True:
            chunk = fi.read(4 << 20)
            if not chunk:
                break
            fo.write(chunk)
            on_bytes(len(chunk))
        fo.flush()
        os.fsync(fo.fileno())  # obliga a Windows a escribir de verdad en el pendrive


def tree_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
