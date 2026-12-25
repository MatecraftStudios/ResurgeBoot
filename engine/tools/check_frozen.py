"""
check_frozen.py - Prueba el motor YA EMPAQUETADO (resurgeboot_engine.exe).

Para cada modelo construye y valida (ocvalidate) el EFI con cada versión de
OCLP que lo soporta, usando el .exe y no el Python del sistema. Así se detecta
si a PyInstaller le faltó algún módulo o archivo. No toca discos.

Uso: python tools/check_frozen.py RUTA\\resurgeboot_engine.exe [--rapido]
     --rapido: solo un modelo por cada versión de OCLP.
"""

import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent


def run(exe, *args):
    res = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    msgs = [json.loads(l) for l in res.stdout.splitlines() if l.startswith("{")]
    fin = next((m for m in msgs if m["tipo"] == "fin"), None)
    err = next((m for m in msgs if m["tipo"] == "error"), None)
    return res.returncode, fin, err, msgs


def main() -> int:
    exe = str(Path(sys.argv[1]).resolve())
    rapido = "--rapido" in sys.argv
    modelos = json.loads((ENGINE / "data" / "models.json").read_text(encoding="utf-8"))
    modelos = modelos["modelos"] if isinstance(modelos, dict) else modelos

    trabajos = []   # (modelo, clave macOS) : una por cada versión de OCLP distinta
    vistos = set()
    for m in modelos:
        por_tag = {}
        for v in m["versiones"]:
            por_tag[v["oclp"]] = v["clave"]   # la última (más nueva) de cada OCLP
        for tag, clave in por_tag.items():
            if rapido and tag in vistos:
                continue
            vistos.add(tag)
            trabajos.append((m["id"], clave, tag))

    def uno(t):
        modelo, clave, tag = t
        out = tempfile.mkdtemp(prefix="wocheck_")
        code, fin, err, msgs = run(exe, "efi", "--modelo", modelo, "--macos", clave, "--salida", out)
        ok = code == 0 and fin and fin["ok"]
        msg = (err or {}).get("mensaje", "")
        # Sin la marca "VMM" del procesador, "Reinstalar macOS" falla en Macs no compatibles.
        res = next((m for m in msgs if m["tipo"] == "resultado"), {})
        if ok and not res.get("efi", {}).get("vmm_cpuid"):
            ok, msg = False, "falta la marca VMM en el procesador (vmm_cpuid)"
        return modelo, clave, tag, ok, msg

    fallos = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for modelo, clave, tag, ok, msg in pool.map(uno, trabajos):
            if not ok:
                fallos += 1
            print(("OK   " if ok else "FAIL ") + f"{modelo:16} {clave:9} OCLP {tag} {msg[:200]}", flush=True)
    print(f"RESULTADO: {len(trabajos) - fallos}/{len(trabajos)} OK")
    return 0 if fallos == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
