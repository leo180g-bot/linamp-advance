"""Lee las etiquetas (título, artista, álbum...) de un archivo de audio.

Usa mutagen. Si mutagen no está instalado, usa el nombre del archivo como
título y marca la pista como "no leída" (leidas=False), para que se vuelva a
leer sola en cuanto mutagen esté disponible.
"""
import os
import re

from nucleo import registro_errores

log = registro_errores.obtener("etiquetas")

EXTENSIONES = (".mp3", ".flac", ".ogg", ".oga", ".opus", ".wav", ".m4a", ".aac",
               ".wma", ".ape", ".mka", ".mp2", ".aif", ".aiff", ".wv", ".mpc")

_aviso_mutagen = False


def mutagen_disponible():
    try:
        import mutagen  # noqa: F401
    except ImportError:
        return False
    return True


def _numero_pista(valor):
    """'3/12' -> 3;  '' -> 0"""
    m = re.match(r"\s*(\d+)", valor or "")
    return int(m.group(1)) if m else 0


def _anio(valor):
    """'2019-05-01' -> 2019;  '' -> 0"""
    m = re.search(r"(\d{4})", valor or "")
    return int(m.group(1)) if m else 0


def escribir(ruta, datos):
    # Escribe etiquetas básicas. Devuelve (ok, mensaje).
    try:
        import mutagen
    except ImportError:
        return False, "mutagen no está instalado"
    try:
        audio = mutagen.File(ruta, easy=True)
    except Exception as e:
        return False, str(e)
    if audio is None:
        return False, "Formato no soportado"
    if audio.tags is None:
        try:
            audio.add_tags()
        except Exception:
            pass
    mapa = {
        "titulo": "title",
        "artista": "artist",
        "album": "album",
        "genero": "genre",
        "anio": "date",
        "pista": "tracknumber",
    }
    for k, tag in mapa.items():
        if k not in datos:
            continue
        val = datos.get(k)
        if val is None:
            continue
        val = str(val).strip()
        try:
            if val == "":
                if audio.tags and tag in audio.tags:
                    del audio.tags[tag]
            else:
                audio.tags[tag] = [val]
        except Exception:
            # algunos formatos no aceptan easy tags
            pass
    try:
        audio.save()
    except Exception as e:
        return False, str(e)
    return True, "ok"


def _mime_a_ext(mime):
    mime = (mime or "").lower()
    if "png" in mime:
        return ".png"
    if "jpeg" in mime or "jpg" in mime:
        return ".jpg"
    if "webp" in mime:
        return ".webp"
    return ".jpg"


def guardar_caratula(ruta_audio, imagen_bytes, mime="image/jpeg", tambien_archivo=True):
    # Guarda carátula: incrusta en etiquetas (cuando es posible) y opcionalmente guarda cover.jpg/png al lado.
    if not imagen_bytes:
        return False, "Sin imagen"
    try:
        import mutagen
        audio = mutagen.File(ruta_audio)
    except Exception as e:
        audio = None
    ok_embed = False
    if audio is not None:
        try:
            # MP3 / ID3
            if hasattr(audio, "tags") and audio.__class__.__name__ == "MP3":
                from mutagen.id3 import ID3, APIC
                try:
                    if audio.tags is None:
                        audio.add_tags()
                except Exception:
                    pass
                tags = audio.tags
                if tags is not None:
                    # eliminar APIC existentes
                    for k in list(tags.keys()):
                        if str(k).startswith("APIC"):
                            del tags[k]
                    tags.add(APIC(encoding=3, mime=mime or "image/jpeg", type=3, desc="Cover", data=imagen_bytes))
                    audio.save()
                    ok_embed = True
            # FLAC
            elif audio.__class__.__name__ == "FLAC":
                from mutagen.flac import Picture
                pic = Picture()
                pic.type = 3
                pic.mime = mime or "image/jpeg"
                pic.desc = "Cover"
                pic.data = imagen_bytes
                audio.clear_pictures()
                audio.add_picture(pic)
                audio.save()
                ok_embed = True
            # MP4/M4A
            elif audio.__class__.__name__ in ("MP4", "M4A"):
                from mutagen.mp4 import MP4Cover
                fmt = MP4Cover.FORMAT_PNG if "png" in (mime or "").lower() else MP4Cover.FORMAT_JPEG
                audio["covr"] = [MP4Cover(imagen_bytes, imageformat=fmt)]
                audio.save()
                ok_embed = True
            # OGG/Opus/Vorbis (METADATA_BLOCK_PICTURE) - best effort
            elif hasattr(audio, "tags") and isinstance(getattr(audio, "tags"), dict):
                try:
                    import base64
                    from mutagen.flac import Picture
                    pic = Picture()
                    pic.type = 3
                    pic.mime = mime or "image/jpeg"
                    pic.desc = "Cover"
                    pic.data = imagen_bytes
                    b64 = base64.b64encode(pic.write()).decode("ascii")
                    audio.tags["metadata_block_picture"] = [b64]
                    audio.save()
                    ok_embed = True
                except Exception:
                    pass
        except Exception:
            ok_embed = False

    ok_file = False
    ruta_archivo = None
    if tambien_archivo:
        try:
            base = os.path.dirname(ruta_audio)
            ext = _mime_a_ext(mime)
            ruta_archivo = os.path.join(base, "cover" + ext)
            # no pisar cover existente con nombre distinto; pero si ya hay cover.*, dejar también cover.ext
            with open(ruta_archivo, "wb") as f:
                f.write(imagen_bytes)
            ok_file = True
        except Exception:
            ok_file = False
    if ok_embed or ok_file:
        return True, ruta_archivo or "incrustada"
    return False, "No se pudo guardar la carátula"


def leer(ruta):
    global _aviso_mutagen
    datos = {
        "titulo": os.path.splitext(os.path.basename(ruta))[0],
        "artista": "", "album": "", "genero": "", "duracion": 0.0,
        "leidas": False, "pista": 0, "anio": 0,
        "bitrate": 0, "frecuencia": 0, "canales": 0,
        "replaygain_track_gain": None, "replaygain_album_gain": None,
    }
    try:
        import mutagen
    except ImportError:
        if not _aviso_mutagen:
            _aviso_mutagen = True
            log.error("mutagen NO está instalado: no se pueden leer las etiquetas. "
                      "Instálalo con: sudo apt install python3-mutagen")
        return datos
    datos["leidas"] = True  # mutagen está: se intenta una sola vez por archivo
    try:
        audio = mutagen.File(ruta, easy=True)
    except Exception as error:
        log.warning("No se pudieron leer las etiquetas de %s (%s)", ruta, error)
        return datos
    if audio is None:
        log.warning("Formato no reconocido por mutagen: %s", ruta)
        return datos

    def primero(clave):
        try:
            valores = audio.tags.get(clave) if audio.tags else None
            return str(valores[0]).strip() if valores else ""
        except Exception:
            return ""

    datos["titulo"] = primero("title") or datos["titulo"]
    datos["artista"] = primero("artist")
    datos["album"] = primero("album")
    datos["genero"] = primero("genre")
    datos["pista"] = _numero_pista(primero("tracknumber"))
    datos["anio"] = _anio(primero("date"))
    info = getattr(audio, "info", None)
    datos["duracion"] = float(getattr(info, "length", 0.0) or 0.0)
    datos["bitrate"] = int((getattr(info, "bitrate", 0) or 0) / 1000)       # kbps
    datos["frecuencia"] = int((getattr(info, "sample_rate", 0) or 0) / 1000)  # kHz
    datos["canales"] = int(getattr(info, "channels", 0) or 0)
    # ReplayGain (si existe)
    def _gain(*claves):
        for c in claves:
            v = primero(c)
            if v:
                try:
                    return float(str(v).lower().replace("db", "").strip())
                except Exception:
                    pass
        return None
    datos["replaygain_track_gain"] = _gain("replaygain_track_gain", "replaygain track gain")
    datos["replaygain_album_gain"] = _gain("replaygain_album_gain", "replaygain album gain")
    # fallback: tags raw (mp3/id3)
    if datos["replaygain_track_gain"] is None or datos["replaygain_album_gain"] is None:
        try:
            audio_raw = mutagen.File(ruta)
            tags = getattr(audio_raw, "tags", None)
            if tags:
                def _raw_gain(*nombres):
                    for n in nombres:
                        try:
                            if n in tags:
                                val = tags[n]
                                txt = str(val[0]) if isinstance(val, list) else str(val)
                                return float(txt.lower().replace("db", "").strip())
                        except Exception:
                            pass
                    return None
                if datos["replaygain_track_gain"] is None:
                    datos["replaygain_track_gain"] = _raw_gain("replaygain_track_gain", "REPLAYGAIN_TRACK_GAIN", "TXXX:replaygain_track_gain")
                if datos["replaygain_album_gain"] is None:
                    datos["replaygain_album_gain"] = _raw_gain("replaygain_album_gain", "REPLAYGAIN_ALBUM_GAIN", "TXXX:replaygain_album_gain")
        except Exception:
            pass
    return datos
