"""Cuadros de diálogo compartidos por los módulos: por ahora, las propiedades de una o varias canciones."""
import os
import tkinter as tk
from tkinter import ttk

from nucleo.utilidades import es_url, formato_bytes, formato_segundos


def tamano_pista(pista):
    """Tamaño en bytes: el guardado en la biblioteca o, si no hay, el del archivo."""
    if pista.get("tamano"):
        return int(pista["tamano"])
    ruta = pista.get("ruta", "")
    try:
        return os.path.getsize(ruta) if ruta and not es_url(ruta) else 0
    except OSError:
        return 0


def _calidad(pista):
    partes = []
    if pista.get("bitrate"):
        partes.append("%d kbps" % pista["bitrate"])
    if pista.get("frecuencia"):
        partes.append("%d kHz" % pista["frecuencia"])
    if pista.get("canales"):
        partes.append({1: "mono", 2: "estéreo"}.get(pista["canales"], "%d canales" % pista["canales"]))
    return " · ".join(partes)


def datos_propiedades(pistas):
    """[(etiqueta, valor)] para mostrar: los datos de una canción, o un resumen si son varias."""
    if not pistas:
        return []
    if len(pistas) > 1:
        octetos = sum(tamano_pista(p) for p in pistas)
        artistas = {p.get("artista") for p in pistas if p.get("artista")}
        albumes = {p.get("album") for p in pistas if p.get("album")}
        carpetas = {os.path.dirname(p.get("ruta", "")) for p in pistas if not es_url(p.get("ruta", ""))}
        filas = [("Canciones seleccionadas", str(len(pistas))),
                 ("Duración total", formato_segundos(sum(p.get("duracion") or 0 for p in pistas))),
                 ("Tamaño total", formato_bytes(octetos) if octetos else "—"),
                 ("Artistas", str(len(artistas))), ("Álbumes", str(len(albumes)))]
        if len(carpetas) == 1:
            filas.append(("Carpeta", next(iter(carpetas))))
        return filas
    p = pistas[0]
    ruta = p.get("ruta", "")
    octetos = tamano_pista(p)
    filas = [("Título", p.get("titulo") or "—"), ("Artista", p.get("artista") or "—"),
             ("Álbum", p.get("album") or "—"), ("Género", p.get("genero") or "—"),
             ("Año", str(p["anio"]) if p.get("anio") else "—"),
             ("Nº de pista", str(p["pista"]) if p.get("pista") else "—"),
             ("Duración", formato_segundos(p["duracion"]) if p.get("duracion") else "—")]
    if _calidad(p):
        filas.append(("Calidad", _calidad(p)))
    filas.append(("Tamaño", formato_bytes(octetos) if octetos else "—"))
    if es_url(ruta):
        filas.append(("Dirección", ruta))
    else:
        filas.append(("Formato", os.path.splitext(ruta)[1].lstrip(".").upper() or "—"))
        filas.append(("Carpeta", os.path.dirname(ruta)))
        filas.append(("Archivo", os.path.basename(ruta)))
    return filas


def mostrar_propiedades(padre, pistas):
    """Ventana «Propiedades» de las canciones dadas."""
    filas = datos_propiedades(pistas)
    if not filas:
        return None
    ventana = tk.Toplevel(padre)
    ventana.title("Propiedades" if len(pistas) == 1 else "Propiedades de %d canciones" % len(pistas))
    ventana.transient(padre.winfo_toplevel())
    ventana.resizable(False, False)
    marco = ttk.Frame(ventana, padding=14)
    marco.grid()
    for fila, (etiqueta, valor) in enumerate(filas):
        ttk.Label(marco, text=etiqueta + ":", style="Suave.TLabel").grid(row=fila, column=0, sticky="ne", pady=2)
        ttk.Label(marco, text=valor, wraplength=380, justify="left").grid(row=fila, column=1, sticky="w",
                                                                         padx=(10, 0), pady=2)
    botones = ttk.Frame(marco)
    botones.grid(row=len(filas), column=0, columnspan=2, sticky="e", pady=(12, 0))

    def copiar():
        ventana.clipboard_clear()
        ventana.clipboard_append("\n".join(p.get("ruta", "") for p in pistas))

    ttk.Button(botones, text="Copiar ruta", command=copiar).pack(side="left", padx=(0, 6))
    ttk.Button(botones, text="Cerrar", command=ventana.destroy).pack(side="left")
    ventana.bind("<Escape>", lambda e: ventana.destroy())
    return ventana
