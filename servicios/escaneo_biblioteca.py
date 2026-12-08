"""Recorre la carpeta de música y mantiene la base de datos al día.

Es incremental: solo lee las etiquetas de archivos nuevos o modificados,
y quita de la biblioteca los que ya no existen.
"""
import os
import time

from nucleo import registro_errores
from servicios import etiquetas

log = registro_errores.obtener("escaneo")

TAMANO_LOTE = 50


def listar_archivos(carpeta):
    for directorio, subdirectorios, archivos in os.walk(carpeta):
        subdirectorios.sort()
        for nombre in sorted(archivos):
            if nombre.startswith("."):
                continue
            if nombre.lower().endswith(etiquetas.EXTENSIONES):
                yield os.path.join(directorio, nombre)


def escanear(carpeta, db, progreso=None):
    resumen = {"nuevos": 0, "actualizados": 0, "eliminados": 0, "total": 0}
    if not os.path.isdir(carpeta):
        resumen["error"] = "La carpeta no existe: %s" % carpeta
        log.warning(resumen["error"])
        return resumen

    conocidos = db.mtimes_conocidos()
    hay_lector = etiquetas.mutagen_disponible()
    primera_vez = not conocidos
    encontrados, pendientes = set(), []
    for ruta in listar_archivos(carpeta):
        try:
            mtime = os.path.getmtime(ruta)
        except OSError:
            log.warning("No se pudo acceder a %s", ruta)
            continue
        encontrados.add(ruta)
        previo = conocidos.get(ruta)  # (mtime, etiquetas leídas)
        # Se relee si es nueva, si cambió, o si se guardó sin etiquetas y ahora hay lector.
        if previo is None or previo[0] != mtime or (hay_lector and not previo[1]):
            pendientes.append((ruta, mtime))

    lote = []
    for hechos, (ruta, mtime) in enumerate(pendientes, 1):
        datos = etiquetas.leer(ruta)
        if ruta in conocidos:
            resumen["actualizados"] += 1
        else:
            resumen["nuevos"] += 1
        # Primer escaneo: la fecha del archivo; después: el momento en que se detecta.
        try:
            tamano = os.path.getsize(ruta)
        except OSError:
            tamano = 0
        datos.update(ruta=ruta, mtime=mtime, tamano=tamano,
                     agregado=mtime if primera_vez else time.time())
        lote.append(datos)
        if len(lote) >= TAMANO_LOTE or hechos == len(pendientes):
            db.guardar_pistas(lote)
            lote = []
        if progreso:
            progreso(hechos, len(pendientes))

    ausentes = [r for r in conocidos if r not in encontrados]
    if ausentes:
        db.eliminar(ausentes)
    resumen["eliminados"] = len(ausentes)
    resumen["total"] = len(encontrados)
    log.info("Escaneo: %(nuevos)d nuevas, %(actualizados)d actualizadas, "
             "%(eliminados)d eliminadas, %(total)d en total", resumen)
    return resumen
