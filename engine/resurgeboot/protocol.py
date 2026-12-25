"""
protocol.py - Cómo habla el motor con la interfaz.

El motor escribe en su salida estándar (stdout) UNA línea JSON por mensaje.
La interfaz (C#) lee esas líneas una a una. Esto se llama "JSON Lines".

Tipos de mensaje que emite el motor:
    {"tipo":"progreso","porcentaje":45,"paso":"Descargando instalador...","fase":"recovery"}
                (fase = paso interno: comprobar, consultar, efi, recovery, pkg,
                 formatear, copiar, finalizar. Con ella la interfaz sabe si
                 cancelar ahora dejaría el pendrive a medias.)
    {"tipo":"log","mensaje":"texto informativo para el registro"}
    {"tipo":"aviso","mensaje":"algo que el usuario debería saber"}
    {"tipo":"aviso_ethernet","nivel":"si"|"verificar","mensaje":"..."}
                (la interfaz lo muestra destacado antes de empezar)
    {"tipo":"error","codigo":"SIN_RED","mensaje":"explicación clara"}
    {"tipo":"fin","ok":true,"resumen":"..."}
    {"tipo":"resultado", ...}   (respuesta a consultas como "listar-unidades")

Regla: NADA más se escribe en stdout. Todo lo demás (por ejemplo, lo que
imprimen los scripts de Dortania) se redirige a mensajes "log".
"""

import json
import sys
import threading

# Guardamos el stdout "real" al arrancar. Más tarde sys.stdout se redirige
# para que ningún print() de terceros rompa el protocolo.
_REAL_STDOUT = sys.stdout
_LOCK = threading.Lock()


def _configure_stdout() -> None:
    """Fuerza UTF-8 para que las tildes y la ñ lleguen bien a la interfaz."""
    try:
        _REAL_STDOUT.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass


_configure_stdout()


def emit(tipo: str, **campos) -> None:
    """Escribe un mensaje JSON en una sola línea y lo envía inmediatamente."""
    mensaje = {"tipo": tipo}
    mensaje.update(campos)
    linea = json.dumps(mensaje, ensure_ascii=False)
    with _LOCK:
        _REAL_STDOUT.write(linea + "\n")
        _REAL_STDOUT.flush()


def progreso(porcentaje: float, paso: str, fase: str = None) -> None:
    campos = {"porcentaje": int(max(0, min(100, porcentaje))), "paso": paso}
    if fase:
        campos["fase"] = fase
    emit("progreso", **campos)


def log(mensaje: str) -> None:
    emit("log", mensaje=mensaje)


def aviso(mensaje: str) -> None:
    emit("aviso", mensaje=mensaje)


def error(codigo: str, mensaje: str) -> None:
    emit("error", codigo=codigo, mensaje=mensaje)


def fin(ok: bool, resumen: str, **extra) -> None:
    emit("fin", ok=ok, resumen=resumen, **extra)


class LogWriter:
    """
    Objeto que se hace pasar por un archivo de texto. Lo usamos para sustituir
    sys.stdout/sys.stderr: cada línea que alguien imprima se convierte en un
    mensaje {"tipo":"log"} en vez de ensuciar el protocolo.
    """

    def __init__(self, prefijo: str = "") -> None:
        self._buffer = ""
        self._prefijo = prefijo

    def write(self, texto: str) -> int:
        # Las barras de progreso de terceros usan '\r'; las tratamos como saltos.
        self._buffer += texto.replace("\r", "\n")
        while "\n" in self._buffer:
            linea, self._buffer = self._buffer.split("\n", 1)
            if linea.strip():
                log(self._prefijo + linea.rstrip())
        return len(texto)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


class EngineError(Exception):
    """Error "esperado" con un código que la interfaz puede traducir."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
