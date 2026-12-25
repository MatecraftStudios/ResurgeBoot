"""
make_notices.py - Genera THIRD-PARTY-NOTICES.txt con las licencias de todo lo
que va dentro del paquete de ResurgeBoot (no se escriben a mano: se copian de los
archivos de licencia reales de cada componente).

Uso: python tools/make_notices.py SALIDA.txt
     (con el Python de build\\venv, para encontrar packaging y PyInstaller)
"""

import sys
from importlib import metadata
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
VENDOR = ENGINE / "vendor"


def first_line(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0].strip()


def dist_license_files(name: str) -> list:
    dist = metadata.distribution(name)
    # Solo los archivos de licencia de la carpeta *.dist-info (no módulos de código
    # que se llamen "licenses", como packaging/licenses).
    files = [f for f in dist.files or []
             if ".dist-info" in str(f) and Path(str(f)).name.upper().startswith(("LICENSE", "COPYING"))]
    return [(Path(str(f)).name, Path(dist.locate_file(f))) for f in files]


def main() -> int:
    out = []
    out.append("ResurgeBoot - THIRD-PARTY NOTICES / AVISOS DE TERCEROS")
    out.append("=" * 78)
    out.append("""
ResurgeBoot is not an official project and is not affiliated with, endorsed by or
supported by Dortania or Acidanthera.
ResurgeBoot no es un proyecto oficial ni está afiliado a Dortania ni a Acidanthera,
ni cuenta con su respaldo.

This product includes software developed by Dortania and OpenCore Legacy
Patcher contributors.

ResurgeBoot includes, unmodified, the following third-party components. Each one
keeps its own license, reproduced below.
""")
    secciones = []

    for oclp in sorted(VENDOR.glob("oclp-*")):
        fuente = first_line(oclp / "SOURCE.txt")
        secciones.append((
            f"OpenCore Legacy Patcher {oclp.name[5:]} (Dortania)",
            f"Source: {fuente}\n"
            f"Used: Python code (opencore_legacy_patcher) and payloads (OpenCore, kexts,\n"
            f"ACPI, drivers). Files in 'payloads' come from the OCLP repository; several\n"
            f"are built from other projects (e.g. Acidanthera's OpenCorePkg, Lilu,\n"
            f"WhateverGreen) under their own licenses, as distributed by OCLP.",
            oclp / "LICENSE.txt"))
        ocv = oclp / "ocvalidate" / "VERSION.txt"
        if ocv.exists():
            secciones.append((
                f"ocvalidate (OpenCorePkg, Acidanthera) - for OCLP {oclp.name[5:]}",
                ocv.read_text(encoding="utf-8").strip() + "\nLicense: same as macrecovery below (OpenCorePkg, BSD 3-Clause).",
                None))

    secciones.append((
        "macrecovery (OpenCorePkg, Acidanthera)",
        "Source: " + first_line(VENDOR / "macrecovery" / "SOURCE.txt"),
        VENDOR / "macrecovery" / "LICENSE.txt"))

    secciones.append((
        f"Python {sys.version.split()[0]} (Python Software Foundation)",
        "Source: https://www.python.org/ - the engine runs on an embedded copy of Python.",
        Path(sys.base_prefix) / "LICENSE.txt"))

    for nombre, texto in (("packaging", "Source: https://github.com/pypa/packaging - used by OCLP's code."),
                          ("pyinstaller", "Source: https://pyinstaller.org/ - its bootloader starts resurgeboot_engine.exe.")):
        version = metadata.version(nombre)
        archivos = dist_license_files(nombre)
        for i, (fname, path) in enumerate(archivos):
            titulo = f"{nombre} {version}" + (f" ({fname})" if len(archivos) > 1 else "")
            secciones.append((titulo, texto if i == 0 else "", path))

    for titulo, descripcion, licencia in secciones:
        out.append("")
        out.append("-" * 78)
        out.append(titulo)
        out.append("-" * 78)
        if descripcion:
            out.append(descripcion)
            out.append("")
        if licencia is not None:
            out.append(licencia.read_text(encoding="utf-8", errors="replace").strip())

    Path(sys.argv[1]).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{len(secciones)} componentes -> {sys.argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
