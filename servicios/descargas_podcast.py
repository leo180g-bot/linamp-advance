"""Descargas de episodios de podcast."""
import json
import os
import threading
import urllib.request
from nucleo import rutas

RUTA_MAPA = os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "podcast_descargas.json")
DIR_DESCARGAS = os.path.join(os.path.expanduser("~"), "Podcasts", "Linamp")


def _cargar():
    try:
        with open(RUTA_MAPA, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _guardar(data):
    try:
        os.makedirs(os.path.dirname(RUTA_MAPA), exist_ok=True)
        tmp = RUTA_MAPA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, RUTA_MAPA)
    except Exception:
        pass


def ruta_local(url):
    info = _cargar().get(url) or {}
    ruta = info.get("ruta", "")
    if ruta and os.path.isfile(ruta):
        return ruta
    return ""


def registrar(url, ruta, titulo=""):
    data = _cargar()
    data[url] = {"ruta": ruta, "titulo": titulo}
    _guardar(data)


def _nombre_archivo(url, titulo):
    base = "".join(c for c in (titulo or "episodio") if c.isalnum() or c in " -_().").strip() or "episodio"
    base = base[:80].strip()
    # extensión desde url
    ext = os.path.splitext(url.split("?")[0].split("#")[0])[1].lower()
    if ext not in (".mp3", ".m4a", ".ogg", ".opus", ".aac", ".wav", ".mp4"):
        ext = ".mp3"
    return base + ext



def listar():
    data = _cargar()
    res = []
    for url, info in data.items():
        if not isinstance(info, dict):
            continue
        ruta = info.get("ruta", "")
        if ruta and os.path.isfile(ruta):
            res.append({"url": url, "ruta": ruta, "titulo": info.get("titulo", "")})
    return res


def eliminar(url):
    data = _cargar()
    info = data.pop(url, None)
    _guardar(data)
    ruta = (info or {}).get("ruta", "") if isinstance(info, dict) else ""
    if ruta and os.path.isfile(ruta):
        try:
            os.remove(ruta)
        except Exception:
            pass
    return bool(ruta)


def limpiar_escuchados(obtener_progreso):
    # obtener_progreso(url) -> dict progreso
    data = _cargar()
    borrados = 0
    for url in list(data.keys()):
        prog = {}
        try:
            prog = obtener_progreso(url) or {}
        except Exception:
            prog = {}
        if prog.get("escuchado"):
            info = data.pop(url, None)
            ruta = (info or {}).get("ruta", "") if isinstance(info, dict) else ""
            if ruta and os.path.isfile(ruta):
                try:
                    os.remove(ruta)
                    borrados += 1
                except Exception:
                    pass
    _guardar(data)
    return borrados


def descargar(url, titulo, al_terminar=None, al_error=None):
    def trabajo():
        try:
            os.makedirs(DIR_DESCARGAS, exist_ok=True)
            nombre = _nombre_archivo(url, titulo)
            destino = os.path.join(DIR_DESCARGAS, nombre)
            # evitar sobreescribir
            if os.path.exists(destino):
                raiz, ext = os.path.splitext(destino)
                n = 2
                while os.path.exists(destino):
                    destino = "%s (%d)%s" % (raiz, n, ext)
                    n += 1
            req = urllib.request.Request(url, headers={"User-Agent": "Linamp-advance/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r, open(destino, "wb") as f:
                while True:
                    bloque = r.read(256 * 1024)
                    if not bloque:
                        break
                    f.write(bloque)
            registrar(url, destino, titulo)
            if al_terminar:
                al_terminar(url, destino)
        except Exception as e:
            try:
                if 'destino' in locals() and os.path.exists(destino) and os.path.getsize(destino) == 0:
                    os.remove(destino)
            except Exception:
                pass
            if al_error:
                al_error(url, str(e))
    threading.Thread(target=trabajo, name="podcast-descarga", daemon=True).start()
