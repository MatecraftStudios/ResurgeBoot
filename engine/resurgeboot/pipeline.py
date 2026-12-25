"""
pipeline.py - El proceso completo de "crear el pendrive", paso a paso.

Orden de los pasos (pensado para no dejar el pendrive borrado si algo falla):
  1. Comprobaciones (modelo, versión, permisos, pendrive).
  2. Consultar a Apple y a GitHub qué hay que descargar y cuánto ocupa.
  3. Construir el EFI de OpenCore (en una carpeta temporal del PC).
  4. Descargar la imagen de recuperación de macOS (BaseSystem.dmg).
  5. Descargar el instalador de OCLP (.pkg).
  6. Borrar y formatear el pendrive      <- primer paso que toca el pendrive
  7. Copiar todo al pendrive.
  8. Marcar la partición como EFI y desmontarla.

En modo simulación (dry-run) se hacen 1, 2 y 3 (el EFI se construye en la
carpeta temporal del PC, nunca en el pendrive) y del resto solo se muestra
lo que se haría: no se descarga nada grande, no se borra ni se escribe nada
en ningún disco.
"""

import json
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import models, oclp_efi, oclp_pkg, recovery, usb, versions
from .i18n import language, t
from .protocol import EngineError, aviso, emit, log, progreso


@dataclass
class Request:
    modelo: str
    macos: str
    disco: int = None            # número de disco de Windows
    confirmar_id: str = ""       # UniqueId del disco que el usuario confirmó
    simular: bool = True         # dry-run por defecto: hay que pedir lo contrario
    trabajo: Path = None         # carpeta de trabajo en el PC
    permitir_virtual: bool = False
    vendor: Path = None          # carpeta engine/vendor


# Peso de cada paso en la barra de progreso (suman 100).
PESOS = [("comprobar", 2), ("consultar", 3), ("efi", 10), ("recovery", 35),
         ("pkg", 25), ("formatear", 5), ("copiar", 18), ("finalizar", 2)]


class Progress:
    """Convierte "paso X al Y%" en un porcentaje global de 0 a 100."""

    def __init__(self):
        self.inicio = {}
        acumulado = 0
        for nombre, peso in PESOS:
            self.inicio[nombre] = (acumulado, peso)
            acumulado += peso

    def __call__(self, paso: str, fraccion: float, texto: str):
        base, peso = self.inicio[paso]
        progreso(base + peso * max(0.0, min(1.0, fraccion)), texto, fase=paso)


def _readme_text(version: versions.MacOSVersion, modelo: str, pkg_version: str) -> str:
    """Instrucciones que se dejan en el pendrive (español e inglés)."""
    return f"""ResurgeBoot - {version.nombre} para {modelo}
=========================================================

ESPAÑOL
-------
Este pendrive tiene dos partes:
  - "EFI Boot": OpenCore y la recuperación de macOS. Es la que eliges al
    encender el Mac con Option. macOS la oculta: no sale en el Finder.
  - "RESURGE": este archivo y OpenCore-Patcher.pkg. Sale en el Finder.

1. Si tu modelo necesita cable de red (ResurgeBoot te lo avisó), conéctalo:
   la instalación descarga macOS desde Apple.
2. Enciende el Mac manteniendo pulsada la tecla Option (Alt). Elige "EFI Boot".
3. En el menú de OpenCore elige la recuperación de macOS (icono gris).
4. Solo si quieres instalar desde cero: abre Utilidad de Discos y borra el
   disco interno como APFS / GUID. (¡Esto borra todo lo que haya en el Mac!)
   Si solo actualizas, sáltate este paso.
5. Cierra Utilidad de Discos y elige "Reinstalar macOS".
   Durante la instalación el Mac se reinicia varias veces: cada vez, mantén
   Option, elige "EFI Boot" y luego el disco "macOS Installer" o el nombre de
   tu disco (normalmente "Macintosh HD").

   IMPORTANTE: hasta que hagas el paso 7a, el Mac SOLO arranca macOS desde
   este pendrive. Si lo enciendes sin él (o sin pulsar Option), verás un
   círculo tachado: no está roto. Pon el pendrive, enciende con Option,
   elige "EFI Boot" y después "Macintosh HD".

6. Ya en macOS, abre el Finder: en la barra lateral sale el pendrive
   "RESURGE". Haz doble clic en OpenCore-Patcher.pkg para instalarlo
   (OpenCore Legacy Patcher {pkg_version}).
7. Abre la app OpenCore-Patcher (en Aplicaciones):
   a) "Build and Install OpenCore" -> instálalo en el disco INTERNO
      ("Macintosh HD"). Reinicia: desde ahora el Mac arranca solo, sin pendrive.
   b) "Post-Install Root Patch" -> "Start Root Patching" y reinicia.
      Sin esto, la imagen y el Wi-Fi pueden ir mal o lentos.
   OpenCore Legacy Patcher NO lo hace solo la primera vez: hay que pulsarlo a mano. Después de
   ese primer parcheo, OpenCore Legacy Patcher instala un servicio que avisa solo cuando una
   actualización de macOS borre los parches.

ENGLISH
-------
This USB drive has two parts:
  - "EFI Boot": OpenCore and macOS Recovery. Choose it when you power on the
    Mac holding Option. macOS hides it: it does not show in the Finder.
  - "RESURGE": this file and OpenCore-Patcher.pkg. It shows in the Finder.

1. If ResurgeBoot warned that your model needs a network cable, plug it in: the
   installer downloads macOS from Apple.
2. Power on holding the Option (Alt) key. Choose "EFI Boot".
3. In the OpenCore menu choose macOS Recovery (grey icon).
4. Only for a clean install: open Disk Utility and erase the internal disk
   as APFS / GUID. (This erases everything on the Mac!) Skip it to upgrade.
5. Quit Disk Utility and choose "Reinstall macOS". The Mac reboots several
   times: each time hold Option, choose "EFI Boot", then "macOS Installer" or
   your disk's name (usually "Macintosh HD").

   IMPORTANT: until you do step 7a, the Mac can ONLY boot macOS from this
   USB drive. Without it (or without holding Option) you will see a crossed
   circle: nothing is broken. Plug the drive in, hold Option, choose
   "EFI Boot" and then "Macintosh HD".

6. Once in macOS, open the Finder: the "RESURGE" drive is in the sidebar.
   Double-click OpenCore-Patcher.pkg to install it
   (OpenCore Legacy Patcher {pkg_version}).
7. Open the OpenCore-Patcher app (in Applications):
   a) "Build and Install OpenCore" -> install it to the INTERNAL disk
      ("Macintosh HD"). Reboot: from now on the Mac boots without the USB drive.
   b) "Post-Install Root Patch" -> "Start Root Patching", then reboot.
      Without this, graphics and Wi-Fi may be broken or slow.
   OpenCore Legacy Patcher does NOT do this by itself the first time. After the first root
   patch, OpenCore Legacy Patcher installs a service that prompts again after macOS updates.

ResurgeBoot no es un proyecto oficial ni está afiliado a Dortania, a Acidanthera ni a Apple.
«Mac» y «macOS» son marcas de Apple Inc.
ResurgeBoot is not an official project and is not affiliated with Dortania, Acidanthera or Apple.
"Mac" and "macOS" are trademarks of Apple Inc.
"""


def resolve(modelo_id: str, macos: str) -> tuple:
    """
    Busca el modelo y la versión en la base de datos y devuelve
    (modelo, versión de macOS, entrada de esa versión para ese modelo).
    La entrada dice qué OCLP usar y si hace falta Ethernet.
    """
    modelo = models.get(modelo_id)
    if modelo is None:
        raise EngineError("MODELO_DESCONOCIDO", t("e_modelo_desconocido", id=modelo_id))
    try:
        version = versions.get(macos)
    except KeyError as e:
        raise EngineError("VERSION_DESCONOCIDA", str(e))
    entrada = models.version_entry(modelo, version.clave)
    if entrada is None:
        raise EngineError("VERSION_NO_SOPORTADA",
                          t("e_version_no_soportada", nombre=version.nombre, modelo=modelo['id']))
    return modelo, version, entrada


def ethernet_warning(modelo: dict, version, entrada: dict) -> str:
    """Texto del aviso de Ethernet, o "" si no hace falta."""
    if entrada["necesita_ethernet"] == "no":
        return ""
    texto = t("a_eth_si" if entrada["necesita_ethernet"] == "si" else "a_eth_verificar")
    motivo = entrada.get("motivo_ethernet_en") if language() == "en" else entrada["motivo_ethernet"]
    texto += t("a_eth_texto", nombre=version.nombre, modelo=modelo["id"], motivo=motivo or entrada["motivo_ethernet"])
    if not modelo["puerto_ethernet"]:
        texto += t("a_eth_adaptador")
    return texto


def run(req: Request) -> dict:
    p = Progress()
    simular = req.simular

    # ---------------------------------------------------------------- 1
    p("comprobar", 0, t("p_comprobar"))
    modelo, version, entrada = resolve(req.modelo, req.macos)
    req.modelo = modelo["id"]   # escritura oficial, p. ej. "imac14,4" -> "iMac14,4"
    oclp_tag = entrada["oclp"]
    oclp_dir = req.vendor / f"oclp-{oclp_tag}"
    if req.modelo not in oclp_efi.supported_models(oclp_dir):
        raise EngineError("MODELO_NO_SOPORTADO", t("e_modelo_no_soportado", tag=oclp_tag, modelo=req.modelo))
    if entrada["beta"]:
        aviso(t("a_beta", nombre=version.nombre, tag=oclp_tag))
    if entrada["nativo"]:
        aviso(t("a_nativo", modelo=modelo['id'], nombre=version.nombre))
    texto_eth = ethernet_warning(modelo, version, entrada)
    if texto_eth:
        emit("aviso_ethernet", nivel=entrada["necesita_ethernet"], mensaje=texto_eth)

    disco = None
    if req.disco is not None:
        disco = usb.find_and_check(req.disco, req.confirmar_id, req.permitir_virtual)
        log(t("l_pendrive", numero=disco['Number'], nombre=disco['FriendlyName'], gb=disco['Size'] / 1e9))
    elif not simular:
        raise EngineError("FALTA_DISCO", t("e_falta_disco"))
    if not simular and not usb.is_admin():
        raise EngineError("SIN_ADMIN", t("e_sin_admin"))

    trabajo = req.trabajo or Path(tempfile.gettempdir()) / "ResurgeBoot"
    trabajo.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- 2
    p("consultar", 0, t("p_consultar"))
    rec_info = recovery.get_info(req.vendor / "macrecovery", version)
    pkg_info = oclp_pkg.get_info(oclp_tag)
    log(t("l_recovery", producto=rec_info['producto'], mb=rec_info['dmg_size'] / 2**20))
    log(t("l_pkg", version=pkg_info['version'], mb=pkg_info['size'] / 2**20))
    necesario = max(rec_info["dmg_size"], 0) + pkg_info["size"] + 100 * 2**20  # +100 MB: EFI y margen
    # Partición EFI: recuperación + EFI. Partición de datos: OCLP + instrucciones.
    necesario_efi = max(rec_info["dmg_size"], 0) + 100 * 2**20
    necesario_datos = pkg_info["size"] + 10 * 2**20
    if necesario_efi > usb.EFI_PARTITION_MB * 2**20:
        raise EngineError("INTERNO", t("e_recovery_grande", mb=necesario_efi / 2**20))
    if disco is not None:
        _efi_mb, datos_mb = usb.layout_mb(disco["Size"])
        if datos_mb * 2**20 < necesario_datos:
            minimo = usb.EFI_PARTITION_MB * 2**20 + necesario_datos + 16 * 2**20
            raise EngineError("PENDRIVE_PEQUENO",
                              t("e_pendrive_pequeno", necesario=minimo / 1e9, tiene=disco["Size"] / 1e9))
    p("consultar", 1, t("p_consultado"))

    # ---------------------------------------------------------------- 3
    p("efi", 0, t("p_efi", modelo=req.modelo))
    usb_root = oclp_efi.build_efi(oclp_dir, req.modelo, trabajo / "efi")
    resumen_efi = oclp_efi.describe_config(usb_root)
    log(t("l_resumen_efi", json=json.dumps(resumen_efi, ensure_ascii=False)))
    p("efi", 1, t("p_efi_ok"))

    # Lo que se copiará: (origen, destino relativo en el pendrive)
    descargas = trabajo / "descargas" / version.clave
    readme = trabajo / "LEEME-ResurgeBoot.txt"
    readme.write_text(_readme_text(version, req.modelo, pkg_info["version"]), encoding="utf-8-sig")

    if simular:
        _simulate_rest(p, req, disco, usb_root, rec_info, pkg_info, necesario)
        return {"simulacion": True, "efi": resumen_efi, "necesario_bytes": necesario}

    # ---------------------------------------------------------------- 4
    rec_dir = recovery.download(req.vendor / "macrecovery", version, descargas,
                                lambda f, det: p("recovery", f, t("p_recovery", nombre=version.nombre, detalle=det)))
    # ---------------------------------------------------------------- 5
    pkg_path = oclp_pkg.download(oclp_tag, descargas,
                                 lambda f, det: p("pkg", f, t("p_pkg", detalle=det)))

    # ---------------------------------------------------------------- 6
    # Última comprobación justo antes de borrar: ¿sigue siendo el mismo pendrive?
    disco = usb.find_and_check(req.disco, req.confirmar_id, req.permitir_virtual)
    p("formatear", 0, t("p_formatear", nombre=disco['FriendlyName']))
    efi_mb, datos_mb = usb.layout_mb(disco["Size"])
    partes = usb.format_drive(disco["Number"], efi_mb, datos_mb, disco["UniqueId"])
    destino = Path(f"{partes['efi'][1]}:\\")        # OpenCore + recuperación
    destino_datos = Path(f"{partes['datos'][1]}:\\")  # OCLP + instrucciones (visible en macOS)
    p("formatear", 1, t("p_formateado"))

    # ---------------------------------------------------------------- 7
    total = usb.tree_size(usb_root) + usb.tree_size(rec_dir) + pkg_path.stat().st_size + 2 * readme.stat().st_size
    copiado = [0]

    def on_bytes(n):
        copiado[0] += n
        p("copiar", copiado[0] / total,
          t("p_copiar", hecho=f"{copiado[0] / 2**20:.0f}", total=f"{total / 2**20:.0f}"))

    usb.copy_tree_with_progress(usb_root, destino, on_bytes)
    usb.copy_tree_with_progress(rec_dir, destino / "com.apple.recovery.boot", on_bytes)
    usb.copy_file_with_progress(pkg_path, destino_datos / pkg_path.name, on_bytes)
    usb.copy_file_with_progress(readme, destino_datos / readme.name, on_bytes)
    usb.copy_file_with_progress(readme, destino / readme.name, on_bytes)   # copia también junto a OpenCore

    # ---------------------------------------------------------------- 8
    p("finalizar", 0, t("p_finalizar"))
    usb.finish_drive(disco["Number"], partes)
    p("finalizar", 1, t("p_listo"))
    return {"simulacion": False, "efi": resumen_efi}


def _simulate_rest(p, req, disco, usb_root, rec_info, pkg_info, necesario):
    """Explica, sin hacerlo, todo lo que haría la ejecución real."""
    p("recovery", 0, t("p_sim_recovery"))
    log(t("l_sim_dmg", url=rec_info['dmg_url'], mb=rec_info['dmg_size'] / 2**20))
    p("pkg", 0, t("p_sim_pkg"))
    log(t("l_sim_pkg", url=pkg_info['url'], mb=pkg_info['size'] / 2**20, sha=pkg_info['sha256']))

    p("formatear", 0, t("p_sim_formatear"))
    if disco is None:
        aviso(t("a_sim_sin_disco"))
    else:
        efi_mb, datos_mb = usb.layout_mb(disco["Size"])
        log(t("l_sim_borrar", numero=disco['Number'], nombre=disco['FriendlyName'], gb=disco['Size'] / 1e9))
        log(t("l_sim_particiones", efi=efi_mb / 1024, efi_label=usb.EFI_LABEL,
              datos=datos_mb / 1024, datos_label=usb.DATA_LABEL))
        log(t("l_sim_ps"))
        for linea in usb.ps_prepare_script(disco["Number"], efi_mb, datos_mb, disco["UniqueId"]).strip().splitlines():
            log(f"[SIMULACIÓN]   {linea}")
        log(t("l_sim_espera", segundos=usb.VOLUME_WAIT_S))
        log(t("l_sim_fmt"))
        for linea in (usb.ps_format_script(disco["Number"], "P", usb.EFI_LABEL)
                      + usb.ps_format_script(disco["Number"], "Q", usb.DATA_LABEL)
                      + usb.ps_assign_letter_script(disco["Number"], "P", "X")
                      + usb.ps_assign_letter_script(disco["Number"], "Q", "Y")).splitlines():
            if linea.strip() and "ErrorActionPreference" not in linea and "RESURGEBOOT_" not in linea:
                log(f"[SIMULACIÓN]   {linea}")
    p("copiar", 0, t("p_sim_copiar"))
    for f in sorted(usb_root.rglob("*")):
        if f.is_file():
            log(t("l_sim_copiaria", ruta=f.relative_to(usb_root)))
    log(t("l_sim_copiaria_dmg"))
    log(t("l_sim_copiaria_pkg"))
    p("finalizar", 0, t("p_sim_finalizar"))
    if disco is not None:
        for linea in (usb.diskpart_finish_script(disco["Number"], "Q", "Y")
                      + usb.diskpart_finish_script(disco["Number"], "P", "X")).splitlines():
            if linea:
                log(f"[SIMULACIÓN]   {linea}")
        log(t("l_sim_esp"))
        for linea in usb.diskpart_esp_script(disco["Number"], "P").splitlines():
            if linea:
                log(f"[SIMULACIÓN]   {linea}")
    log(t("l_sim_espacio", gb=necesario / 1e9))
    p("finalizar", 1, t("p_sim_fin"))
