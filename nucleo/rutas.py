"""Rutas fijas donde Linamp advance guarda los datos del usuario."""
import os

DIRECTORIO = os.path.join(os.path.expanduser("~"), ".config", "linamp-advance")
RUTA_CONFIG = os.path.join(DIRECTORIO, "config.json")
RUTA_DB = os.path.join(DIRECTORIO, "biblioteca.db")
RUTA_LOG = os.path.join(DIRECTORIO, "linamp.log")
RUTA_LISTA = os.path.join(DIRECTORIO, "lista.json")  # lista de reproducción guardada
RUTA_REDES = os.path.join(DIRECTORIO, "redes.json")  # contraseñas de red guardadas por el usuario
