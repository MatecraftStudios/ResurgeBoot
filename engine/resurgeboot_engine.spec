# resurgeboot_engine.spec - Receta de PyInstaller para empaquetar el motor.
#
# Resultado: una carpeta "resurgeboot_engine" con resurgeboot_engine.exe y _internal\
# (Python, bibliotecas, la base de datos y el código de Dortania/Acidanthera).
# Lo ejecuta build.ps1; no hace falta lanzarlo a mano.
#
# La lista de módulos extra (hiddenimports) la genera tools/trace_imports.py:
# el código de OCLP se carga desde vendor en tiempo de ejecución y PyInstaller
# no puede adivinar qué módulos de Python necesita.

import json
import os
from pathlib import Path

ENGINE = Path(SPECPATH)
imports_file = os.environ.get("RESURGEBOOT_IMPORTS", str(ENGINE.parent / "build" / "imports.json"))
hidden = json.loads(Path(imports_file).read_text(encoding="utf-8")) + ["packaging", "packaging.version"]

a = Analysis(
    [str(ENGINE / "resurgeboot_engine.py")],
    pathex=[str(ENGINE)],
    datas=[
        (str(ENGINE / "data" / "models.json"), "data"),
        (str(ENGINE / "data" / "verificado.json"), "data"),
        (str(ENGINE / "vendor"), "vendor"),   # OCLP, macrecovery, ocvalidate y sus licencias
    ],
    hiddenimports=hidden,
    excludes=["tkinter", "wx", "objc", "Foundation", "CoreFoundation", "AppKit"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="resurgeboot_engine",
    console=True,      # se comunica por stdout; la interfaz lo lanza sin ventana
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="resurgeboot_engine", upx=False)
