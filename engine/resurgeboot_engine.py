"""
resurgeboot_engine.py - Punto de entrada del motor de ResurgeBoot.

La interfaz (C#) lanza este programa y lee su salida: una línea JSON por
mensaje (ver resurgeboot/protocol.py). También se puede usar a mano desde una
consola, lo que facilita las pruebas.

Comandos:
    versiones                         Lista las versiones de macOS disponibles.
    modelos  [--categoria C]          Base de datos de modelos (macbook/imac/mini/otros).
    buscar   --texto T [--idioma es]  Busca por identificador, nombre, año o tamaño.
    modelo   --id iMac14,4            Ficha de un modelo (versiones, Ethernet...).
    unidades [--permitir-virtual]     Pendrives que se pueden usar.
    efi      --modelo M --macos V --salida CARPETA
                                      Solo construye el EFI en una carpeta del PC.
    crear    --modelo M --macos V [--disco N --confirmar-id ID] [--real]
                                      Crea el pendrive. SIN --real es una
                                      simulación (dry-run) y no escribe en discos.

Opción general (antes del comando): --idioma es|en  -> idioma de los mensajes.

Modo JSON: con "--json" el motor lee UNA línea JSON de su entrada estándar con
la orden, por ejemplo:
    {"comando":"crear","modelo":"iMac14,4","macos":"sequoia","disco":3,
     "confirmar_id":"USBSTOR\\...","real":false}

Ejemplos:
    python resurgeboot_engine.py versiones
    python resurgeboot_engine.py crear --modelo iMac14,4 --macos sequoia
    python resurgeboot_engine.py efi --modelo iMac14,4 --macos tahoe --salida C:\\temp\\efi

Cancelar = la interfaz termina este proceso. Por eso los pasos que tocan el
pendrive van al final, después de todas las descargas.
"""

import argparse
import json
import sys
import traceback
from pathlib import Path

from resurgeboot import protocol
from resurgeboot.i18n import set_language, t
from resurgeboot.protocol import EngineError, emit, fin, log


def vendor_dir() -> Path:
    """
    Carpeta con el código de Dortania/Acidanthera. Si el motor está empaquetado
    con PyInstaller, los archivos están junto al .exe (sys._MEIPASS).
    """
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "vendor"


def cmd_versiones(args) -> None:
    from resurgeboot import versions
    emit("resultado", versiones=[v.to_dict() for v in versions.VERSIONS])
    fin(True, "ok")


def cmd_modelos(args) -> None:
    """Base de datos completa (o una categoría) y los nombres de las categorías."""
    from resurgeboot import models
    lista = models.by_category(args.categoria) if args.categoria else models.load()
    emit("resultado", categorias=models.CATEGORIAS, modelos=lista)
    fin(True, t("f_modelos", n=len(lista)))


def cmd_buscar(args) -> None:
    from resurgeboot import models
    lang = args.idioma or getattr(args, "lang", None) or "es"
    res = models.search(args.texto or "")
    emit("resultado", resultados=[{"id": m["id"], "texto": models.display(m, lang)} for m in res])
    fin(True, t("f_resultados", n=len(res)))


def cmd_modelo(args) -> None:
    from resurgeboot import models
    m = models.get(args.id or "")
    if m is None:
        raise EngineError("MODELO_DESCONOCIDO", t("e_modelo_desconocido", id=args.id))
    emit("resultado", modelo=m)
    fin(True, "ok")


def cmd_unidades(args) -> None:
    from resurgeboot import usb
    emit("resultado", unidades=usb.list_removable(args.permitir_virtual), admin=usb.is_admin())
    fin(True, "ok")


def cmd_efi(args) -> None:
    from resurgeboot import oclp_efi, pipeline
    _modelo, _version, entrada = pipeline.resolve(args.modelo, args.macos)
    out = Path(args.salida)
    usb_root = oclp_efi.build_efi(vendor_dir() / f"oclp-{entrada['oclp']}", _modelo["id"], out)
    emit("resultado", carpeta=str(usb_root), efi=oclp_efi.describe_config(usb_root))
    fin(True, t("f_efi", modelo=args.modelo, ruta=usb_root))


def cmd_crear(args) -> None:
    from resurgeboot import pipeline
    req = pipeline.Request(
        modelo=args.modelo, macos=args.macos,
        disco=args.disco, confirmar_id=args.confirmar_id or "",
        simular=not args.real,
        trabajo=Path(args.trabajo) if args.trabajo else None,
        permitir_virtual=args.permitir_virtual,
        vendor=vendor_dir(),
    )
    resultado = pipeline.run(req)
    emit("resultado", **resultado)
    if req.simular:
        fin(True, t("f_simulacion"))
    else:
        fin(True, t("f_real"))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="resurgeboot_engine", description="Motor de ResurgeBoot")
    p.add_argument("--json", action="store_true", help="leer la orden como JSON desde stdin")
    p.add_argument("--idioma", dest="lang", choices=["es", "en"], default="es",
                   help="idioma de los mensajes (va ANTES del comando)")
    sub = p.add_subparsers(dest="comando")

    sub.add_parser("versiones")
    m = sub.add_parser("modelos")
    m.add_argument("--categoria", choices=["macbook", "imac", "mini", "otros"])
    b = sub.add_parser("buscar")
    b.add_argument("--texto", required=True)
    b.add_argument("--idioma", choices=["es", "en"])
    mo = sub.add_parser("modelo")
    mo.add_argument("--id", required=True)
    u = sub.add_parser("unidades")
    u.add_argument("--permitir-virtual", action="store_true", help=argparse.SUPPRESS)

    e = sub.add_parser("efi")
    e.add_argument("--modelo", required=True)
    e.add_argument("--macos", required=True)
    e.add_argument("--salida", required=True)

    c = sub.add_parser("crear")
    c.add_argument("--modelo", required=True)
    c.add_argument("--macos", required=True)
    c.add_argument("--disco", type=int)
    c.add_argument("--confirmar-id", dest="confirmar_id")
    c.add_argument("--real", action="store_true", help="escribir de verdad (sin esto: simulación)")
    c.add_argument("--trabajo", help="carpeta de trabajo en el PC")
    c.add_argument("--permitir-virtual", action="store_true", help=argparse.SUPPRESS)
    return p


def args_from_json(linea: str) -> argparse.Namespace:
    """Convierte la orden JSON en los mismos argumentos que la línea de comandos."""
    datos = json.loads(linea)
    defaults = {"macos": None, "modelo": None, "disco": None, "confirmar_id": "", "real": False,
                "trabajo": None, "permitir_virtual": False, "salida": None,
                "categoria": None, "texto": None, "idioma": None, "id": None}
    defaults.update(datos)
    defaults.setdefault("lang", datos.get("idioma") or "es")
    return argparse.Namespace(**defaults)


COMANDOS = {"versiones": cmd_versiones, "modelos": cmd_modelos, "buscar": cmd_buscar,
            "modelo": cmd_modelo, "unidades": cmd_unidades,
            "efi": cmd_efi, "crear": cmd_crear}


def main() -> int:
    # Cualquier print() de código ajeno se convierte en mensaje "log".
    sys.stdout = protocol.LogWriter()
    sys.stderr = protocol.LogWriter("[stderr] ")

    parser = build_parser()
    args = parser.parse_args()
    if args.json:
        args = args_from_json(sys.stdin.readline())
    set_language(getattr(args, "lang", "es"))
    funcion = COMANDOS.get(args.comando)
    if funcion is None:
        protocol.error("COMANDO", t("e_comando"))
        fin(False, t("e_comando"))
        return 2
    try:
        funcion(args)
        return 0
    except EngineError as e:
        protocol.error(e.codigo, e.mensaje)
        fin(False, e.mensaje)
        return 1
    except KeyboardInterrupt:
        protocol.error("CANCELADO", t("f_cancelado"))
        fin(False, t("f_cancelado"))
        return 1
    except Exception as e:
        log(traceback.format_exc())
        protocol.error("INTERNO", t("e_interno", detalle=e))
        fin(False, str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
