"""Progreso de escucha (podcasts/episodios)."""
import json
import os
from nucleo import rutas

_RUTA = os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "podcast_progreso.json")


def _cargar():
    try:
        with open(_RUTA, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _guardar(data):
    try:
        os.makedirs(os.path.dirname(_RUTA), exist_ok=True)
        tmp = _RUTA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, _RUTA)
    except Exception:
        pass


def obtener(ruta):
    if not ruta:
        return None
    return _cargar().get(ruta)


def guardar(ruta, pos_ms, dur_ms, escuchado=False):
    if not ruta:
        return
    data = _cargar()
    prev = data.get(ruta) or {}
    # no pisar "escuchado" con False
    if prev.get("escuchado"):
        escuchado = True
    data[ruta] = {
        "pos_ms": int(max(0, pos_ms)),
        "dur_ms": int(max(0, dur_ms)),
        "escuchado": bool(escuchado),
    }
    # limitar tamaño
    if len(data) > 2000:
        # quitar los más viejos (sin timestamp, simple: recortar)
        for k in list(data.keys())[:-1500]:
            del data[k]
    _guardar(data)


def marcar_escuchado(ruta, dur_ms=0):
    if not ruta:
        return
    data = _cargar()
    prev = data.get(ruta) or {}
    data[ruta] = {
        "pos_ms": int(prev.get("pos_ms") or 0),
        "dur_ms": int(dur_ms or prev.get("dur_ms") or 0),
        "escuchado": True,
    }
    _guardar(data)


def limpiar(ruta):
    if not ruta:
        return
    data = _cargar()
    if ruta in data:
        del data[ruta]
        _guardar(data)
