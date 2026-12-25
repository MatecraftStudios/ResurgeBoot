"""
build_models_db.py - Genera engine/data/models.json, la base de datos de modelos.

    python engine/tools/build_models_db.py

La interfaz (desplegables y búsqueda) y el motor (comprobaciones) usan este
mismo archivo. NO se escribe a mano: se genera a partir de las fuentes de
Dortania, para no inventar datos. De dónde sale cada campo:

  id, lista de modelos soportados
      -> opencore_legacy_patcher/datasets/model_array.py (SupportedSMBIOS)
         de cada versión de OCLP (2.5.1 y 3.0.0-rc.5).
  nombre comercial (inglés), años, tamaño
      -> docs/MODELS.md de OCLP (columna "Model Name"; algunos identificadores
         tienen varios nombres, p. ej. "Late 2013" y "Mid 2014").
         Si un modelo no está en MODELS.md (p. ej. MacBook4,1, añadido en 3.0),
         se usa "Marketing Name" de datasets/smbios_data.py.
  nombre en español
      -> traducción automática del nombre inglés con reglas fijas
         (Early/Mid/Late -> principios/mediados/finales de, inch -> pulgadas),
         que es el formato que usa Apple en español.
  nativo_hasta
      -> "Max OS Supported" de smbios_data.py (última versión de Apple).
  versión de OCLP para cada macOS
      -> la estable (2.5.1) si soporta el modelo y esa versión de macOS;
         si no, la beta (3.0.0-rc.5).
  necesita_ethernet (por versión de macOS)
      -> reglas del propio código de OCLP que deciden si el Wi-Fi necesita
         "root patch" (sys_patch/patchsets/hardware/networking/):
           legacy_wireless.py: Broadcom BCM4331/BCM43224 y Atheros
               -> necesitan parche desde macOS 12 Monterey.
           modern_wireless.py: Broadcom BCM4360 / BrcmNIC
               -> necesitan parche desde macOS 14 Sonoma.
         La instalación se hace desde la recuperación, donde no hay root
         patches: si el Wi-Fi necesita parche, no funcionará -> Ethernet.
         Se marca "verificar" cuando la regla no basta (ver _ethernet()).
  puerto_ethernet
      -> NO está en los datos de OCLP. Regla por familia según las
         especificaciones técnicas de Apple (ver _has_ethernet_port()).
         Está marcado en el JSON como dato a revisar.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE))

from resurgeboot import versions  # noqa: E402

OUT = ENGINE / "data" / "models.json"

# Nombres de las versiones de macOS por número de kernel (para "nativo_hasta").
KERNEL_NAMES = {11: "Lion", 12: "Mountain Lion", 13: "Mavericks", 14: "Yosemite", 15: "El Capitan",
                16: "Sierra", 17: "High Sierra", 18: "Mojave", 19: "Catalina", 20: "Big Sur",
                21: "Monterey", 22: "Ventura", 23: "Sonoma", 24: "Sequoia", 25: "Tahoe"}

LEGACY_WIFI = {"AirPortBrcm4331", "AirPortBrcm43224", "AirPortAtheros40"}   # legacy_wireless.py
MODERN_WIFI = {"AirPortBrcm4360", "AirportBrcmNIC", "AirPortBrcmNICThirdParty"}  # modern_wireless.py

# Mac Pro: equipos ampliables por el usuario; la tarjeta Wi-Fi puede faltar o
# haber sido cambiada, así que el resultado de la regla no es fiable.
EXPANDABLE = {"MacPro3,1", "MacPro4,1", "MacPro5,1"}


# --------------------------------------------------------------------------
# 1. Datos crudos de cada versión de OCLP (un proceso por versión, porque
#    Python solo puede cargar un paquete "opencore_legacy_patcher" a la vez)
# --------------------------------------------------------------------------

def dump_oclp(tag: str) -> dict:
    """Se ejecuta en un proceso aparte. Devuelve los datos de OCLP en bruto."""
    from resurgeboot import oclp_efi
    mods = oclp_efi._load_oclp(ENGINE / "vendor" / f"oclp-{tag}")
    sd = mods.smbios_data.smbios_dictionary
    out = {}
    for m in mods.model_array.SupportedSMBIOS:
        d = sd.get(m, {})
        w = d.get("Wireless Model")
        out[m] = {
            "marketing": d.get("Marketing Name"),
            "max_os": int(d["Max OS Supported"]) if "Max OS Supported" in d else None,
            "wifi": getattr(w, "name", None),
        }
    return out


def raw_data(tag: str) -> dict:
    res = subprocess.run([sys.executable, __file__, "--dump", tag], capture_output=True,
                         text=True, encoding="utf-8")
    if res.returncode != 0:
        raise SystemExit(res.stderr)
    return json.loads(res.stdout.strip().splitlines()[-1])


# --------------------------------------------------------------------------
# 2. Nombres comerciales desde docs/MODELS.md
# --------------------------------------------------------------------------

def parse_models_md(path: Path) -> dict:
    """{identificador: {"names": [...], "notes": [...]}} a partir de las tablas."""
    result = {}
    last_notes = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or "`" not in line:
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) < 3:
            continue
        names = [n.strip() for n in cols[0].split("<br>") if n.strip()]
        ids = re.findall(r"`([^`]+)`", cols[1])
        info = cols[2]
        if info == "^^":                       # "igual que la fila anterior"
            notes = last_notes
        else:
            info = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", info)  # quita enlaces
            notes = [n.strip(" -") for n in info.split("<br>") if n.strip(" -")]
            last_notes = notes
        for i in ids:
            result[i] = {"names": names, "notes": notes}
    return result


# --------------------------------------------------------------------------
# 3. Traducción del nombre y datos derivados
# --------------------------------------------------------------------------

_NUM_ES = {"Two": "dos", "Four": "cuatro", "2": "dos", "4": "cuatro"}


def name_es(en: str) -> str:
    """'iMac (21.5-inch, Mid 2014)' -> 'iMac (21,5 pulgadas, mediados de 2014)'."""
    s = en
    s = re.sub(r"(\d+)\.(\d+)-inch", r"\1,\2 pulgadas", s)
    s = re.sub(r"(\d+)-inch", r"\1 pulgadas", s)
    s = re.sub(r"\bEarly (\d{4})", r"principios de \1", s)
    s = re.sub(r"\bMid (\d{4})", r"mediados de \1", s)
    s = re.sub(r"\bLate (\d{4})", r"finales de \1", s)
    s = s.replace("Aluminum", "aluminio")
    s = re.sub(r"\b(Two|Four|2|4) Thunderbolt 3 [Pp]orts",
               lambda m: f"{_NUM_ES[m.group(1)]} puertos Thunderbolt 3", s)
    return s


def years_of(names: list) -> list:
    return sorted({int(y) for n in names for y in re.findall(r"\b(20\d\d)\b", n)})


def inches_of(names: list):
    sizes = sorted({m for n in names for m in re.findall(r"(\d+(?:\.\d+)?)-inch", n)}, key=float)
    return sizes


def category(model_id: str) -> str:
    """Las 4 categorías de la ventana "Elegir dispositivo"."""
    if model_id.startswith("MacBook"):
        return "macbook"          # "MacBook / Pro / Air"
    if model_id.startswith("iMac"):
        return "imac"             # "iMac" (incluye iMac Pro)
    if model_id.startswith(("Macmini", "Mac1", "MacStudio")):
        return "mini"             # "Mac mini / Studio"
    return "otros"                # Mac Pro, Xserve


def _has_ethernet_port(model_id: str) -> bool:
    """
    ¿Tiene puerto Ethernet integrado? Dato de las especificaciones técnicas de
    Apple (support.apple.com/specs), aplicado por familias:
      - iMac, Mac mini, Mac Pro, Xserve: siempre.
      - MacBook4,1 a 7,1 (2008-2010): sí.   MacBook8,1+ (12" Retina): no.
      - MacBook Air: nunca.
      - MacBook Pro sin Retina (4,1 a 9,x): sí.   10,1 en adelante (Retina): no.
    """
    fam, num = re.match(r"([A-Za-z]+)(\d+)", model_id).groups()
    num = int(num)
    if fam == "MacBookAir":
        return False
    if fam == "MacBook":
        return num <= 7
    if fam == "MacBookPro":
        return num <= 9
    return True


def _ethernet(model_id: str, wifi: str, kernel: int, native_max: int):
    """
    ¿Hace falta Ethernet para instalar esta versión? Devuelve (valor, motivo_es, motivo_en).
    valor: "si", "no" o "verificar".
    """
    if wifi is None:
        return "si", "Este modelo no trae Wi-Fi de serie.", "This model has no built-in Wi-Fi."
    if native_max not in (None, 99) and kernel <= native_max:
        valor = "no"
        es = "Versión compatible de serie: el Wi-Fi funciona en la instalación."
        en = "Natively supported version: Wi-Fi works during installation."
    elif wifi in LEGACY_WIFI and kernel >= 21:
        return ("si", "Wi-Fi antiguo (Broadcom 4331/43224 o Atheros): necesita root patch desde Monterey.",
                "Legacy Wi-Fi (Broadcom 4331/43224 or Atheros): needs a root patch from Monterey on.")
    elif wifi in MODERN_WIFI and kernel >= 23:
        return ("si", "Wi-Fi Broadcom 4360/NIC: necesita root patch desde Sonoma.",
                "Broadcom 4360/NIC Wi-Fi: needs a root patch from Sonoma on.")
    elif wifi in LEGACY_WIFI or wifi in MODERN_WIFI:
        valor = "no"
        es = "Según OpenCore Legacy Patcher, este Wi-Fi funciona sin root patch en esta versión."
        en = "According to OpenCore Legacy Patcher, this Wi-Fi works without a root patch on this version."
    else:
        return ("verificar",
                f"OpenCore Legacy Patcher no tiene regla para el chip Wi-Fi {wifi}; no se sabe si funciona en la instalación.",
                f"OpenCore Legacy Patcher has no rule for the {wifi} Wi-Fi chip; it is unknown whether it works during installation.")
    if model_id in EXPANDABLE:
        return ("verificar", "Mac Pro: la tarjeta Wi-Fi puede faltar o haber sido cambiada. " + es,
                "Mac Pro: the Wi-Fi card may be missing or replaced. " + en)
    return valor, es, en


# --------------------------------------------------------------------------
# 4. Montaje final
# --------------------------------------------------------------------------

def build() -> dict:
    stable, beta = versions.OCLP_STABLE, versions.OCLP_BETA
    raw = {stable: raw_data(stable), beta: raw_data(beta)}
    md = parse_models_md(ENGINE / "vendor" / f"oclp-{beta}" / "docs" / "MODELS.md")

    all_ids = list(raw[beta]) + [m for m in raw[stable] if m not in raw[beta]]
    models = []
    for mid in all_ids:
        base = raw[beta].get(mid) or raw[stable][mid]
        if mid in md:
            names_en, fuente_nombre = md[mid]["names"], "docs/MODELS.md"
        elif base["marketing"]:
            names_en, fuente_nombre = [base["marketing"]], "datasets/smbios_data.py (Marketing Name)"
        else:
            names_en, fuente_nombre = [mid], "verificar"
        native_max = base["max_os"]

        vers = []
        for v in versions.VERSIONS:
            # El tope de cada OCLP: 2.5.1 hasta Sequoia, 3.0.0-rc.5 hasta Tahoe.
            tag = None
            if mid in raw[stable] and v.kernel <= 24:
                tag = stable
            elif mid in raw[beta]:
                tag = beta
            if tag is None:
                continue
            eth, motivo, motivo_en = _ethernet(mid, base["wifi"], v.kernel, native_max)
            vers.append({
                "clave": v.clave,
                "oclp": tag,
                "beta": tag == beta,
                "nativo": native_max not in (None, 99) and v.kernel <= native_max,
                "necesita_ethernet": eth,
                "motivo_ethernet": motivo,
                "motivo_ethernet_en": motivo_en,
            })

        # Recomendada: la más nueva que funcione con la OCLP ESTABLE. Tahoe solo
        # tiene OCLP beta, así que se ofrece pero no se recomienda (ver README).
        estables = [x for x in vers if not x["beta"]]
        recomendada = (estables or vers)[-1]["clave"]
        rec = next(x for x in vers if x["clave"] == recomendada)

        models.append({
            "id": mid,
            "nombre": {"es": name_es(names_en[0]), "en": names_en[0]},
            "nombres": {"es": [name_es(n) for n in names_en], "en": names_en},
            "anios": years_of(names_en),
            "pulgadas": inches_of(names_en),
            "categoria": category(mid),
            "nativo_hasta": KERNEL_NAMES.get(native_max) if native_max != 99 else None,
            "ultima_macos": vers[-1]["clave"],
            "recomendada": recomendada,
            "necesita_ethernet": rec["necesita_ethernet"],
            "puerto_ethernet": _has_ethernet_port(mid),
            "wifi_chip": base["wifi"],
            "versiones": vers,
            "notas": md.get(mid, {}).get("notes", []),
            "fuente_nombre": fuente_nombre,
        })

    return {
        "generado_con": {"oclp_estable": stable, "oclp_beta": beta,
                         "script": "engine/tools/build_models_db.py"},
        "aviso_puerto_ethernet": "puerto_ethernet se deduce por familias de las especificaciones de Apple; no viene de OpenCore Legacy Patcher.",
        "modelos": models,
    }


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--dump":
        import io
        real = sys.stdout
        sys.stdout = io.StringIO()      # OCLP no debe ensuciar la salida
        data = dump_oclp(sys.argv[2])
        sys.stdout = real
        print(json.dumps(data))
    else:
        db = build()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(db['modelos'])} modelos -> {OUT}")
