"""Funciones pequeñas compartidas."""
import os
import re
from urllib.parse import unquote, urlsplit

_PATRON_URL = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*://")


def formato_segundos(segundos):
    segundos = int(max(0, segundos or 0))
    horas, resto = divmod(segundos, 3600)
    minutos, segundos = divmod(resto, 60)
    if horas:
        return "%d:%02d:%02d" % (horas, minutos, segundos)
    return "%d:%02d" % (minutos, segundos)


def formato_tiempo(milisegundos):
    return formato_segundos(max(0, milisegundos or 0) // 1000)


def es_url(ruta):
    """True para http://, https://, smb://, ftp://, rtsp://... (no para rutas de archivo)."""
    return bool(_PATRON_URL.match(ruta or ""))


def titulo_desde_ruta(ruta):
    """Título provisional: nombre del archivo, o servidor/última parte del enlace."""
    if es_url(ruta):
        partes = urlsplit(ruta)
        servidor = partes.netloc.split("@")[-1]  # sin usuario ni clave
        ultimo = unquote(partes.path.rstrip("/").rsplit("/", 1)[-1])
        return servidor + "/" + ultimo if ultimo else servidor
    return os.path.splitext(os.path.basename(ruta))[0]


def duracion_texto(pista):
    """Duración para mostrar en las listas; las transmisiones en línea no tienen."""
    if (pista.get("duracion") or 0) > 0:
        return formato_segundos(pista["duracion"])
    return "en vivo" if es_url(pista.get("ruta", "")) else ""


def formato_bytes(n):
    """1536 -> '1,5 KB'"""
    n = float(n or 0)
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024 or unidad == "GB":
            return ("%d %s" % (n, unidad)) if unidad == "B" else ("%.1f %s" % (n, unidad)).replace(".", ",")
        n /= 1024
