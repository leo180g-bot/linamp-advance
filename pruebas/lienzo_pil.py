"""Lienzo que dibuja en una imagen (PIL): para probar los pintores y generar la vista previa."""
import os

from PIL import Image, ImageDraw, ImageFont

_FUENTES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
_NEGRITAS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]


def _fuente(tam, negrita=False):
    for ruta in (_NEGRITAS if negrita else _FUENTES):
        if os.path.exists(ruta):
            return ImageFont.truetype(ruta, max(6, int(round(tam * 1.34))))
    return ImageFont.load_default()


class LienzoPIL:
    def __init__(self, ancho, alto, fondo="#000000", imagen=None, origen=(0, 0)):
        self.imagen = imagen if imagen is not None else Image.new("RGB", (ancho, alto), fondo)
        self.dibujo = ImageDraw.Draw(self.imagen)
        self.ox, self.oy = origen

    def limpiar(self):
        pass

    def rect(self, x0, y0, x1, y1, relleno=None):
        if relleno:
            self.dibujo.rectangle([x0 + self.ox, y0 + self.oy, x1 + self.ox, y1 + self.oy], fill=relleno)

    def linea(self, x0, y0, x1, y1, color):
        self.dibujo.line([x0 + self.ox, y0 + self.oy, x1 + self.ox, y1 + self.oy], fill=color, width=1)

    def poligono(self, puntos, relleno):
        self.dibujo.polygon([(x + self.ox, y + self.oy) for x, y in puntos], fill=relleno)

    def texto(self, x, y, cadena, color, ancla="center", tam=8, negrita=False):
        a = {"center": "mm", "izq": "lm", "der": "rm"}[ancla]
        self.dibujo.text((x + self.ox, y + self.oy), cadena, fill=color, font=_fuente(tam, negrita), anchor=a)

    def sub(self, ox, oy):
        """Otro lienzo sobre la misma imagen, con el origen desplazado."""
        return LienzoPIL(0, 0, imagen=self.imagen, origen=(self.ox + ox, self.oy + oy))
