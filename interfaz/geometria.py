"""Ayuda para recordar el tamaño y la posición de la ventana entre sesiones."""
import re


def geometria_segura(geometria, ancho_pantalla, alto_pantalla):
    """Valida una geometría de Tk ('900x600+50+40').

    Devuelve la misma, sin la posición si la ventana quedaría casi fuera de la pantalla
    (por ejemplo, si se cambió de monitor), o '' si el texto no sirve.
    """
    m = re.match(r"^(\d+)x(\d+)(?:\+(-?\d+)\+(-?\d+))?$", geometria or "")
    if not m:
        return ""
    ancho, alto = int(m.group(1)), int(m.group(2))
    if ancho < 300 or alto < 200:
        return ""
    ancho, alto = min(ancho, ancho_pantalla), min(alto, alto_pantalla)
    if m.group(3) is None:
        return "%dx%d" % (ancho, alto)
    x, y = int(m.group(3)), int(m.group(4))
    if x < -50 or y < -50 or x > ancho_pantalla - 100 or y > alto_pantalla - 100:
        return "%dx%d" % (ancho, alto)
    return "%dx%d+%d+%d" % (ancho, alto, x, y)
