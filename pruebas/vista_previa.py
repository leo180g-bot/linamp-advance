"""Imagen de cómo se ve la ventana completa: los controles se dibujan con los mismos pintores que la
aplicación; las listas (que en la aplicación son de Tk) se dibujan aquí de forma aproximada con la
misma paleta. Es una maqueta: tipografías y detalles pueden variar un poco en la ventana real."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso

tk_falso.instalar()
from PIL import Image

from interfaz import pintores, temas
from interfaz import ventanas_winamp as W
from lienzo_pil import LienzoPIL

ANCHO, ALTO = 690, 590
LISTA = [("El Último de la Fila - Grünfink o pinzón verde", "0:30"), ("El Último de la Fila - Músico loco", "3:27"),
         ("El Último de la Fila - Canta por mí", "3:46"), ("El Último de la Fila - Del templo a la taberna", "3:45"),
         ("El Último de la Fila - Andar hacia los pozos no ...", "3:33"), ("El Último de la Fila - En mi pecho", "3:48"),
         ("El Último de la Fila - \"Beatus Ille\"", "1:41"), ("El Último de la Fila - Cuando el mar te tenga", "3:45"),
         ("El Último de la Fila - A jazmín", "2:32"), ("El Último de la Fila - Barrio triste", "3:03")]


def cabecera(l, x, y, ancho, columnas, c):
    l.rect(x, y, x + ancho - 1, y + 16, c["cabecera"])
    cx = x
    for texto, an in columnas:
        l.texto(cx + 5, y + 9, texto, c["cabecera_texto"], "izq", 7)
        cx += an


def filas(l, x, y, ancho, datos, c, seleccion=None, alto=19):
    for i, fila in enumerate(datos):
        yy = y + i * alto
        if i == seleccion:
            l.rect(x, yy, x + ancho - 1, yy + alto - 1, c["lista_seleccion"])
        cx = x
        for texto, an, alinea in fila:
            if alinea == "der":
                l.texto(cx + an - 6, yy + alto // 2, texto, c["lista_texto"], "der", 7)
            else:
                l.texto(cx + 5, yy + alto // 2, texto, c["lista_texto"], "izq", 7)
            cx += an


def generar(salida, tema="winamp"):
    c = temas.colores(tema)
    imagen = Image.new("RGB", (ANCHO, ALTO), c["fondo"])
    l = LienzoPIL(0, 0, imagen=imagen)

    # --- izquierda: reproductor y ecualizador
    p = W.PanelReproductor()
    p.tiempo, p.estado, p.kbps, p.khz, p.canales = "00:31", "reproduciendo", "128", "44", "stereo"
    p.posicion.valor, p.btn_eq.activo, p.btn_lista.activo, p.aleatorio.activo = 0.15, True, True, True
    p.superficie.dibujar(l, c)
    x0, y0, an, al = W.MARQUESINA
    l.texto(x0 + 4, y0 + al // 2, "íco loco (3:27) *** 2. El Último de la Fila", c["lcd_texto"], "izq", 6)
    e = W.PanelEcualizador()
    e.activar.activo = True
    for i, v in enumerate((3, 4, 2, 0, -1, -1, 0, 3, 4, 5)):
        e.bandas[i].valor = e.fraccion(v)
    e.superficie.dibujar(l.sub(0, W.ALTO_REPRODUCTOR), c)

    # --- derecha: lista de reproducción
    ox, oy, ancho, alto = W.ANCHO, 0, ANCHO - W.ANCHO, W.ALTO_REPRODUCTOR + W.ALTO_ECUALIZADOR
    s = l.sub(ox, oy)
    pintores.marco_ventana(s, ancho, alto, c)
    pintores.barra_titulo(s, ancho, 14, "LINAMP LISTA", c)
    s.rect(5, 16, ancho - 16, alto - W.ALTO_PIE_LISTA - 1, c["lista_fondo"])
    for i, (texto, dur) in enumerate(LISTA):
        yy = 16 + i * 19
        color = c["lista_actual"] if i == 1 else c["lista_texto"]
        s.texto(9, yy + 10, "%d. %s" % (i + 1, texto), color, "izq", 7)
        s.texto(ancho - 22, yy + 10, dur, color, "der", 7)
    s.rect(ancho - 14, 16, ancho - 6, alto - W.ALTO_PIE_LISTA - 1, c["boton_claro"])
    pie = W.PanelPieLista()
    pie.ajustar(ancho)
    pie.superficie.dibujar(s.sub(0, alto - W.ALTO_PIE_LISTA), c)

    # --- abajo: biblioteca
    by = W.ALTO_REPRODUCTOR + W.ALTO_ECUALIZADOR + 4
    b = l.sub(0, by)
    bh = ALTO - by
    pintores.marco_ventana(b, ANCHO, bh, c)
    pintores.barra_titulo(b, ANCHO, 14, "LINAMP BIBLIOTECA", c)
    b.rect(8, 22, 150, bh - 40, c["lista_fondo"])
    arbol = [("▼ Biblioteca local", 0, False), ("Audio", 14, True), ("Agregado recientemente", 14, False),
             ("Carpetas", 14, False), ("Géneros", 14, False)]
    for i, (texto, sangria, sel) in enumerate(arbol):
        yy = 24 + i * 19
        if sel:
            b.rect(9, yy, 149, yy + 18, c["lista_seleccion"])
        b.texto(14 + sangria, yy + 10, texto, c["lista_actual"] if sel else c["lista_texto"], "izq", 7)
    b.rect(154, 22, ANCHO - 8, 44, c["fondo_ventana"])
    b.texto(158, 33, "Buscar:", c["texto"], "izq", 7)
    b.rect(205, 25, 500, 41, c["campo"])
    pintores.bisel(b, 205, 25, 500, 41, c["bisel_claro"], c["bisel_oscuro"], c["campo"], hundido=True)
    pintores.boton(b, 560, 25, 118, 17, c)
    b.texto(619, 34, "Limpiar búsqueda", c["boton_texto"], "center", 7)
    # paneles Artista y Álbum
    cabecera(b, 154, 48, 262, (("Artista", 160), ("Álb.", 50), ("Pistas", 52)), c)
    filas(b, 154, 65, 262, [[("Todos (7 artistas)", 160, "izq"), ("23", 50, "izq"), ("375", 52, "izq")],
                            [("El Último de la Fila", 160, "izq"), ("9", 50, "izq"), ("108", 52, "izq")],
                            [("Los Burros", 160, "izq"), ("1", 50, "izq"), ("17", 52, "izq")],
                            [("Los rapidos", 160, "izq"), ("1", 50, "izq"), ("12", 52, "izq")]], c, seleccion=0)
    cabecera(b, 422, 48, ANCHO - 430, (("Álbum", 140), ("Año", 50), ("Pistas", 50)), c)
    filas(b, 422, 65, ANCHO - 430, [[("Todos (23 álbumes)", 140, "izq"), ("", 50, "izq"), ("375", 50, "izq")],
                                   [("Nuevo pequeño catá...", 140, "izq"), ("1990", 50, "izq"), ("15", 50, "izq")],
                                   [("Nunca el tiempo es ...", 140, "izq"), ("2001", 50, "izq"), ("14", 50, "izq")],
                                   [("Para que no se duer...", 140, "izq"), ("2004", 50, "izq"), ("16", 50, "izq")]], c, seleccion=0)
    # canciones
    cabecera(b, 154, 146, ANCHO - 162, (("Artista", 130), ("Álbum", 130), ("Nº", 40), ("Título", 150), ("Año", 40), ("Duración", 60)), c)
    pistas = [("El Último de la Fila", "Nuevo pequeño c...", "1", "Grünfink o pinzón...", "1990", "0:30"),
              ("El Último de la Fila", "Nuevo pequeño c...", "2", "Músico loco", "1990", "3:27"),
              ("El Último de la Fila", "Nuevo pequeño c...", "3", "Canta por mí", "1990", "3:46"),
              ("El Último de la Fila", "Nuevo pequeño c...", "4", "Del templo a la taberna", "1990", "3:45")]
    filas(b, 154, 163, ANCHO - 162, [[(a, 130, "izq"), (al, 130, "izq"), (n, 40, "izq"), (t, 150, "izq"), (an_, 40, "izq"), (d, 60, "izq")]
                                    for a, al, n, t, an_, d in pistas], c, seleccion=0)
    # barra inferior
    pintores.boton(b, 156, bh - 28, 70, 18, c)
    b.texto(191, bh - 19, "Reproducir", c["boton_texto"], "center", 7)
    pintores.boton(b, 228, bh - 28, 14, 18, c)
    b.texto(235, bh - 19, "▾", c["boton_texto"], "center", 7)
    b.texto(254, bh - 19, "15 elementos [42:25] [54,83 MB] en 0,000 s.", c["texto"], "izq", 7)
    imagen.save(salida)


if __name__ == "__main__":
    generar(sys.argv[1] if len(sys.argv) > 1 else "/tmp/vista_previa.png", sys.argv[2] if len(sys.argv) > 2 else "winamp")
