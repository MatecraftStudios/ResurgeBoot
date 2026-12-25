"""
recovery.py - Descarga la imagen de recuperación de macOS desde Apple.

Reutiliza macrecovery.py de OpenCorePkg (Acidanthera, licencia BSD-3):
  - get_session() y get_image_info() piden a osrecovery.apple.com la dirección
    de la imagen para un "board-id" concreto (lo mismo que hace un Mac real al
    arrancar la recuperación por internet).
  - verify_chunklist() comprueba la descarga con los hashes SHA-256 firmados
    por Apple (.chunklist).

Lo único que cambiamos es el bucle de descarga: el original dibuja una barra
de progreso en la consola, y nosotros necesitamos enviar mensajes de progreso
JSON a la interfaz. Las cabeceras HTTP son las mismas que usa macrecovery.

Resultado: carpeta com.apple.recovery.boot/ con BaseSystem.dmg y
BaseSystem.chunklist, que OpenCore muestra en su menú como recuperación.
"""

import argparse
import hashlib
import importlib.util
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from .protocol import EngineError, LogWriter, log
from .i18n import t
from .versions import MacOSVersion


def _load_macrecovery(macrecovery_dir: Path):
    """Importa macrecovery.py desde engine/vendor/macrecovery."""
    path = macrecovery_dir / "macrecovery.py"
    if not path.exists():
        raise EngineError("FALTA_MACRECOVERY", t("e_falta_macrecovery", ruta=path))
    spec = importlib.util.spec_from_file_location("macrecovery", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def get_info(macrecovery_dir: Path, version: MacOSVersion) -> dict:
    """
    Pregunta a Apple qué imagen corresponde a esa versión (sin descargarla).
    Devuelve el producto, las URLs y los tamaños.
    """
    mr = _load_macrecovery(macrecovery_dir)
    # macrecovery imprime cosas con print(); las convertimos en mensajes "log".
    old_stdout = sys.stdout
    sys.stdout = LogWriter("[macrecovery] ")
    try:
        session = mr.get_session(argparse.Namespace(verbose=False))
        info = mr.get_image_info(session, bid=version.board_id, mlb=version.mlb,
                                 diag=False, os_type=version.os_type)
    except Exception as e:  # sin red, DNS, Apple caído...
        raise EngineError("SIN_RED", t("e_red_apple", detalle=e))
    finally:
        sys.stdout = old_stdout

    return {
        "producto": info[mr.INFO_PRODUCT],
        "dmg_url": info[mr.INFO_IMAGE_LINK],
        "dmg_token": info[mr.INFO_IMAGE_SESS],
        "chunklist_url": info[mr.INFO_SIGN_LINK],
        "chunklist_token": info[mr.INFO_SIGN_SESS],
        "dmg_size": _content_length(mr, info[mr.INFO_IMAGE_LINK], info[mr.INFO_IMAGE_SESS]),
    }


def _headers(url: str, token: str) -> dict:
    """Mismas cabeceras que macrecovery.save_image()."""
    return {
        "Host": urlparse(url).hostname,
        "Connection": "close",
        "User-Agent": "InternetRecovery/1.0",
        "Cookie": "=".join(["AssetToken", token]),
    }


def _content_length(mr, url: str, token: str) -> int:
    """Tamaño del archivo sin descargarlo (petición HEAD)."""
    from urllib.request import Request, urlopen
    try:
        req = Request(url, headers=_headers(url, token), method="HEAD")
        with urlopen(req, timeout=30) as r:
            return int(r.headers.get("Content-Length", "-1"))
    except Exception:
        return -1


def _download(url: str, token: str, dest: Path, on_progress) -> None:
    """Descarga 'url' a 'dest' avisando del progreso (bytes hechos, total)."""
    from urllib.request import Request, urlopen
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = Request(url, headers=_headers(url, token))
    try:
        with urlopen(req, timeout=60) as resp, open(tmp, "wb") as fh:
            total = int(resp.headers.get("Content-Length", "-1"))
            done = 0
            while True:
                chunk = resp.read(1 << 20)  # 1 MiB
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                on_progress(done, total)
    except Exception as e:
        raise EngineError("DESCARGA_FALLIDA", t("e_descarga", url=url, detalle=e))
    os.replace(tmp, dest)


def download(macrecovery_dir: Path, version: MacOSVersion, out_dir: Path, on_progress) -> Path:
    """
    Descarga y verifica BaseSystem.dmg + BaseSystem.chunklist en
    out_dir/com.apple.recovery.boot. Devuelve esa carpeta.
    on_progress(fraccion 0..1, texto)
    """
    mr = _load_macrecovery(macrecovery_dir)
    info = get_info(macrecovery_dir, version)
    log(t("l_imagen", producto=info['producto'], nombre=version.nombre))

    folder = out_dir / "com.apple.recovery.boot"
    folder.mkdir(parents=True, exist_ok=True)
    # Nombres "BaseSystem.*": son los que usa la guía de Dortania y OpenCore los reconoce.
    cnk = folder / "BaseSystem.chunklist"
    dmg = folder / "BaseSystem.dmg"

    _download(info["chunklist_url"], info["chunklist_token"], cnk, lambda d, t: None)

    def prog(done, total):
        if total > 0:
            on_progress(done / total, f"{done / 2**20:.0f} / {total / 2**20:.0f} MB")

    _download(info["dmg_url"], info["dmg_token"], dmg, prog)

    # Verificación con los hashes firmados por Apple (código de macrecovery).
    on_progress(1.0, t("p_verificando"))
    try:
        with open(dmg, "rb") as f:
            for size, expected in mr.verify_chunklist(str(cnk)):
                data = f.read(size)
                if len(data) != size or hashlib.sha256(data).digest() != expected:
                    raise EngineError("IMAGEN_CORRUPTA", t("e_imagen_firma"))
            if f.read(1) != b"":
                raise EngineError("IMAGEN_CORRUPTA", t("e_imagen_grande"))
    except EngineError:
        raise
    except Exception as e:
        raise EngineError("IMAGEN_CORRUPTA", t("e_imagen_verificar", detalle=e))
    log(t("l_imagen_ok"))
    return folder
