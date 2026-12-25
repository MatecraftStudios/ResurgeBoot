"""
tabla_verificado.py - Escribe en README.md y README.en.md la tabla de pruebas en
Macs reales, a partir de engine/data/verificado.json.

Uso:  python engine/tools/tabla_verificado.py          (actualiza los README)
      python engine/tools/tabla_verificado.py --check  (solo comprueba; sale con 1 si no coinciden)

La tabla va entre las marcas <!-- verificado:inicio --> y <!-- verificado:fin -->.
Una prueba automática (tests/test_engine.py) falla si los README no están al día.
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "engine" / "data" / "verificado.json"
INICIO, FIN = "<!-- verificado:inicio -->", "<!-- verificado:fin -->"

NOMBRES = {"big_sur": "Big Sur", "monterey": "Monterey", "ventura": "Ventura",
           "sonoma": "Sonoma", "sequoia": "Sequoia", "tahoe": "Tahoe"}
NIVEL = {
    "es": {"probada": "✅ probada", "parcial": "🟡 probada en parte", "fallida": "❌ falló"},
    "en": {"probada": "✅ tested", "parcial": "🟡 partly tested", "fallida": "❌ failed"},
}
METODO = {"es": {"recuperacion_online": "Recuperación online"}, "en": {"recuperacion_online": "Online recovery"}}
CABECERA = {
    "es": ("| Modelo | macOS | Método | Nivel | Resultado | Fecha |\n|---|---|---|---|---|---|",
           "Cualquier combinación de modelo y versión que no esté en esta tabla está **sin probar**."),
    "en": ("| Model | macOS | Method | Level | Result | Date |\n|---|---|---|---|---|---|",
           "Any model and version combination not in this table is **untested**."),
}


def tabla(lang: str) -> str:
    pruebas = json.loads(DATOS.read_text(encoding="utf-8"))["pruebas"]
    filas = [f"| {p['modelo']} | {NOMBRES[p['macos']]} | {METODO[lang].get(p['metodo'], p['metodo'])} | "
             f"{NIVEL[lang][p['nivel']]} | {p['resultado'][lang]} | {p['fecha']} |" for p in pruebas]
    cab, pie = CABECERA[lang]
    return "\n".join([INICIO, cab, *filas, "", pie, FIN])


def actualizar(texto: str, lang: str) -> str:
    a, b = texto.index(INICIO), texto.index(FIN) + len(FIN)
    return texto[:a] + tabla(lang) + texto[b:]


def main() -> int:
    distinto = False
    for nombre, lang in (("README.md", "es"), ("README.en.md", "en")):
        ruta = RAIZ / nombre
        viejo = ruta.read_text(encoding="utf-8")
        nuevo = actualizar(viejo, lang)
        if nuevo != viejo:
            distinto = True
            if "--check" not in sys.argv:
                ruta.write_text(nuevo, encoding="utf-8")
                print(f"Actualizado: {nombre}")
    return 1 if distinto and "--check" in sys.argv else 0


if __name__ == "__main__":
    sys.exit(main())
