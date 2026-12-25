"""
trace_imports.py - Lista de módulos de Python que el motor empaquetado debe llevar.

El código de OCLP y macrecovery no se "congela" dentro del .exe: se lee desde
la carpeta vendor en tiempo de ejecución. PyInstaller no puede ver qué módulos
de la biblioteca estándar de Python usa ese código, así que se los decimos:

  1. Análisis estático: todos los "import x" / "from x import y" del código
     de vendor que sean de la biblioteca estándar y existan en Windows.
  2. Ejecución real: se construye un EFI con cada versión de OCLP y se carga
     macrecovery; se anotan los módulos que de verdad se cargaron.

Salida: un JSON con la lista (lo lee resurgeboot_engine.spec).
Uso:    python tools/trace_imports.py SALIDA.json
"""

import ast
import importlib
import json
import sys
import tempfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
VENDOR = ENGINE / "vendor"
# Módulos que nunca deben ir (interfaz gráfica de Python, pruebas, etc.).
# Nombres que existen en tiempo de ejecución pero que PyInstaller no ve como módulos
# propios (los crea su módulo padre): ya van incluidos con el padre.
ALIAS = {"collections.abc", "pyexpat.errors", "pyexpat.model",
         "xml.parsers.expat.errors", "xml.parsers.expat.model"}
EXCLUIR = {"tkinter", "turtle", "turtledemo", "idlelib", "test", "unittest", "pydoc_data", "lib2to3", "ensurepip"}


def es_stdlib(nombre: str) -> bool:
    return nombre.split(".")[0] in sys.stdlib_module_names and nombre.split(".")[0] not in EXCLUIR


def es_modulo_real(nombre: str) -> bool:
    """Descarta alias como collections.abc (en realidad es _collections_abc) o
    pyexpat.errors: no son módulos con archivo propio y PyInstaller no los encuentra."""
    if nombre not in sys.modules:
        try:
            importlib.import_module(nombre)   # p. ej. módulos que solo cargó el subproceso beta
        except Exception:
            return False
    mod = sys.modules.get(nombre)
    return mod is not None and getattr(mod, "__name__", None) == nombre


def estaticos() -> set:
    nombres = set()
    archivos = list(VENDOR.glob("oclp-*/opencore_legacy_patcher/**/*.py")) + list(VENDOR.glob("macrecovery/*.py"))
    for f in archivos:
        try:
            arbol = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                nombres.update(a.name for a in nodo.names)
            elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
                nombres.add(nodo.module)
                nombres.update(f"{nodo.module}.{a.name}" for a in nodo.names)
    validos = set()
    for n in sorted(nombres):
        if not es_stdlib(n):
            continue
        try:
            importlib.import_module(n)   # descarta los que no existen en Windows (fcntl, pwd...)
            validos.add(n)
        except Exception:
            pass
    return validos


def en_ejecucion() -> set:
    sys.path.insert(0, str(ENGINE))
    from resurgeboot import oclp_efi, protocol, recovery, versions
    salida_real = sys.stdout
    sys.stdout = protocol.LogWriter()
    protocol._REAL_STDOUT = open(tempfile.mktemp(suffix=".log"), "w", encoding="utf-8")  # silenciar el protocolo
    try:
        # Solo se puede cargar una versión de OCLP por proceso: aquí la estable;
        # la beta se ejecuta en un subproceso (ver main).
        oclp_efi.build_efi(VENDOR / f"oclp-{versions.OCLP_STABLE}", "iMac14,4", Path(tempfile.mkdtemp()))
        recovery._load_macrecovery(VENDOR / "macrecovery")
    finally:
        sys.stdout = salida_real
    return {m for m, mod in list(sys.modules.items()) if mod is not None and es_stdlib(m)}


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--beta":
        # Subproceso: EFI con la versión beta de OCLP.
        sys.path.insert(0, str(ENGINE))
        from resurgeboot import oclp_efi, protocol, versions
        sys.stdout = protocol.LogWriter()
        protocol._REAL_STDOUT = open(tempfile.mktemp(suffix=".log"), "w", encoding="utf-8")
        oclp_efi.build_efi(VENDOR / f"oclp-{versions.OCLP_BETA}", "MacBook4,1", Path(tempfile.mkdtemp()))
        mods = sorted(m for m, mod in list(sys.modules.items()) if mod is not None and es_stdlib(m))
        Path(sys.argv[2]).write_text(json.dumps(mods), encoding="utf-8")
        return 0

    import subprocess
    salida = Path(sys.argv[1])
    beta_json = Path(tempfile.mktemp(suffix=".json"))
    subprocess.run([sys.executable, __file__, "--beta", str(beta_json)], check=True)
    todos = estaticos() | en_ejecucion() | set(json.loads(beta_json.read_text(encoding="utf-8")))
    todos = sorted(m for m in todos if not m.startswith("__") and m not in ALIAS and es_modulo_real(m))
    salida.write_text(json.dumps(todos, indent=1), encoding="utf-8")
    print(f"{len(todos)} módulos -> {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
