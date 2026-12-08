"""Búsqueda y guardado de letras de canciones.

Busca primero un .txt junto al archivo de audio. Si no hay, puede descargar
la letra desde lrclib.net (API pública, sin clave) y guardarla como .txt
en la misma carpeta de la canción.
"""
import json
import os
import urllib.parse
import urllib.request

import threading
import time
from nucleo import registro_errores
from nucleo.utilidades import es_url

log = registro_errores.obtener("letras")

TIEMPO = 10
UA = "Linamp-advance/0.6 (https://github.com/linamp-advance)"


def _pedido(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIEMPO) as r:
        return r.read().decode("utf-8", errors="replace")


def ruta_txt(ruta_audio):
    """Ruta heredada .txt (compatibilidad)."""
    if not ruta_audio or es_url(ruta_audio):
        return None
    base, _ext = os.path.splitext(ruta_audio)
    return base + ".txt"


def ruta_lrc(ruta_audio):
    """Ruta de letra (.lrc) junto a la canción (solo archivos locales)."""
    if not ruta_audio or es_url(ruta_audio):
        return None
    base, _ext = os.path.splitext(ruta_audio)
    return base + ".lrc"


def ruta_sincronizada_existente(ruta_audio):
    """Devuelve la ruta de letra sincronizada existente (.lrc/.vtt/.srt/.ttml)."""
    if not ruta_audio or es_url(ruta_audio):
        return None
    base, _ext = os.path.splitext(ruta_audio)
    for ext in (".lrc", ".vtt", ".srt", ".ttml"):
        ruta = base + ext
        if os.path.isfile(ruta):
            return ruta
    return None


def parsear_lrc(texto):
    # Parsea LRC y devuelve lista [(ms, texto_linea), ...] ordenada.
    import re
    lineas = []
    offset_ms = 0
    for raw in (texto or "").splitlines():
        raw = raw.rstrip()
        m_offset = re.search(r"\[offset\s*:\s*([+-]?\d+)\s*\]", raw, re.IGNORECASE)
        if m_offset:
            try:
                offset_ms = int(m_offset.group(1))
            except Exception:
                offset_ms = 0
            # puede haber más contenido, pero normalmente no
        marcas = list(re.finditer(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]", raw))
        if not marcas:
            continue
        contenido = raw[marcas[-1].end():].strip()
        # ignorar metadatos tipo [ar:...]
        if re.match(r"^\[[a-zA-Z]+:.*\]$", raw.strip()) and not contenido:
            continue
        for m in marcas:
            mm = int(m.group(1))
            ss = int(m.group(2))
            frac = (m.group(3) or "0")
            if len(frac) == 1:
                ms = int(frac) * 100
            elif len(frac) == 2:
                ms = int(frac) * 10
            else:
                ms = int(frac[:3])
            total = ((mm * 60) + ss) * 1000 + ms + offset_ms
            if total < 0:
                total = 0
            lineas.append((total, contenido))
    lineas.sort(key=lambda x: x[0])
    return lineas


def _parsear_tiempo_srt_vtt(valor):
    # 00:01:23,456 | 00:01:23.456 | 01:23.456
    import re
    v = (valor or "").strip().replace(",", ".")
    m = re.match(r"(?:(\d+):)?(\d{2}):(\d{2})\.(\d{1,3})$", v)
    if not m:
        m = re.match(r"(\d{2}):(\d{2})\.(\d{1,3})$", v)
        if m:
            h = 0
            mm, ss, frac = m.group(1), m.group(2), m.group(3)
        else:
            return None
    else:
        h = int(m.group(1) or 0)
        mm, ss, frac = m.group(2), m.group(3), m.group(4)
    if len(frac) == 1: frac = frac + "00"
    elif len(frac) == 2: frac = frac + "0"
    else: frac = frac[:3]
    return ((h * 3600) + (int(mm) * 60) + int(ss)) * 1000 + int(frac)


def parsear_vtt(texto):
    import re
    lineas = []
    bloques = re.split(r"\n\s*\n", (texto or "").replace("\r\n", "\n").replace("\r", "\n"))
    for bloque in bloques:
        filas = [f for f in bloque.split("\n") if f.strip()]
        if not filas:
            continue
        if filas[0].strip().upper().startswith("WEBVTT"):
            continue
        idx_t = None
        for i, f in enumerate(filas):
            if "-->" in f:
                idx_t = i
                break
        if idx_t is None:
            continue
        m = re.match(r"\s*([0-9:.]+)\s*-->\s*([0-9:.]+)", filas[idx_t])
        if not m:
            continue
        inicio = _parsear_tiempo_srt_vtt(m.group(1))
        if inicio is None:
            continue
        texto_linea = " ".join(x.strip() for x in filas[idx_t+1:] if x.strip() and not x.strip().isdigit())
        texto_linea = re.sub(r"<[^>]+>", "", texto_linea).strip()
        if texto_linea:
            lineas.append((inicio, texto_linea))
    lineas.sort(key=lambda x: x[0])
    return lineas


def parsear_srt(texto):
    import re
    lineas = []
    bloques = re.split(r"\n\s*\n", (texto or "").replace("\r\n", "\n").replace("\r", "\n"))
    for bloque in bloques:
        filas = [f for f in bloque.split("\n") if f.strip()]
        if not filas:
            continue
        idx_t = None
        for i, f in enumerate(filas):
            if "-->" in f:
                idx_t = i
                break
        if idx_t is None:
            continue
        m = re.match(r"\s*([0-9:,.]+)\s*-->\s*([0-9:,.]+)", filas[idx_t])
        if not m:
            continue
        inicio = _parsear_tiempo_srt_vtt(m.group(1))
        if inicio is None:
            continue
        texto_linea = " ".join(x.strip() for x in filas[idx_t+1:] if x.strip())
        texto_linea = re.sub(r"<[^>]+>", "", texto_linea).strip()
        if texto_linea:
            lineas.append((inicio, texto_linea))
    lineas.sort(key=lambda x: x[0])
    return lineas


def _parsear_tiempo_ttml(valor):
    import re
    v = (valor or "").strip()
    if not v:
        return None
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)s$", v)
    if m:
        return int(float(m.group(1)) * 1000)
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)ms$", v)
    if m:
        return int(float(m.group(1)))
    m = re.match(r"^(?:(\d+):)?(\d{2}):(\d{2})(?:[\.,](\d{1,3}))?$", v)
    if m:
        h = int(m.group(1) or 0)
        mm = int(m.group(2)); ss = int(m.group(3))
        frac = (m.group(4) or "0")
        if len(frac) == 1: frac += "00"
        elif len(frac) == 2: frac += "0"
        else: frac = frac[:3]
        return ((h * 3600) + (mm * 60) + ss) * 1000 + int(frac)
    return None


def parsear_ttml(texto):
    import re
    lineas = []
    for m in re.finditer(r"<p\b([^>]*)>(.*?)</p>", texto or "", flags=re.IGNORECASE | re.DOTALL):
        attrs = m.group(1) or ""
        body = m.group(2) or ""
        bm = re.search(r'\bbegin\s*=\s*"([^"]+)"', attrs, flags=re.IGNORECASE)
        if not bm:
            bm = re.search(r"\bbegin\s*=\s*'([^']+)'", attrs, flags=re.IGNORECASE)
        if not bm:
            continue
        inicio = _parsear_tiempo_ttml(bm.group(1))
        if inicio is None:
            continue
        body = re.sub(r"<br\s*/?>", "\n", body, flags=re.IGNORECASE)
        body = re.sub(r"<[^>]+>", "", body)
        txt = " ".join(x.strip() for x in body.splitlines() if x.strip())
        txt = " ".join(txt.split())
        if txt:
            lineas.append((inicio, txt))
    lineas.sort(key=lambda x: x[0])
    return lineas


def cargar_sincronizada(ruta_audio):
    # Busca y carga letra sincronizada (.lrc/.vtt/.srt/.ttml) junto al audio.
    if not ruta_audio or es_url(ruta_audio):
        return [], None, None
    base, _ext = os.path.splitext(ruta_audio)
    candidatos = [
        (base + ".lrc", parsear_lrc),
        (base + ".vtt", parsear_vtt),
        (base + ".srt", parsear_srt),
        (base + ".ttml", parsear_ttml),
    ]
    for ruta, parser in candidatos:
        if not os.path.isfile(ruta):
            continue
        try:
            with open(ruta, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
        except OSError:
            continue
        lineas = parser(raw)
        if lineas:
            texto = "\n".join(t for _ms, t in lineas)
            return lineas, texto, ruta
        # archivo sin timestamps: devolver como texto plano
        if raw.strip():
            return [], raw, ruta
    return [], None, None


def cargar_lrc(ruta_audio):
    # Compat: devuelve (lineas_sincronizadas, texto_plano, ruta).
    lineas, texto, ruta = cargar_sincronizada(ruta_audio)
    if ruta:
        return lineas, texto, ruta
    return [], None, ruta_lrc(ruta_audio)


def cargar_local(ruta_audio):
    """Devuelve (texto, ruta) de letra local. Prefiere .lrc y cae a .txt (compat)."""
    # .lrc (puede ser sincronizado o solo texto)
    lineas, texto_lrc, ruta_lrc_arch = cargar_lrc(ruta_audio)
    if texto_lrc and ruta_lrc_arch and os.path.isfile(ruta_lrc_arch):
        return texto_lrc, ruta_lrc_arch
    # compat: .txt antiguo
    ruta = ruta_txt(ruta_audio)
    if not ruta or not os.path.isfile(ruta):
        return None, ruta_lrc_arch or ruta
    try:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            return f.read(), ruta
    except OSError:
        return None, ruta


def guardar(ruta_audio, texto):
    """Guarda la letra como .lrc junto a la canción. Devuelve la ruta o None."""
    ruta = ruta_lrc(ruta_audio)
    if not ruta:
        return None
    try:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write((texto or "").strip() + "\n")
        return ruta
    except OSError:
        log.exception("No se pudo guardar la letra en %s", ruta)
        return None


def _limpiar(texto):
    return " ".join((texto or "").split()).strip()


def _elegir_letra(item):
    if not isinstance(item, dict):
        return None, None
    plain = (item.get("plainLyrics") or "").strip()
    synced = (item.get("syncedLyrics") or "").strip()
    if plain or synced:
        return (plain or None), (synced or None)
    return None, None


def _descargar_lyrics_ovh(artista, titulo):
    # Respaldo gratuito: lyrics.ovh (solo texto plano).
    artista = _limpiar(artista)
    titulo = _limpiar(titulo)
    if not artista or not titulo:
        return None
    url = "https://api.lyrics.ovh/v1/%s/%s" % (
        urllib.parse.quote(artista, safe=""),
        urllib.parse.quote(titulo, safe=""),
    )
    try:
        datos = json.loads(_pedido(url))
        texto = (datos.get("lyrics") or "").strip()
        return texto or None
    except Exception:
        return None


def descargar(artista, titulo, duracion_s=None):
    # Descarga letra: LRCLIB (principal, con LRC sincronizado) y lyrics.ovh como respaldo.
    artista = _limpiar(artista)
    titulo = _limpiar(titulo)
    if not titulo:
        return None, None
    # 1) LRCLIB búsqueda exacta
    params = {"artist_name": artista, "track_name": titulo}
    if duracion_s:
        params["duration"] = str(int(duracion_s))
    url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(params)
    try:
        datos = json.loads(_pedido(url))
        plain, synced = _elegir_letra(datos)
        if plain or synced:
            return plain, synced
    except Exception:
        pass
    # 2) LRCLIB búsqueda por texto
    consulta = (artista + " " + titulo).strip()
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": consulta})
    try:
        resultados = json.loads(_pedido(url))
    except Exception as e:
        log.warning("No se pudo descargar la letra en LRCLIB: %s", e)
        resultados = None
    if isinstance(resultados, list):
        titulo_l = titulo.lower()
        artista_l = artista.lower()
        # preferir coincidencia de artista+titulo
        for item in resultados:
            plain, synced = _elegir_letra(item)
            if not (plain or synced):
                continue
            if artista_l and artista_l in ((item.get("artistName") or "").lower()) and titulo_l in ((item.get("trackName") or "").lower()):
                return plain, synced
        for item in resultados:
            plain, synced = _elegir_letra(item)
            if plain or synced:
                return plain, synced
    # 3) Respaldo: lyrics.ovh (solo texto plano)
    plain = _descargar_lyrics_ovh(artista, titulo)
    if plain:
        return plain, None
    return None, None


def descargar_info(artista, titulo, fuente="auto"):
    """Obtiene información de la banda/artista en un solo bloque."""
    artista = _limpiar(artista)
    titulo = _limpiar(titulo)
    fuente = (fuente or "auto").lower()
    usar_audiodb = fuente in ("auto", "theaudiodb")
    usar_wiki = fuente in ("auto", "wikipedia")

    # Prioridad: artista/banda (un solo bloque)
    if artista:
        if usar_audiodb:
            info_audiodb = _info_theaudiodb(artista, "")
            if info_audiodb.get("artista"):
                return info_audiodb["artista"]
        if usar_wiki:
            texto_artista = _resumen_wikipedia(artista, contexto=artista, tipo="artista")
            if texto_artista:
                return texto_artista
        # último intento
        if usar_wiki:
            texto = _resumen_wikipedia(artista, contexto=artista)
            if texto:
                return texto

    # Fallback: si no hay artista, intentar con título
    if titulo:
        if usar_wiki:
            texto_cancion = _resumen_cancion("", titulo)
            if texto_cancion:
                return texto_cancion
        if usar_wiki:
            texto = _resumen_wikipedia(titulo, contexto=titulo)
            if texto:
                return texto

    return None


def _info_theaudiodb(artista, titulo):
    """Consulta TheAudioDB (API pública). Devuelve dict con artista/cancion."""
    res = {"artista": None, "cancion": None}
    if not artista and not titulo:
        return res
    base = "https://www.theaudiodb.com/api/v1/json/2/"
    # artista
    if artista:
        try:
            url = base + "search.php?" + urllib.parse.urlencode({"s": artista})
            datos = json.loads(_pedido(url))
            items = datos.get("artists") or []
            if items:
                a = items[0] or {}
                bio = (a.get("strBiographyES") or a.get("strBiographyEN") or "").strip()
                nombre = (a.get("strArtist") or artista).strip()
                estilo = (a.get("strStyle") or a.get("strGenre") or "").strip()
                pais = (a.get("strCountry") or "").strip()
                extra = ", ".join(x for x in (estilo, pais) if x)
                if bio:
                    pref = f"{nombre}" + (f" ({extra})" if extra else "") + "\n"
                    res["artista"] = pref + bio
        except Exception:
            pass
    # canción (requiere artista+título para precisión)
    if artista and titulo:
        try:
            url = base + "searchtrack.php?" + urllib.parse.urlencode({"s": artista, "t": titulo})
            datos = json.loads(_pedido(url))
            items = datos.get("track") or []
            if items:
                t = items[0] or {}
                nombre_t = (t.get("strTrack") or titulo).strip()
                nombre_a = (t.get("strArtist") or artista).strip()
                album = (t.get("strAlbum") or "").strip()
                desc = (t.get("strDescriptionES") or t.get("strDescriptionEN") or "").strip()
                genero = (t.get("strGenre") or "").strip()
                anio = (t.get("intYearReleased") or "").strip()
                lineas = [f"{nombre_t} — {nombre_a}"]
                datos = [x for x in (f"Álbum: {album}" if album else "", f"Género: {genero}" if genero else "", f"Año: {anio}" if anio else "") if x]
                if datos:
                    lineas.append(" | ".join(datos))
                if desc:
                    lineas.append(desc)
                res["cancion"] = "\n".join(lineas) if len(lineas) > 1 or desc else "\n".join(lineas)
        except Exception:
            pass
    return res


def _resumen_cancion(artista, titulo):
    consultas = []
    if artista and titulo:
        consultas.extend([
            (f"{titulo} ({artista} song)", artista),
            (f"{titulo} ({artista})", artista),
            (f"{titulo} {artista} song", artista),
            (f"{titulo} canción {artista}", artista),
        ])
    if titulo:
        consultas.append((titulo, artista))
    for consulta, contexto in consultas:
        texto = _resumen_wikipedia(consulta, contexto=contexto, tipo="cancion")
        if texto:
            return texto
    return None


def _resumen_wikipedia(consulta, contexto="", tipo=None):
    consulta = (consulta or "").strip()
    if not consulta:
        return None
    contexto = _limpiar(contexto).lower()
    for lang in ("es", "en"):
        texto = _buscar_wikipedia(consulta, lang=lang, contexto=contexto, tipo=tipo)
        if texto:
            return texto
    return None


def _puntaje_resultado(titulo, extracto, descripcion, contexto, tipo):
    t = (titulo or "").lower()
    e = (extracto or "").lower()
    d = (descripcion or "").lower()
    texto = " ".join((t, d, e))
    puntaje = 0
    if contexto:
        if contexto in texto:
            puntaje += 8
        else:
            if tipo == "cancion":
                puntaje -= 6
    if tipo == "cancion":
        if any(p in texto for p in ("song", "canción", "sencillo", "single", "tema musical")):
            puntaje += 4
        if any(p in texto for p in ("album", "álbum")):
            puntaje -= 1
    if tipo == "artista":
        if any(p in texto for p in ("band", "banda", "singer", "cantante", "musician", "músico", "rapper", "grupo")):
            puntaje += 4
        if any(p in texto for p in ("song", "canción", "sencillo", "single")):
            puntaje -= 2
    return puntaje


def _buscar_wikipedia(consulta, lang="es", contexto="", tipo=None):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    params = {"action": "query", "list": "search", "srsearch": consulta, "format": "json", "srlimit": 5}
    url = api + "?" + urllib.parse.urlencode(params)
    try:
        datos = json.loads(_pedido(url))
        items = datos.get("query", {}).get("search", [])
    except Exception:
        return None
    mejor = None
    mejor_puntaje = -999
    for item in items or []:
        if not isinstance(item, dict):
            continue
        titulo = item.get("title")
        if not titulo:
            continue
        try:
            url2 = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(titulo.replace(" ", "_"))
            datos2 = json.loads(_pedido(url2))
        except Exception:
            continue
        if not isinstance(datos2, dict) or datos2.get("type") == "disambiguation":
            continue
        extracto = (datos2.get("extract") or "").strip()
        if not extracto:
            continue
        descripcion = (datos2.get("description") or "").strip()
        puntaje = _puntaje_resultado(titulo, extracto, descripcion, contexto, tipo)
        if puntaje > mejor_puntaje:
            mejor_puntaje = puntaje
            mejor = extracto
    if tipo == "cancion" and contexto and mejor_puntaje < 2:
        return None
    return mejor


# --- descarga en segundo plano -------------------------------------------------
class PrefetchLetras:
    def __init__(self, estado_cb=None):
        self._cola = []
        self._visto = set()
        self._lock = threading.Lock()
        self._evento = threading.Event()
        self._activo = False
        self._estado_cb = estado_cb
        self._thread = None

    def iniciar(self):
        if self._thread and self._thread.is_alive():
            return
        self._activo = True
        self._thread = threading.Thread(target=self._bucle, name="letras-prefetch", daemon=True)
        self._thread.start()

    def detener(self):
        self._activo = False
        self._evento.set()

    def encolar(self, pistas, prioridad=False):
        if not pistas:
            return
        with self._lock:
            nuevos = []
            for p in pistas:
                if not isinstance(p, dict):
                    continue
                ruta = p.get("ruta") or ""
                if not ruta or es_url(ruta):
                    continue
                # ya existe letra local
                if ruta_sincronizada_existente(ruta) or (ruta_lrc(ruta) and os.path.isfile(ruta_lrc(ruta))):
                    self._visto.add(ruta)
                    continue
                titulo = _limpiar(p.get("titulo") or "")
                if not titulo:
                    continue
                item = {
                    "ruta": ruta,
                    "titulo": titulo,
                    "artista": _limpiar(p.get("artista") or ""),
                    "duracion": p.get("duracion") or 0,
                }
                if prioridad:
                    # quitar si ya estaba en cola para reinsertar al frente
                    if ruta in self._visto:
                        self._cola = [x for x in self._cola if x.get("ruta") != ruta]
                    self._visto.add(ruta)
                    nuevos.append(item)
                else:
                    if ruta in self._visto:
                        continue
                    self._visto.add(ruta)
                    nuevos.append(item)
            if not nuevos:
                pass
            elif prioridad:
                # mantener orden relativo de 'nuevos' y ponerlos al frente
                self._cola = nuevos + self._cola
            else:
                self._cola.extend(nuevos)
        self._evento.set()

    def pendientes(self):
        with self._lock:
            return len(self._cola)

    def _siguiente(self):
        with self._lock:
            if not self._cola:
                return None
            return self._cola.pop(0)

    def _bucle(self):
        while self._activo:
            item = self._siguiente()
            if not item:
                self._evento.wait(timeout=2)
                self._evento.clear()
                continue
            try:
                ruta = item["ruta"]
                # doble chequeo
                if ruta_sincronizada_existente(ruta) or (ruta_lrc(ruta) and os.path.isfile(ruta_lrc(ruta))):
                    continue
                plain, synced = descargar(item.get("artista"), item.get("titulo"), item.get("duracion"))
                if plain or synced:
                    guardar(ruta, synced or plain)
                    log.info("Letra descargada en segundo plano: %s", os.path.basename(ruta))
                    if self._estado_cb:
                        try:
                            self._estado_cb(item, True)
                        except Exception:
                            pass
                else:
                    if self._estado_cb:
                        try:
                            self._estado_cb(item, False)
                        except Exception:
                            pass
            except Exception:
                log.debug("Fallo prefetch letra", exc_info=True)
            # pausa para no abusar de APIs
            time.sleep(1.5)
