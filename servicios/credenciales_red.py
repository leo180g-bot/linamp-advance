"""Contraseñas de red que el usuario decide guardar («Guardar la contraseña»).

Se guardan SIN cifrar en ~/.config/linamp-advance/redes.json, con permisos 600 (solo tu
usuario puede leerlo): es lo mismo que hace un archivo de credenciales de Samba. Solo se
guardan si el usuario marca la casilla, y se pueden olvidar desde la ventana de red.
"""
import json
import os

from nucleo import registro_errores, rutas

log = registro_errores.obtener("credenciales")


def _leer():
    try:
        with open(rutas.RUTA_REDES, "r", encoding="utf-8") as archivo:
            datos = json.load(archivo)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.warning("redes.json ilegible; se ignora")
        return {}
    return datos.get("equipos", {}) if isinstance(datos, dict) and isinstance(datos.get("equipos"), dict) else {}


def _escribir(equipos):
    os.makedirs(os.path.dirname(rutas.RUTA_REDES), exist_ok=True)
    temporal = rutas.RUTA_REDES + ".tmp"
    # se crea ya con permisos 600: la contraseña nunca queda legible por otros ni un instante
    descriptor = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
        json.dump({"equipos": equipos}, archivo, ensure_ascii=False)
    os.chmod(temporal, 0o600)
    os.replace(temporal, rutas.RUTA_REDES)


def cargar(host):
    """(usuario, dominio, contraseña) guardados para el equipo, o None."""
    dato = _leer().get((host or "").lower())
    if not isinstance(dato, dict) or not dato.get("usuario"):
        return None
    return dato.get("usuario", ""), dato.get("dominio", ""), dato.get("contrasena", "")


def guardar(host, usuario, dominio, contrasena):
    host = (host or "").lower()
    if not host:
        return False
    equipos = _leer()
    equipos[host] = {"usuario": usuario, "dominio": dominio, "contrasena": contrasena}
    try:
        _escribir(equipos)
        return True
    except OSError:
        log.exception("No se pudo guardar la contraseña de red")
        return False


def olvidar(host):
    equipos = _leer()
    if equipos.pop((host or "").lower(), None) is not None:
        _escribir(equipos)


def olvidar_todo():
    try:
        os.remove(rutas.RUTA_REDES)
    except FileNotFoundError:
        pass


def equipos_guardados():
    return sorted(_leer())
