"""Obtención de carátula (cover art) para una pista."""
import os
from nucleo.utilidades import es_url

NOMBRES = ("cover", "folder", "front", "album", "albumart", "thumb", "artwork")
EXTS = (".jpg", ".jpeg", ".png", ".gif", ".bmp")


def _desde_carpeta(ruta_audio):
    carpeta = os.path.dirname(ruta_audio)
    try:
        nombres = os.listdir(carpeta)
    except Exception:
        return None
    bajos = {n.lower(): n for n in nombres}
    # prioridad por nombre conocido
    for base in NOMBRES:
        for ext in EXTS:
            n = bajos.get(base + ext)
            if n:
                p = os.path.join(carpeta, n)
                if os.path.isfile(p):
                    return p
    # cualquier imagen con nombre de cover
    for n in nombres:
        nl = n.lower()
        if os.path.splitext(nl)[1] in EXTS and any(k in nl for k in ("cover", "front", "folder", "album")):
            p = os.path.join(carpeta, n)
            if os.path.isfile(p):
                return p
    return None


def _bytes_embebidos(ruta):
    try:
        import mutagen
    except Exception:
        return None, None
    try:
        audio = mutagen.File(ruta)
    except Exception:
        return None, None
    if audio is None:
        return None, None
    tags = getattr(audio, "tags", None)
    # MP3 ID3 APIC
    try:
        if tags:
            for k in tags.keys():
                if str(k).startswith("APIC"):
                    frame = tags[k]
                    data = getattr(frame, "data", None)
                    mime = getattr(frame, "mime", "") or "image/jpeg"
                    if data:
                        return bytes(data), mime
    except Exception:
        pass
    # MP4/M4A covr
    try:
        if tags and "covr" in tags:
            covr = tags["covr"]
            if covr:
                data = covr[0]
                # mp4 coverart: 13=jpeg, 14=png
                fmt = getattr(data, "imageformat", None)
                mime = "image/png" if fmt == 14 else "image/jpeg"
                return bytes(data), mime
    except Exception:
        pass
    # FLAC/OGG pictures
    try:
        pics = getattr(audio, "pictures", None)
        if pics:
            p = pics[0]
            return bytes(p.data), (p.mime or "image/jpeg")
    except Exception:
        pass
    # OGG/Opus metadata_block_picture (base64) - mutagen may expose as picture
    try:
        if tags and "metadata_block_picture" in tags:
            import base64
            from mutagen.flac import Picture
            raw = tags["metadata_block_picture"][0]
            pic = Picture(base64.b64decode(raw))
            return bytes(pic.data), (pic.mime or "image/jpeg")
    except Exception:
        pass
    return None, None


def obtener(ruta):
    """Devuelve (ruta_archivo, bytes_imagen, mime). Puede devolver ruta local o bytes."""
    if not ruta or es_url(ruta):
        return None, None, None
    if not os.path.isfile(ruta):
        return None, None, None
    data, mime = _bytes_embebidos(ruta)
    if data:
        return None, data, mime
    p = _desde_carpeta(ruta)
    if p:
        return p, None, None
    return None, None, None
