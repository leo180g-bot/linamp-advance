"""Registro de eventos y errores.

Cada módulo pide su propio logger con obtener("nombre"); así, en el archivo
de registro y en el panel Registro se ve el módulo exacto que falló:
    12:01:33 [ERROR] linamp.biblioteca: No se pudo consultar la biblioteca
"""
import logging
import os
import queue
import sys
from logging.handlers import RotatingFileHandler

from nucleo import rutas

COLA = queue.Queue()  # el panel Registro lee de aquí
_FORMATO = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_iniciado = False


class _ManejadorCola(logging.Handler):
    def emit(self, record):
        try:
            COLA.put((record.levelname, self.format(record)))
        except Exception:
            self.handleError(record)


def iniciar():
    global _iniciado
    if _iniciado:
        return
    _iniciado = True
    raiz = logging.getLogger("linamp")
    raiz.setLevel(logging.DEBUG)
    raiz.propagate = False
    formato = logging.Formatter(_FORMATO, "%H:%M:%S")

    manejadores = [_ManejadorCola(), logging.StreamHandler(sys.stderr)]
    try:
        os.makedirs(rutas.DIRECTORIO, exist_ok=True)
        manejadores.append(RotatingFileHandler(
            rutas.RUTA_LOG, maxBytes=200000, backupCount=2, encoding="utf-8"))
    except OSError:
        pass  # sin archivo de registro, el resto sigue funcionando
    for manejador in manejadores:
        manejador.setFormatter(formato)
        raiz.addHandler(manejador)

    def _excepcion_global(tipo, valor, traza):
        obtener("global").critical("Excepción no controlada", exc_info=(tipo, valor, traza))

    sys.excepthook = _excepcion_global


def obtener(modulo):
    return logging.getLogger("linamp." + modulo)


def enganchar_tk(raiz):
    """Los errores dentro de callbacks de Tkinter también quedan registrados."""
    def _reportar(tipo, valor, traza):
        obtener("tk").error("Excepción no controlada en la interfaz",
                            exc_info=(tipo, valor, traza))
    raiz.report_callback_exception = _reportar
