"""
fetch_vendor.py - Descarga el código de terceros que ResurgeBoot reutiliza.

ResurgeBoot no copia a mano el código de Dortania/Acidanthera: este script lo baja
de GitHub, fijado a versiones exactas (etiquetas o commits), para que cualquiera
pueda comprobar qué se está usando. Se ejecuta una sola vez antes de compilar:

    python engine/tools/fetch_vendor.py

Resultado (carpeta engine/vendor/):
    macrecovery/        -> macrecovery.py + boards.json + LICENSE (OpenCorePkg, BSD-3)
    oclp-2.5.1/         -> OpenCore Legacy Patcher 2.5.1 (estable)      (BSD-3 style)
    oclp-3.0.0-rc.5/    -> OpenCore Legacy Patcher 3.0.0-rc.5 (beta, Tahoe)

Se descargan ZIPs de "codeload.github.com" en vez de usar git, porque git en
Windows puede cambiar los finales de línea de algunos archivos y los ZIP no.
"""

import io
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

# Carpeta destino: engine/vendor
VENDOR_DIR = Path(__file__).resolve().parent.parent / "vendor"

# Versiones fijadas. Cambiarlas aquí es la única forma de actualizar.
OPENCOREPKG_COMMIT = "f2b0aba812becc2b66659dabead73737230d2e69"  # acidanthera/OpenCorePkg (2026-12-18)
OCLP_TAGS = ["2.5.1", "3.0.0-rc.5"]                               # dortania/OpenCore-Legacy-Patcher


def download_zip(url: str) -> zipfile.ZipFile:
    """Descarga un ZIP completo a memoria y lo devuelve abierto."""
    print(f"Descargando {url} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "ResurgeBoot-build"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    return zipfile.ZipFile(io.BytesIO(data))


def extract_subset(zf: zipfile.ZipFile, keep_prefixes: list, dest: Path) -> None:
    """
    Extrae del ZIP solo las rutas que empiezan por alguno de 'keep_prefixes'
    (relativas a la carpeta raíz del ZIP, que GitHub llama "<repo>-<versión>/").
    """
    root = zf.namelist()[0].split("/")[0] + "/"
    for name in zf.namelist():
        rel = name[len(root):]
        if not rel or name.endswith("/"):
            continue
        if not any(rel.startswith(p) for p in keep_prefixes):
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(name) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)


def fetch_macrecovery() -> None:
    dest = VENDOR_DIR / "macrecovery"
    if dest.exists():
        shutil.rmtree(dest)
    zf = download_zip(f"https://codeload.github.com/acidanthera/OpenCorePkg/zip/{OPENCOREPKG_COMMIT}")
    tmp = VENDOR_DIR / "_tmp_ocpkg"
    extract_subset(zf, ["Utilities/macrecovery/", "LICENSE.txt"], tmp)
    shutil.move(str(tmp / "Utilities" / "macrecovery"), str(dest))
    shutil.move(str(tmp / "LICENSE.txt"), str(dest / "LICENSE.txt"))
    shutil.rmtree(tmp)
    (dest / "SOURCE.txt").write_text(
        f"https://github.com/acidanthera/OpenCorePkg/tree/{OPENCOREPKG_COMMIT}/Utilities/macrecovery\n",
        encoding="utf-8")


def fetch_oclp(tag: str) -> None:
    dest = VENDOR_DIR / f"oclp-{tag}"
    if dest.exists():
        shutil.rmtree(dest)
    zf = download_zip(f"https://codeload.github.com/dortania/OpenCore-Legacy-Patcher/zip/refs/tags/{tag}")
    # Solo necesitamos el paquete Python, los "payloads" (kexts, OpenCore, etc.), la licencia
    # y docs/MODELS.md (tabla oficial de modelos con sus nombres comerciales).
    # La app de macOS (payloads/Tools/OpenCore-Patcher.app) no hace falta.
    extract_subset(zf, ["opencore_legacy_patcher/", "payloads/", "LICENSE.txt", "SOURCE.md",
                        "docs/MODELS.md"], dest)
    app = dest / "payloads" / "Tools" / "OpenCore-Patcher.app"
    if app.exists():
        shutil.rmtree(app)
    (dest / "SOURCE.txt").write_text(
        f"https://github.com/dortania/OpenCore-Legacy-Patcher/tree/{tag}\n", encoding="utf-8")


def fetch_ocvalidate(oclp_tag: str) -> None:
    """
    ocvalidate.exe es el validador oficial de config.plist de OpenCore, y tiene
    versión para Windows. Bajamos el de la MISMA versión de OpenCore que usa cada
    versión de OCLP (constants.py -> opencore_version) y lo dejamos junto a ella.
    """
    import re
    oclp_dir = VENDOR_DIR / f"oclp-{oclp_tag}"
    texto = (oclp_dir / "opencore_legacy_patcher" / "constants.py").read_text(encoding="utf-8")
    oc_version = re.search(r'self\.opencore_version:\s*str\s*=\s*"([^"]+)"', texto).group(1)
    zf = download_zip(f"https://github.com/acidanthera/OpenCorePkg/releases/download/"
                      f"{oc_version}/OpenCore-{oc_version}-RELEASE.zip")
    dest = oclp_dir / "ocvalidate"
    dest.mkdir(exist_ok=True)
    with zf.open("Utilities/ocvalidate/ocvalidate.exe") as src, open(dest / "ocvalidate.exe", "wb") as out:
        shutil.copyfileobj(src, out)
    (dest / "VERSION.txt").write_text(f"OpenCorePkg {oc_version} RELEASE\n", encoding="utf-8")


def main() -> int:
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    fetch_macrecovery()
    for tag in OCLP_TAGS:
        fetch_oclp(tag)
        fetch_ocvalidate(tag)
    print(f"Listo. Código de terceros en: {VENDOR_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
