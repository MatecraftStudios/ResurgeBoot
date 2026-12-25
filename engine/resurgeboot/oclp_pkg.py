"""
oclp_pkg.py - Descarga el instalador de OpenCore Legacy Patcher (.pkg).

Se descarga de las "releases" oficiales de GitHub de Dortania, usando SIEMPRE
la misma versión con la que se construyó el EFI (ver versions.py).

Qué paquete y por qué (verificado en el código fuente de OCLP,
ci_tooling/build_modules/package.py y package_scripts.py):

  - OpenCore-Patcher.pkg  <- ESTE es el que copiamos.
      Instala la app en /Library/Application Support/Dortania/ (con un alias
      en /Applications) y su herramienta auxiliar. NO hace nada más.

  - AutoPkg-Assets.pkg    <- NO lo usamos.
      Pensado para meterse DENTRO del instalador de macOS. Su script
      "postinstall" lanza el parcheo de raíz (--patch_sys_vol) y REINICIA el Mac
      en cuanto se instala. Con el método de recuperación online no podemos
      modificar el instalador (se descarga desde la recuperación), y ejecutar ese
      paquete a mano reiniciaría el Mac sin avisar.

La integridad se comprueba con el SHA-256 que GitHub publica para cada archivo
(campo "digest" de la API de releases).
"""

import hashlib
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from .protocol import EngineError, log
from .i18n import t

API = "https://api.github.com/repos/dortania/OpenCore-Legacy-Patcher/releases/tags/{tag}"
ASSET_NAME = "OpenCore-Patcher.pkg"
UA = {"User-Agent": "ResurgeBoot", "Accept": "application/vnd.github+json"}


def get_info(tag: str) -> dict:
    """Busca el .pkg en la release 'tag'. Devuelve url, tamaño y sha256."""
    try:
        with urlopen(Request(API.format(tag=tag), headers=UA), timeout=30) as r:
            release = json.load(r)
    except Exception as e:
        raise EngineError("SIN_RED", t("e_red_github", tag=tag, detalle=e))
    for asset in release.get("assets", []):
        if asset["name"] == ASSET_NAME:
            digest = asset.get("digest") or ""
            return {
                "version": tag,
                "prerelease": bool(release.get("prerelease")),
                "url": asset["browser_download_url"],
                "size": int(asset["size"]),
                "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else None,
            }
    raise EngineError("PKG_NO_ENCONTRADO", t("e_pkg_no_encontrado", tag=tag, nombre=ASSET_NAME))


def download(tag: str, out_dir: Path, on_progress) -> Path:
    """Descarga el .pkg a out_dir y comprueba tamaño y SHA-256."""
    info = get_info(tag)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / ASSET_NAME
    tmp = dest.with_suffix(".pkg.part")
    sha = hashlib.sha256()
    done = 0
    try:
        with urlopen(Request(info["url"], headers={"User-Agent": "ResurgeBoot"}), timeout=60) as resp, open(tmp, "wb") as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                on_progress(done / info["size"], f"{done / 2**20:.0f} / {info['size'] / 2**20:.0f} MB")
    except Exception as e:
        raise EngineError("DESCARGA_FALLIDA", t("e_descarga", url=info['url'], detalle=e))

    if done != info["size"]:
        raise EngineError("DESCARGA_INCOMPLETA", t("e_descarga_incompleta", hecho=done, total=info['size']))
    if info["sha256"] and sha.hexdigest() != info["sha256"]:
        raise EngineError("PKG_CORRUPTO", t("e_pkg_corrupto"))
    os.replace(tmp, dest)
    log(t("l_pkg_ok", nombre=ASSET_NAME, tag=tag))
    return dest
