"""Búsqueda de metadatos y carátulas en internet (MusicBrainz / Cover Art Archive / iTunes fallback)."""
import json
import urllib.parse
import urllib.request

from nucleo import registro_errores

log = registro_errores.obtener("metadatos")
UA = "Linamp-advance/7.0 (https://github.com/leo180g-bot/linamp-advance)"
TIMEOUT = 10


def _get(url, headers=None, binary=False):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", errors="replace")


def buscar_musicbrainz(artista="", titulo="", limite=8):
    artista = (artista or "").strip()
    titulo = (titulo or "").strip()
    if not artista and not titulo:
        return []
    partes = []
    if titulo:
        partes.append('recording:"%s"' % titulo.replace('"', ""))
    if artista:
        partes.append('artist:"%s"' % artista.replace('"', ""))
    q = " AND ".join(partes)
    url = "https://musicbrainz.org/ws/2/recording/?" + urllib.parse.urlencode({
        "query": q,
        "fmt": "json",
        "limit": str(max(1, min(20, limite))),
    })
    try:
        data = json.loads(_get(url))
    except Exception as e:
        log.warning("MusicBrainz no respondió: %s", e)
        return []
    res = []
    for rec in (data.get("recordings") or []):
        titulo_r = rec.get("title") or ""
        artista_r = ""
        credits = rec.get("artist-credit") or []
        if credits:
            artista_r = "".join((c.get("name") or "") + (c.get("joinphrase") or "") for c in credits)
        release = None
        releases = rec.get("releases") or []
        if releases:
            release = releases[0]
        album = (release or {}).get("title") or ""
        anio = ""
        date = (release or {}).get("date") or rec.get("first-release-date") or ""
        if date:
            anio = date[:4]
        pista = ""
        mbid_release = (release or {}).get("id") or ""
        try:
            media = (release or {}).get("media") or []
            if media:
                tracks = media[0].get("track") or []
                if tracks:
                    pista = str(tracks[0].get("number") or "")
        except Exception:
            pista = ""
        genero = ""
        tags = rec.get("tags") or []
        if tags:
            tags = sorted(tags, key=lambda x: int(x.get("count") or 0), reverse=True)
            genero = tags[0].get("name") or ""
        res.append({
            "titulo": titulo_r,
            "artista": artista_r,
            "album": album,
            "anio": anio,
            "pista": pista,
            "genero": genero,
            "mbid_release": mbid_release,
        })
    return res


def descargar_caratula(mbid_release="", artista="", album=""):
    # 1) Cover Art Archive por release MBID
    if mbid_release:
        url = f"https://coverartarchive.org/release/{urllib.parse.quote(mbid_release)}/front-500"
        try:
            data = _get(url, binary=True)
            if data and len(data) > 1000:
                mime = "image/jpeg"
                if data[:8].startswith(b"\x89PNG"):
                    mime = "image/png"
                return data, mime
        except Exception:
            pass
        # intentar info JSON
        try:
            info = json.loads(_get(f"https://coverartarchive.org/release/{urllib.parse.quote(mbid_release)}"))
            images = info.get("images") or []
            front = None
            for img in images:
                if img.get("front"):
                    front = img
                    break
            img = front or (images[0] if images else None)
            if img:
                u = ((img.get("thumbnails") or {}).get("500") or (img.get("thumbnails") or {}).get("large") or img.get("image"))
                if u:
                    data = _get(u, binary=True)
                    if data and len(data) > 1000:
                        mime = "image/png" if data[:8].startswith(b"\x89PNG") else "image/jpeg"
                        return data, mime
        except Exception:
            pass
    # 2) iTunes Search fallback (sin clave)
    if artista or album:
        term = ((artista or "") + " " + (album or "")).strip()
        try:
            url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": term, "media": "music", "entity": "album", "limit": "1"})
            data = json.loads(_get(url))
            results = data.get("results") or []
            if results:
                art = results[0].get("artworkUrl100") or ""
                art = art.replace("100x100bb", "600x600bb")
                if art:
                    img = _get(art, binary=True)
                    if img and len(img) > 1000:
                        mime = "image/png" if img[:8].startswith(b"\x89PNG") else "image/jpeg"
                        return img, mime
        except Exception:
            pass
    return None, None
