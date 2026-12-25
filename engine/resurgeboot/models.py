"""
models.py - Leer la base de datos de modelos (data/models.json) y buscar en ella.

La búsqueda funciona así (la interfaz en C# replicará exactamente estas reglas,
comprobadas con los mismos casos de prueba de tests/search_cases.json):

  1. Se "normaliza" el texto: minúsculas, sin tildes, y la coma decimal pasa a
     punto ("21,5" -> "21.5", "iMac14,4" -> "imac14.4"). Los demás signos
     (paréntesis, comas separadoras, guiones) se convierten en espacios.
     Se ignoran palabras de relleno: "pulgadas", "inch", "de", "con"...
  2. La búsqueda se parte en palabras. Un modelo aparece si TODAS las
     palabras coinciden con algo del modelo:
       - el identificador (iMac14,4), por prefijo o contenido;
       - palabras de UNO de sus nombres (español o inglés), por prefijo,
         incluidos el año (2014) y el tamaño (21.5).
  3. Orden: primero coincidencia exacta del identificador, luego los que
     empiezan por lo buscado, luego el resto; dentro, del más nuevo al más viejo.

Ejemplos: "iMac14,4", "imac 2014", "21,5 2014", "macbook air 11", "retina 5k".
"""

import json
import re
import unicodedata
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "models.json"
# Pruebas en Macs reales (se escribe a mano). Ver add_verification().
VERIFIED = DATA.with_name("verificado.json")

# Niveles de verificación, de mejor a peor. "sin_probar" = no hay ninguna prueba.
NIVELES = ["probada", "parcial", "fallida", "sin_probar"]

# Palabras que no aportan nada al buscar.
STOPWORDS = {"pulgadas", "pulgada", "inch", "inches", "de", "del", "con", "y", "and", "the", "el", "la"}

CATEGORIAS = {
    "macbook": {"es": "MacBook / Pro / Air", "en": "MacBook / Pro / Air"},
    "imac": {"es": "iMac", "en": "iMac"},
    "mini": {"es": "Mac mini / Studio", "en": "Mac mini / Studio"},
    "otros": {"es": "Otros", "en": "Others"},
}

_cache = None


def load(path: Path = DATA) -> list:
    """Devuelve la lista de modelos (se lee del disco una sola vez)."""
    global _cache
    if _cache is None or path != DATA:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)["modelos"]
        if path != DATA:
            return data
        add_verification(data)
        _cache = data
    return _cache


def load_verified(path: Path = VERIFIED) -> list:
    """Lista de pruebas en Macs reales (vacía si no existe el archivo)."""
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)["pruebas"]


def add_verification(modelos: list, pruebas: list = None) -> None:
    """
    Añade a cada versión de cada modelo:
      - "verificacion": el mejor nivel probado ("probada", "parcial", "fallida")
        o "sin_probar" si nadie lo ha probado en ese modelo.
      - "pruebas": las pruebas de ese modelo y versión (para mostrar el detalle).
    No se oculta ninguna versión: solo se dice cuánto se ha comprobado.
    """
    pruebas = load_verified() if pruebas is None else pruebas
    for m in modelos:
        for v in m["versiones"]:
            mias = [p for p in pruebas if p["modelo"] == m["id"] and p["macos"] == v["clave"]]
            v["pruebas"] = mias
            v["verificacion"] = min((p["nivel"] for p in mias), key=NIVELES.index, default="sin_probar")


def get(model_id: str) -> dict:
    for m in load():
        if m["id"].lower() == model_id.lower():
            return m
    return None


def normalize(texto: str) -> str:
    """Minúsculas, sin tildes, coma decimal -> punto, signos -> espacios."""
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)          # 21,5 -> 21.5 ; imac14,4 -> imac14.4
    t = re.sub(r"[^a-z0-9.]+", " ", t)             # resto de signos -> espacio
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)       # puntos que no son decimales
    return t.strip()


def tokens(texto: str) -> list:
    return [w for w in normalize(texto).split() if w not in STOPWORDS]


def _index(m: dict) -> tuple:
    """
    (identificador normalizado, lista de "variantes"). Cada variante es el
    conjunto de palabras de UN nombre comercial (español o inglés) más el
    identificador. Así "Mid 2014" no mezcla palabras de dos nombres distintos
    del mismo modelo (p. ej. iMac15,1 = "Late 2014" y "Mid 2015").
    """
    ident = normalize(m["id"])
    base = set(tokens(m["id"]))
    variantes = [base | set(tokens(n)) for lang in ("es", "en") for n in m["nombres"][lang]]
    return ident, variantes or [base]


def _token_matches(tok: str, ident: str, palabras: set) -> bool:
    if tok in ident:                                 # "imac14" o "14.4" dentro de "imac14.4"
        return True
    return any(p.startswith(tok) for p in palabras)  # "reti" -> "retina", "2014"


def _sort_key(m: dict):
    """Del más nuevo al más viejo: año más reciente y luego identificador."""
    nums = [int(x) for x in re.findall(r"\d+", m["id"])]
    return (-(max(m["anios"]) if m["anios"] else 0), [-n for n in nums])


def search(query: str, modelos: list = None) -> list:
    """Modelos que coinciden con 'query', ordenados por relevancia."""
    modelos = load() if modelos is None else modelos
    toks = tokens(query)
    if not toks:
        return []
    q_ident = normalize(query).replace(" ", "")
    exactos, prefijos, resto = [], [], []
    for m in modelos:
        ident, variantes = _index(m)
        if not any(all(_token_matches(t, ident, v) for t in toks) for v in variantes):
            continue
        if ident == q_ident:
            exactos.append(m)
        elif ident.startswith(q_ident):
            prefijos.append(m)
        else:
            resto.append(m)
    return exactos + sorted(prefijos, key=_sort_key) + sorted(resto, key=_sort_key)


def by_category(categoria: str, modelos: list = None) -> list:
    """Modelos de una categoría, del más nuevo al más viejo (para los desplegables)."""
    modelos = load() if modelos is None else modelos
    return sorted([m for m in modelos if m["categoria"] == categoria], key=_sort_key)


def display(m: dict, lang: str = "es") -> str:
    """Texto que se muestra: 'iMac (21,5 pulgadas, mediados de 2014) · iMac14,4'."""
    return f"{m['nombre'][lang]} · {m['id']}"


def version_entry(m: dict, macos: str) -> dict:
    """Datos de una versión de macOS para ese modelo, o None si no está soportada."""
    for v in m["versiones"]:
        if v["clave"] == macos:
            return v
    return None
