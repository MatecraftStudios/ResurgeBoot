"""
versions.py - Tabla de versiones de macOS que ResurgeBoot sabe preparar.

Para cada versión guardamos:
  - clave:      nombre corto que usan la interfaz y la línea de comandos.
  - nombre:     nombre comercial.
  - kernel:     número de versión del kernel (XNU). OCLP compara versiones así
                (ver datasets/os_data.py de OCLP: big_sur = 20 ... tahoe = 25).
  - board_id / mlb / os_type: parámetros para pedir la imagen de recuperación a
                Apple con macrecovery. SALEN TEXTUALMENTE de
                OpenCorePkg/Utilities/macrecovery/recovery_urls.txt
                (commit f2b0aba, ver engine/vendor/macrecovery/recovery_urls.txt).
  - oclp_tag:   versión de OpenCore Legacy Patcher POR DEFECTO para esa versión
                de macOS. La que se usa de verdad para cada Mac está en
                data/models.json (p. ej. MacBook4,1 solo existe en la beta).
                Con ella se construye el EFI y se descarga el .pkg. EFI y .pkg SIEMPRE son de la
                misma versión, porque el .pkg comprueba la versión del EFI con
                el que arrancó el Mac (variable NVRAM "OCLP-Version").
  - beta:       True si esa versión de OCLP es una pre-release en GitHub.

Por qué dos versiones de OCLP (comprobado en GitHub el 2026-12-18):
  - La última versión ESTABLE es 2.5.1 (publicada 2026-09-19), que soporta
    hasta macOS Sequoia.
  - Tahoe (macOS 26) solo está en 3.0.0-rc.5 (pre-release del 2026-10-28).
    Su CHANGELOG dice "Implement macOS 26 Tahoe support".
  Por eso Tahoe se ofrece marcado como "beta".
"""

from dataclasses import dataclass, asdict

OCLP_STABLE = "2.5.1"
OCLP_BETA = "3.0.0-rc.5"

# MLB "cero" que usan todos los ejemplos de recovery_urls.txt para estas versiones.
MLB_ZERO = "00000000000000000"


@dataclass(frozen=True)
class MacOSVersion:
    clave: str
    nombre: str
    numero: str
    kernel: int
    board_id: str
    mlb: str
    os_type: str
    oclp_tag: str
    beta: bool

    def to_dict(self) -> dict:
        return asdict(self)


# Orden: de más antigua a más nueva.
VERSIONS = [
    #             clave       nombre          número  kernel board_id (recovery_urls.txt)  mlb       os_type    OCLP         beta
    MacOSVersion("big_sur",  "macOS Big Sur",  "11",  20, "Mac-2BD1B31983FE1663", MLB_ZERO, "default", OCLP_STABLE, False),
    MacOSVersion("monterey", "macOS Monterey", "12",  21, "Mac-E43C1C25D4880AD6", MLB_ZERO, "default", OCLP_STABLE, False),
    MacOSVersion("ventura",  "macOS Ventura",  "13",  22, "Mac-B4831CEBD52A0C4C", MLB_ZERO, "default", OCLP_STABLE, False),
    MacOSVersion("sonoma",   "macOS Sonoma",   "14",  23, "Mac-827FAC58A8FDFA22", MLB_ZERO, "default", OCLP_STABLE, False),
    MacOSVersion("sequoia",  "macOS Sequoia",  "15",  24, "Mac-7BA5B2D9E42DDD94", MLB_ZERO, "default", OCLP_STABLE, False),
    MacOSVersion("tahoe",    "macOS Tahoe",    "26",  25, "Mac-CFF7D910A743CAAF", MLB_ZERO, "latest",  OCLP_BETA,   True),
]

BY_KEY = {v.clave: v for v in VERSIONS}


def get(clave: str) -> MacOSVersion:
    """Devuelve la versión pedida o lanza KeyError con un mensaje claro."""
    try:
        return BY_KEY[clave.lower()]
    except KeyError:
        validas = ", ".join(BY_KEY)
        raise KeyError(f"Versión de macOS desconocida: '{clave}'. Válidas: {validas}")
