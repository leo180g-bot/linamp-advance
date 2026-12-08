"""Listas M3U / M3U8 / PLS, enlaces de radio y carpetas fuera de la biblioteca.

Todo lo de aquí es independiente de la interfaz (se puede probar sin pantalla).
"""
import os
import re
import urllib.request
from urllib.parse import unquote, urljoin, urlsplit

from nucleo import registro_errores
from nucleo.utilidades import es_url, titulo_desde_ruta
from servicios import etiquetas

log = registro_errores.obtener("listas")

EXTENSIONES_LISTA = (".m3u", ".m3u8", ".pls", ".xspf")
LIMITE_DESCARGA = 1024 * 1024  # 1 MB: una lista de radios no pesa más
LIMITE_DESCARGA_PODCAST = 10 * 1024 * 1024  # 10 MB: feeds de podcast pueden ser grandes
TIEMPO_DESCARGA = 8            # segundos
_EXTINF = re.compile(r"^#EXTINF:\s*(-?\d+(?:\.\d+)?)[^,]*,(.*)$")
_PLS = re.compile(r"^(File|Title|Length)(\d+)\s*=\s*(.*)$", re.IGNORECASE)


def es_lista(ruta_o_url):
    """¿Termina en .m3u, .m3u8 o .pls? (ignora los parámetros de un enlace)"""
    texto = urlsplit(ruta_o_url).path if es_url(ruta_o_url) else ruta_o_url
    return texto.lower().endswith(EXTENSIONES_LISTA)


def decodificar(datos):
    """Las .m3u8 son UTF-8; las .m3u viejas suelen estar en Windows-1252."""
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return datos.decode("cp1252", errors="replace")


def es_hls(texto):
    """Una .m3u8 con etiquetas #EXT-X- no es una lista de canciones sino una transmisión HLS."""
    return "#EXT-X-" in texto


def _resolver(entrada, base):
    """Convierte una entrada de lista en ruta de archivo o enlace utilizable."""
    entrada = entrada.strip()
    if not entrada:
        return None
    if es_url(entrada):
        if entrada.lower().startswith("file://"):
            return unquote(urlsplit(entrada).path)
        return entrada
    if base and es_url(base):
        return urljoin(base, entrada)
    entrada = entrada.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", entrada):
        return entrada  # unidad de Windows (C:\...): no se puede resolver aquí
    if os.path.isabs(entrada):
        return os.path.normpath(entrada)
    return os.path.normpath(os.path.join(base, entrada)) if base else entrada


def leer_m3u(texto, base=None):
    """Entradas [{'ruta', 'titulo', 'duracion'}] de un M3U/M3U8.

    base: carpeta de la lista (para rutas relativas) o su enlace (si se descargó).
    """
    entradas = []
    titulo, duracion = "", 0.0
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.startswith("#"):
            m = _EXTINF.match(linea)
            if m:
                duracion = max(0.0, float(m.group(1)))
                titulo = m.group(2).strip()
            continue
        ruta = _resolver(linea, base)
        if ruta:
            entradas.append({"ruta": ruta, "titulo": titulo or titulo_desde_ruta(ruta),
                             "duracion": duracion})
        titulo, duracion = "", 0.0
    return entradas


def leer_pls(texto, base=None):
    campos = {}
    for linea in texto.splitlines():
        m = _PLS.match(linea.strip())
        if m:
            campos.setdefault(int(m.group(2)), {})[m.group(1).lower()] = m.group(3).strip()
    entradas = []
    for numero in sorted(campos):
        datos = campos[numero]
        ruta = _resolver(datos.get("file", ""), base)
        if ruta:
            try:
                duracion = max(0.0, float(datos.get("length", 0)))
            except ValueError:
                duracion = 0.0
            entradas.append({"ruta": ruta, "titulo": datos.get("title") or titulo_desde_ruta(ruta),
                             "duracion": duracion})
    return entradas


def _ruta_desde_location(location, base=None):
    location = (location or "").strip()
    if not location:
        return None
    # XSPF suele usar file:// URI; también puede traer rutas/URLs.
    if location.lower().startswith("file://"):
        ruta = unquote(urlsplit(location).path)
        # En Windows file:///C:/... deja /C:/...
        if re.match(r"^/[A-Za-z]:/", ruta):
            ruta = ruta[1:]
        return ruta
    return _resolver(location, base)


def _location_xspf(ruta):
    if es_url(ruta):
        if ruta.lower().startswith("file://"):
            return ruta
        return ruta
    ruta_abs = os.path.abspath(ruta)
    # file:///ruta (o file:///C:/ruta)
    if re.match(r"^[A-Za-z]:[\\/]", ruta_abs):
        ruta_abs = ruta_abs.replace("\\", "/")
        return "file:///" + ruta_abs
    return "file://" + ruta_abs.replace("\\", "/")


def leer_xspf(texto, base=None):
    import xml.etree.ElementTree as ET
    raiz = ET.fromstring(texto)
    ns = {"x": "http://xspf.org/ns/0/"}
    pistas = raiz.findall(".//x:track", ns)
    if not pistas:
        # algunos archivos vienen sin namespace
        pistas = raiz.findall(".//track")
    entradas = []
    for t in pistas:
        def txt(tag):
            el = t.find("x:" + tag, ns)
            if el is None:
                el = t.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        location = txt("location")
        ruta = _ruta_desde_location(location, base)
        if not ruta:
            continue
        dur = 0.0
        dur_txt = txt("duration")
        if dur_txt:
            try:
                # XSPF usa milisegundos
                dur = max(0.0, float(dur_txt) / 1000.0)
            except Exception:
                dur = 0.0
        entradas.append({
            "ruta": ruta,
            "titulo": txt("title") or titulo_desde_ruta(ruta),
            "artista": txt("creator"),
            "album": txt("album"),
            "duracion": dur,
        })
    return entradas


def escribir_xspf(ruta, pistas):
    import xml.etree.ElementTree as ET
    ET.register_namespace("", "http://xspf.org/ns/0/")
    raiz = ET.Element("{http://xspf.org/ns/0/}playlist", version="1")
    titulo = ET.SubElement(raiz, "{http://xspf.org/ns/0/}title")
    titulo.text = "Linamp advance playlist"
    tl = ET.SubElement(raiz, "{http://xspf.org/ns/0/}trackList")
    for p in pistas:
        tr = ET.SubElement(tl, "{http://xspf.org/ns/0/}track")
        loc = ET.SubElement(tr, "{http://xspf.org/ns/0/}location")
        loc.text = _location_xspf(p.get("ruta", ""))
        nombre = (p.get("titulo") or titulo_desde_ruta(p.get("ruta", ""))).strip()
        if nombre:
            e = ET.SubElement(tr, "{http://xspf.org/ns/0/}title"); e.text = nombre
        if p.get("artista"):
            e = ET.SubElement(tr, "{http://xspf.org/ns/0/}creator"); e.text = str(p["artista"])
        if p.get("album"):
            e = ET.SubElement(tr, "{http://xspf.org/ns/0/}album"); e.text = str(p["album"])
        dur = int(float(p.get("duracion") or 0) * 1000)
        if dur > 0:
            e = ET.SubElement(tr, "{http://xspf.org/ns/0/}duration"); e.text = str(dur)
    ET.ElementTree(raiz).write(ruta, encoding="utf-8", xml_declaration=True)


def leer_texto_lista(texto, nombre, base=None):
    nombre_l = urlsplit(nombre).path.lower() if es_url(nombre) else nombre.lower()
    if nombre_l.endswith(".pls"):
        return leer_pls(texto, base)
    if nombre_l.endswith(".xspf"):
        return leer_xspf(texto, base)
    return leer_m3u(texto, base)


def leer_lista_archivo(ruta):
    """Lee un .m3u / .m3u8 / .pls del disco."""
    with open(ruta, "rb") as archivo:
        texto = decodificar(archivo.read(LIMITE_DESCARGA + 1))
    return leer_texto_lista(texto, ruta, base=os.path.dirname(os.path.abspath(ruta)))


def descargar(url, tiempo=TIEMPO_DESCARGA, limite=LIMITE_DESCARGA):
    peticion = urllib.request.Request(url, headers={"User-Agent": "Linamp-advance/0.3"})
    with urllib.request.urlopen(peticion, timeout=tiempo) as respuesta:
        datos = respuesta.read(limite + 1)
    if len(datos) > limite:
        raise ValueError("la lista es demasiado grande")
    return datos


def resolver_enlace(url):
    """Devuelve (entradas, aviso) para un enlace escrito por el usuario.

    - Enlace normal (radio, smb://, ftp://...): se reproduce tal cual.
    - http(s) a una lista .m3u/.m3u8/.pls: se descarga y se abren sus entradas.
    - .m3u8 de tipo HLS (transmisión en vivo): se reproduce el enlace tal cual.
    """
    url = url.strip()
    if not es_url(url):
        raise ValueError("No parece un enlace: debe empezar por http://, https://, smb://, ftp://...")
    directo = [{"ruta": url, "titulo": titulo_desde_ruta(url), "duracion": 0.0}]
    if not (es_lista(url) and urlsplit(url).scheme.lower() in ("http", "https")):
        return directo, ""
    try:
        texto = decodificar(descargar(url))
    except Exception as error:
        return directo, "No se pudo descargar la lista (%s); se intentará reproducir el enlace tal cual." % error
    if es_hls(texto):
        return directo, ""
    entradas = leer_texto_lista(texto, url, base=url)
    if not entradas:
        return directo, "La lista no tiene entradas; se intentará reproducir el enlace tal cual."
    return entradas, ""


def clave_natural(texto):
    """Orden 'humano': pista2 antes que pista10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", texto)]


def explorar_carpeta(carpeta):
    """Archivos de audio de una carpeta y sus subcarpetas, sin tocar la biblioteca."""
    encontrados = []
    for directorio, subcarpetas, archivos in os.walk(carpeta):
        subcarpetas[:] = [s for s in subcarpetas if not s.startswith(".")]
        for nombre in archivos:
            if not nombre.startswith(".") and nombre.lower().endswith(etiquetas.EXTENSIONES):
                encontrados.append(os.path.join(directorio, nombre))
    return sorted(encontrados, key=clave_natural)


def escribir_m3u8(ruta, pistas):
    """Guarda una lista de pistas (diccionarios) como M3U8 en UTF-8."""
    lineas = ["#EXTM3U"]
    for p in pistas:
        nombre = p["titulo"]
        if p.get("artista"):
            nombre = "%s - %s" % (p["artista"], p["titulo"])
        duracion = int(p["duracion"]) if (p.get("duracion") or 0) > 0 else -1
        lineas.append("#EXTINF:%d,%s" % (duracion, nombre.replace("\n", " ")))
        lineas.append(p["ruta"])
    with open(ruta, "w", encoding="utf-8", newline="\n") as archivo:
        archivo.write("\n".join(lineas) + "\n")

def resolver_podcast(url):
    """Descarga un feed RSS de podcast y devuelve (episodios, aviso)."""
    import xml.etree.ElementTree as ET
    datos = descargar(url, tiempo=15, limite=LIMITE_DESCARGA_PODCAST)
    try:
        raiz = ET.fromstring(datos)
    except Exception:
        texto = decodificar(datos)
        raiz = ET.fromstring(texto.encode("utf-8", errors="ignore"))
    canal = raiz.find("channel")
    if canal is None:
        canal = raiz.find(".//{*}channel")
    if canal is None:
        canal = raiz
    titulo_feed = ""
    for tag in ("title", "{*}title"):
        el = canal.find(tag)
        if el is not None and (el.text or "").strip():
            titulo_feed = el.text.strip()
            break
    episodios = []
    for item in canal.findall("item") + canal.findall(".//{*}item") + canal.findall(".//{*}entry"):
        titulo = ""
        for tag in ("title", "{*}title"):
            el = item.find(tag)
            if el is not None and (el.text or "").strip():
                titulo = el.text.strip()
                break
        enclosure = item.find("enclosure")
        if enclosure is None:
            enclosure = item.find(".//{*}enclosure")
        ruta = ""
        if enclosure is not None:
            ruta = (enclosure.get("url") or "").strip()
        if not ruta:
            for link in item.findall("link") + item.findall(".//{*}link"):
                href = (link.get("href") or link.text or "").strip()
                rel = (link.get("rel") or "alternate").strip()
                tipo = (link.get("type") or "").strip()
                if href and (tipo.startswith("audio") or rel == "enclosure" or href.lower().endswith((".mp3", ".m4a", ".ogg", ".opus", ".aac", ".wav"))):
                    ruta = href
                    break
            if not ruta:
                for link in item.findall("link") + item.findall(".//{*}link"):
                    href = (link.get("href") or link.text or "").strip()
                    if href.startswith("http"):
                        ruta = href
                        break
        if not ruta:
            continue
        dur = 0
        for tag in ("{*}duration", "duration", "itunes:duration"):
            el = item.find(tag)
            if el is not None and (el.text or "").strip():
                dur = _parsear_duracion(el.text.strip())
                break
        episodios.append({"ruta": ruta, "titulo": titulo or ruta, "duracion": dur, "feed_titulo": titulo_feed})
    vistos = set(); unicos = []
    for e in episodios:
        if e["ruta"] in vistos:
            continue
        vistos.add(e["ruta"]); unicos.append(e)
    aviso = "" if unicos else "El feed no contiene episodios de audio."
    return unicos, aviso


def _parsear_duracion(texto):
    try:
        partes = [int(float(p)) for p in texto.split(":")]
        if len(partes) == 3:
            return partes[0]*3600 + partes[1]*60 + partes[2]
        if len(partes) == 2:
            return partes[0]*60 + partes[1]
        if len(partes) == 1:
            return partes[0]
    except Exception:
        pass
    return 0
