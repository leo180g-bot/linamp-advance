"""Lectura y escritura segura de archivos JSON (escritura atómica)."""
import json
import os

from nucleo import registro_errores

log = registro_errores.obtener("almacen")


def cargar_json(ruta, defecto):
    try:
        with open(ruta, "r", encoding="utf-8") as archivo:
            return json.load(archivo)
    except FileNotFoundError:
        return defecto
    except (OSError, ValueError):
        log.exception("No se pudo leer %s; se ignora", ruta)
        return defecto


def guardar_json(ruta, datos):
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        temporal = ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False)
        os.replace(temporal, ruta)
        return True
    except OSError:
        log.exception("No se pudo guardar %s", ruta)
        return False
