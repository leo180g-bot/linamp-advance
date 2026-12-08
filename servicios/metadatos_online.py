"""Búsqueda de metadatos y carátulas en internet (MusicBrainz + Cover Art Archive + TheAudioDB)."""
import json
import urllib.parse
import urllib.request

from nucleo import registro_errores

log = registro_errores.obtener("metadatos_online")

UA = "Linamp-advance/7.0 (https://github.com/leo180g-bot/linamp-advance)"
TIEMPO = 12


def _get(url, headers=None, binary=False):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=TIEMPO) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", errors="replace")


def buscar_musicbrainz(artista, titulo, limite=8):
    artista = (artista or "").strip()
    titulo = (titulo or "").strip()
    if not titulo and not artista:
        return []
    partes = []
    if titulo:
        partes.append(f'recording:"{titulo}"')
    if artista:
        partes.append(f'artist:"{artista}"')
    query = " AND ".join(partes) if partes else titulo or artista
    url = "https://musicbrainz.org/ws/2/recording/?" + urllib.parse.urlencode({
        "query": query,
        "fmt": "json",
        "limit": str(limite),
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
        if release and (release.get("media") or []):
            media = release["media"][0]
            tracks = media.get("track") or []
            if tracks:
                pista = str(tracks[0].get("number") or "")
            elif media.get("track-offset") is not None:
                pista = str(int(media.get("track-offset")) + 1)
        genero = ""
        tags = rec.get("tags") or []
        if tags:
            tags = sorted(tags, key=lambda t: int(t.get("count") or 0), reverse=True)
            genero = tags[0].get("name") or ""
        mbid_release = (release or {}).get("id") or ""
        res.append({
            "titulo": titulo_r,
            "artista": artista_r,
            "album": album,
            "anio": anio,
            "pista": pista,
            "genero": genero,
            "mbid_release": mbid_release,
            "fuente": "MusicBrainz",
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
                if data[:8] == b"\x89PNG\r\n\x1a\n":
                    mime = "image/png"
                return data, mime, "Cover Art Archive"
        except Exception:
            pass
        # intentar info json
        try:
            info = json.loads(_get(f"https://coverartarchive.org/release/{urllib.parse.quote(mbid_release)}"))
            images = info.get("images") or []
            front = None
            for im in images:
                if im.get("front"):
                    front = im
                    break
            im = front or (images[0] if images else None)
            if im:
                img_url = ((im.get("thumbnails") or {}).get("500") or (im.get("thumbnails") or {}).get("large") or im.get("image"))
                if img_url:
                    data = _get(img_url, binary=True)
                    mime = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
                    return data, mime, "Cover Art Archive"
        except Exception:
            pass
    # 2) TheAudioDB
    if artista and album:
        try:
            url = "https://www.theaudiodb.com/api/v1/json/2/searchalbum.php?" + urllib.parse.urlencode({"s": artista, "a": album})
            data = json.loads(_get(url))
            albums = data.get("album") or []
            if albums:
                art = albums[0].get("strAlbumThumb") or albums[0].get("strAlbumThumbHQ") or ""
                if art:
                    img = _get(art, binary=True)
                    mime = "image/png" if img[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
                    return img, mime, "TheAudioDB"
        except Exception:
            pass
    return None, None, None
