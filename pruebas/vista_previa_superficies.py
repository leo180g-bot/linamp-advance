"""Genera una imagen del reproductor y del ecualizador usando los mismos pintores que la aplicación."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso

tk_falso.instalar()  # temas.py importa tkinter; aquí no hace falta de verdad
from PIL import Image

from interfaz import pintores, temas
from interfaz.superficie import Boton, Deslizador, Pintado, Rotulo, Superficie
from lienzo_pil import LienzoPIL

# El código de las superficies de producción vive en interfaz/ventanas_winamp.py (se importa aquí)
from interfaz import ventanas_winamp as W


def main(salida, tema="winamp"):
    c = temas.colores(tema)
    reproductor = W.crear_reproductor(c)
    eq = W.crear_ecualizador(c)
    imagen = Image.new("RGB", (W.ANCHO, W.ALTO_REPRODUCTOR + W.ALTO_ECUALIZADOR + 2), c["fondo"])
    l = LienzoPIL(0, 0, imagen=imagen)
    reproductor.tiempo, reproductor.estado, reproductor.kbps, reproductor.khz, reproductor.canales = "00:31", "reproduciendo", "128", "44", "stereo"
    reproductor.posicion.valor = 0.2
    reproductor.btn_eq.activo = True
    reproductor.btn_lista.activo = True
    reproductor.aleatorio.activo = True
    reproductor.superficie.dibujar(l, c)
    x0, y0, an, al = W.MARQUESINA
    l.texto(x0 + 4, y0 + al // 2, "íco loco (3:27) *** 2. El Último de la Fila - Músic", c["lcd_texto"], "izq", 6)
    eq.activar.activo = True
    for i, v in enumerate((3, 4, 2, 0, -1, -1, 0, 3, 4, 5)):
        eq.bandas[i].valor = eq.fraccion(v)
    eq.superficie.dibujar(l.sub(0, W.ALTO_REPRODUCTOR + 2), c)
    imagen.save(salida)
    return imagen


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/previa_superficies.png")
