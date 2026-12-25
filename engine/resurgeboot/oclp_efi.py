"""
oclp_efi.py - Construye la carpeta EFI de OpenCore usando el código de OCLP.

Idea general
------------
OpenCore Legacy Patcher (OCLP) es un programa de macOS escrito en Python. Su
parte que "arma" el EFI (carpeta opencore_legacy_patcher/efi_builder) es casi
todo Python puro: copia kexts y drivers desde la carpeta "payloads" y edita un
config.plist. Lo que NO funciona en Windows son unas pocas piezas que hablan con
macOS (leer el hardware del Mac, leer SIP, etc.).

Como nosotros construimos el EFI para OTRO Mac (no para el PC donde corre
ResurgeBoot), OCLP ya tiene un modo para eso: el "modelo personalizado"
(custom_model). En ese modo OCLP no necesita leer el hardware real. Lo mismo
hace la app oficial cuando en Ajustes eliges otro modelo
(wx_gui/gui_settings.py -> on_model_choice -> GenerateDefaults(modelo, False)).

Así que aquí:
  1. Instalamos "módulos sustitutos" (shims) para las librerías exclusivas de
     macOS, para que los "import" de OCLP no fallen. Si algún código intentara
     usarlas de verdad, el sustituto lanza un error claro (nunca inventa datos).
  2. Cargamos el código de OCLP de la versión elegida (engine/vendor/oclp-X).
  3. Llamamos exactamente a las mismas funciones que la app oficial:
     defaults.GenerateDefaults(modelo, False, ...) y build.BuildOpenCore(...).

Cambios que hacemos sobre el resultado de OCLP (y por qué):
  - Vault desactivado (ya es el valor por defecto en OCLP): firmar el EFI
    necesita herramientas de macOS.
  - Opción de OCLP set_vmm_cpuid = True (marca "VMM" en el procesador): sin
    ella, "Reinstalar macOS" no deja descargar macOS en Macs no compatibles.
    Los instaladores de Apple comprueban esa marca antes que la lista de
    modelos (script "installation-check" de su archivo .dist).
  - Misc > Boot > HideAuxiliary = False: OpenCore considera "auxiliar" la
    entrada de recuperación (com.apple.recovery.boot) y la ocultaría; habría que
    pulsar Espacio en el menú para verla. La dejamos visible SOLO en el EFI del
    pendrive. Cuando el usuario instale OpenCore en el disco interno desde la
    app de OCLP, esa app genera su propio config sin este cambio.
"""

import importlib
import logging
import plistlib
import shutil
import sys
import types
from pathlib import Path

from .protocol import EngineError, LogWriter, log
from .i18n import t


# --------------------------------------------------------------------------
# 1. Módulos sustitutos para librerías que solo existen en macOS
# --------------------------------------------------------------------------

class _MacOnly(types.ModuleType):
    """
    Módulo falso: se puede importar, pero cualquier uso real da un error claro.
    Así, si OCLP intentara leer hardware de macOS, lo sabremos en vez de
    obtener datos inventados.
    """

    def __getattr__(self, nombre):
        if nombre.startswith("__"):
            raise AttributeError(nombre)
        raise EngineError("OCLP_MACOS_ONLY", t("e_macos_only", nombre=f"{self.__name__}.{nombre}"))


def _install_shims() -> None:
    # PyObjC (puente Python <-> macOS) y py_sip_xnu (lee SIP del kernel de macOS)
    for nombre in ["objc", "CoreFoundation", "Foundation", "PyObjCTools",
                   "PyObjCTools.Conversion", "py_sip_xnu"]:
        sys.modules.setdefault(nombre, _MacOnly(nombre))

    # os_data.py hace "from curses.ascii import isdigit". En Windows, el paquete
    # 'curses' no se puede importar. Solo necesita esa función, que es trivial.
    try:
        import curses.ascii  # noqa: F401
    except ImportError:
        curses = types.ModuleType("curses")
        ascii_mod = types.ModuleType("curses.ascii")
        ascii_mod.isdigit = lambda c: (c if isinstance(c, int) else ord(c)) in range(48, 58)
        curses.ascii = ascii_mod
        sys.modules["curses"] = curses
        sys.modules["curses.ascii"] = ascii_mod


class _SubprocessSoloDefaults:
    """Sustituto de 'subprocess' para defaults.py de OCLP (ver _load_oclp)."""
    import subprocess as _real
    PIPE = _real.PIPE
    STDOUT = _real.STDOUT
    CompletedProcess = _real.CompletedProcess

    def run(self, args, *a, **kw):
        if args and str(args[0]) == "/usr/bin/defaults":
            log(t("l_ignorado", orden=' '.join(map(str, args))))
            return self._real.CompletedProcess(args, 0, stdout=b"", stderr=b"")
        raise EngineError("OCLP_MACOS_ONLY", t("e_macos_programa", orden=args))


def _load_oclp(oclp_dir: Path):
    """
    Importa el paquete 'opencore_legacy_patcher' desde la carpeta indicada.
    Solo puede cargarse UNA versión de OCLP por proceso (es como funciona Python),
    por eso cada ejecución del motor construye un solo EFI.
    """
    if not (oclp_dir / "opencore_legacy_patcher").exists():
        raise EngineError("FALTA_OCLP", t("e_falta_oclp", ruta=oclp_dir))

    ya_cargado = sys.modules.get("opencore_legacy_patcher")
    if ya_cargado is not None:
        if Path(ya_cargado.__file__).resolve().parent.parent != oclp_dir.resolve():
            raise EngineError("OCLP_DOBLE", t("e_oclp_doble"))
    else:
        _install_shims()
        # El __init__.py del paquete de OCLP arranca su interfaz gráfica (wxPython),
        # que no necesitamos. Registramos el paquete "a mano", sin ejecutar ese
        # archivo, para poder importar solo los submódulos del constructor de EFI.
        paquete = types.ModuleType("opencore_legacy_patcher")
        paquete.__path__ = [str(oclp_dir / "opencore_legacy_patcher")]
        paquete.__file__ = str(oclp_dir / "opencore_legacy_patcher" / "__init__.py")
        sys.modules["opencore_legacy_patcher"] = paquete
        # La "detección de hardware" de OCLP importa ioreg (PyObjC). La
        # sustituimos por un módulo falso ANTES de que nadie la importe.
        sys.modules["opencore_legacy_patcher.detections.ioreg"] = _MacOnly(
            "opencore_legacy_patcher.detections.ioreg")

    mods = types.SimpleNamespace()
    mods.constants = importlib.import_module("opencore_legacy_patcher.constants")
    mods.device_probe = importlib.import_module("opencore_legacy_patcher.detections.device_probe")
    mods.defaults = importlib.import_module("opencore_legacy_patcher.support.defaults")
    mods.global_settings = importlib.import_module("opencore_legacy_patcher.support.global_settings")
    mods.build = importlib.import_module("opencore_legacy_patcher.efi_builder.build")
    mods.model_array = importlib.import_module("opencore_legacy_patcher.datasets.model_array")
    mods.smbios_data = importlib.import_module("opencore_legacy_patcher.datasets.smbios_data")

    # OCLP 2.5.1, en support/defaults.py (_gpu_probe), para Macs sin Metal ejecuta
    # "/usr/bin/defaults write -globalDomain Moraea_BlurBeta ..." para activar un
    # efecto visual EN EL MAC DONDE CORRE OCLP. No afecta al EFI y en Windows no
    # existe (OCLP 3.0.0 ya lo eliminó). Solo esa orden se ignora; cualquier otro
    # programa externo que OCLP intente ejecutar aquí provoca un error claro.
    mods.defaults.subprocess = _SubprocessSoloDefaults()

    # build.py llama a utilities.cls(), que lee los argumentos de la línea de
    # comandos (los nuestros, no los de OCLP) y borra la pantalla. Lo apagamos
    # con la función que OCLP trae para eso.
    importlib.import_module("opencore_legacy_patcher.support.utilities").disable_cls()

    # OCLP guarda ajustes del usuario en /Users/Shared/... (ruta de macOS).
    # Para construir para otro Mac no queremos leer ni escribir ajustes:
    # siempre "no hay ajuste guardado" = valores por defecto de OCLP.
    gs = mods.global_settings.GlobalEnviromentSettings

    def _init_sin_archivo(self):
        # El constructor original crea el archivo de ajustes en /Users/Shared.
        self.file_name = ".com.dortania.opencore-legacy-patcher.plist"
        self.global_settings_folder = ""
        self.global_settings_plist = ""

    gs.__init__ = _init_sin_archivo
    gs.read_property = lambda self, name: None
    gs.write_property = lambda self, name, value: None
    gs.delete_property = lambda self, name: None
    return mods


# --------------------------------------------------------------------------
# 2. Construcción del EFI
# --------------------------------------------------------------------------

def supported_models(oclp_dir: Path) -> list:
    """Lista de identificadores que esa versión de OCLP sabe parchear."""
    mods = _load_oclp(oclp_dir)
    return list(mods.model_array.SupportedSMBIOS)


def build_efi(oclp_dir: Path, model: str, work_dir: Path) -> Path:
    """
    Construye el EFI de OpenCore para 'model' (por ejemplo "iMac14,4").

    work_dir: carpeta temporal donde OCLP trabaja (se crea "Build-Folder" dentro).
    Devuelve la ruta de la carpeta "EFI" lista para copiar a la raíz del pendrive.
    """
    mods = _load_oclp(oclp_dir)

    if model not in mods.model_array.SupportedSMBIOS:
        raise EngineError("MODELO_NO_SOPORTADO",
                          t("e_modelo_no_soportado", tag=oclp_dir.name.replace("oclp-", ""), modelo=model))

    work_dir.mkdir(parents=True, exist_ok=True)

    # Redirigimos el registro (logging) de OCLP a mensajes "log" del protocolo.
    root_logger = logging.getLogger()
    handler = logging.StreamHandler(LogWriter(prefijo="[OCLP] "))
    handler.setFormatter(logging.Formatter("%(message)s"))
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)

    try:
        c = mods.constants.Constants()

        # Ordenador "vacío": no describimos el PC con Windows, porque el EFI es
        # para otro Mac. OCLP usa los datos de su base de datos para 'model'.
        c.computer = mods.device_probe.Computer()

        # Rutas: OCLP calcula todo a partir de current_path y payload_path.
        c.current_path = work_dir
        c.payload_path = oclp_dir / "payloads"

        # Mismo flujo que la app oficial al elegir "otro modelo" en Ajustes.
        c.custom_model = model
        mods.defaults.GenerateDefaults(model, False, c)

        # Firmar (Vault) requiere herramientas de macOS. OCLP lo trae apagado
        # por defecto; lo forzamos por seguridad.
        c.vault = False

        # Marca "VMM" (máquina virtual) en el procesador, SOLO para el pendrive.
        # Los instaladores de Apple (Big Sur a Tahoe) aceptan cualquier Mac si el
        # procesador tiene esa marca; si no, exigen que el modelo esté en su
        # lista. Sin ella, "Reinstalar macOS" falla en Macs no compatibles con
        # "No product found" (comprobado en un iMac14,4 con Ventura).
        # Es una opción de OCLP: constants.set_vmm_cpuid -> efi_builder/firmware.py
        # escribe Kernel > Emulate > Cpuid1Data/Cpuid1Mask. La app de OCLP en el
        # Mac genera su propio EFI sin ella.
        c.set_vmm_cpuid = True

        # Si quedó una construcción anterior, se borra para empezar limpio.
        build_folder = Path(c.build_path)
        if build_folder.exists():
            shutil.rmtree(build_folder)

        mods.build.BuildOpenCore(model, c)

        release = Path(c.opencore_release_folder)
        config_path = release / "EFI" / "OC" / "config.plist"
        if not config_path.exists():
            raise EngineError("EFI_INCOMPLETO", t("e_sin_config"))

        _adjust_for_usb(config_path)
        staging = work_dir / "usb_root"
        _make_usb_layout(release, staging, boot_efi=bool(c.boot_efi),
                         icon=Path(c.icon_path_external))
        _check_layout(staging, boot_efi=bool(c.boot_efi))
        validate_with_ocvalidate(oclp_dir, staging)
        log(t("l_efi_ok", ruta=staging))
        return staging
    finally:
        root_logger.removeHandler(handler)


def _make_usb_layout(release: Path, staging: Path, boot_efi: bool, icon: Path) -> None:
    """
    Prepara una carpeta con lo que irá en la raíz de la partición del pendrive.
    Copia EXACTAMENTE lo mismo que copia OCLP al instalar OpenCore en un disco
    (opencore_legacy_patcher/support/install.py -> install_opencore):
      - EFI/OC
      - System/  (contiene System/Library/CoreServices/boot.efi, el arranque
                  de OpenCore que el firmware del Mac muestra como "EFI Boot")
      - boot.efi en la raíz, si existe
      - si OCLP pide "boot_efi", se usa EFI/BOOT/BOOTx64.efi en vez de System/
      - el icono de unidad externa (.VolumeIcon.icns)
    """
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "EFI").mkdir(parents=True)
    shutil.copytree(release / "EFI" / "OC", staging / "EFI" / "OC")
    shutil.copytree(release / "System", staging / "System")
    if (release / "boot.efi").exists():
        shutil.copy2(release / "boot.efi", staging / "boot.efi")
    if boot_efi:
        (staging / "EFI" / "BOOT").mkdir()
        shutil.move(str(staging / "System/Library/CoreServices/boot.efi"),
                    str(staging / "EFI/BOOT/BOOTx64.efi"))
        shutil.rmtree(staging / "System")
    if icon.exists():
        shutil.copy2(icon, staging / ".VolumeIcon.icns")


def _adjust_for_usb(config_path: Path) -> None:
    """Único cambio sobre el config de OCLP: mostrar la entrada de recuperación."""
    with open(config_path, "rb") as f:
        config = plistlib.load(f)
    config["Misc"]["Boot"]["HideAuxiliary"] = False
    config.setdefault("#Revision", {})["ResurgeBoot"] = (
        "HideAuxiliary=False para mostrar com.apple.recovery.boot en el selector")
    with open(config_path, "wb") as f:
        plistlib.dump(config, f, sort_keys=True)


def validate_with_ocvalidate(oclp_dir: Path, usb_root: Path) -> None:
    """
    Pasa el config.plist por ocvalidate.exe (validador oficial de OpenCore, de la
    misma versión de OpenCore que usa OCLP). Si encuentra problemas, se detiene.

    Única excepción conocida y aceptada: OCLP añade A PROPÓSITO
    "\\EFI\\Microsoft\\Boot\\bootmgfw.efi" en Misc > BlessOverride (ver
    efi_builder/build.py, comentario "Work-around ocvalidate"), y ocvalidate lo
    marca como "redundant". Es intencionado y no impide arrancar.
    """
    import subprocess
    exe = oclp_dir / "ocvalidate" / "ocvalidate.exe"
    if not exe.exists():
        raise EngineError("FALTA_OCVALIDATE", t("e_falta_ocvalidate", ruta=exe))
    config = usb_root / "EFI" / "OC" / "config.plist"
    res = subprocess.run([str(exe), str(config)], capture_output=True, text=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    salida = (res.stdout or "") + (res.stderr or "")
    # Cada problema es una línea propia. Ignoramos la cabecera "NOTE: ...", los
    # totales "CheckX returns N error!" y la línea final "Completed validating...".
    problemas = [l.strip() for l in salida.splitlines()
                 if l.strip() and not l.startswith("NOTE:") and " returns " not in l
                 and not l.startswith("Completed validating")]
    aceptado = "Misc->BlessOverride: \\EFI\\Microsoft\\Boot\\bootmgfw.efi is redundant!"
    reales = [p for p in problemas if p != aceptado]
    if reales:
        raise EngineError("EFI_INVALIDO", t("e_efi_invalido", lista="\n".join(reales)))
    log(t("l_ocvalidate_ok"))


def _check_layout(staging: Path, boot_efi: bool) -> None:
    """Comprobación mínima de que el Mac podrá arrancar el pendrive."""
    # El cargador de OpenCore puede estar en uno de estos sitios, según el modelo:
    #  - System/Library/CoreServices/boot.efi  (lo normal en OCLP)
    #  - EFI/BOOT/BOOTx64.efi                  (si OCLP activa "boot_efi")
    #  - .diagnostics/.../Product.efi + /boot.efi  (iMac 4K/5K: OCLP lo disfraza de
    #    diagnóstico de Apple para no perder la pantalla 5K, ver efi_builder/firmware.py)
    cargadores = [
        ["EFI/BOOT/BOOTx64.efi"] if boot_efi else ["System/Library/CoreServices/boot.efi"],
        ["System/Library/CoreServices/.diagnostics/Drivers/HardwareDrivers/Product.efi", "boot.efi"],
    ]
    if not any(all((staging / r).exists() for r in grupo) for grupo in cargadores):
        raise EngineError("EFI_INCOMPLETO", t("e_sin_cargador"))
    for rel in ["EFI/OC/OpenCore.efi", "EFI/OC/config.plist"]:
        if not (staging / rel).exists():
            raise EngineError("EFI_INCOMPLETO", t("e_falta_en_efi", ruta=rel))


def describe_config(usb_root: Path) -> dict:
    """Resumen legible del config generado (para registros y pruebas)."""
    with open(usb_root / "EFI" / "OC" / "config.plist", "rb") as f:
        config = plistlib.load(f)
    pi = config.get("PlatformInfo", {}).get("Generic", {})
    return {
        "oclp_version": config["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"].get("OCLP-Version"),
        "oclp_model": config["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"].get("OCLP-Model"),
        "build_type": config.get("#Revision", {}).get("Build-Type"),
        "kexts": [k["BundlePath"] for k in config["Kernel"]["Add"]],
        "drivers": [d["Path"] for d in config["UEFI"]["Drivers"]],
        "boot_args": config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"].get("boot-args"),
        "secure_boot_model": config["Misc"]["Security"].get("SecureBootModel"),
        "spoofed_model": pi.get("SystemProductName"),
        # True si el procesador lleva la marca "VMM" (bit 31 de ECX en CPUID 1).
        "vmm_cpuid": bool(len(config["Kernel"]["Emulate"].get("Cpuid1Data", b"")) == 16
                          and config["Kernel"]["Emulate"]["Cpuid1Data"][11] & 0x80
                          and config["Kernel"]["Emulate"]["Cpuid1Mask"][11] & 0x80),
    }
