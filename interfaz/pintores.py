"""Dibujo de los controles al estilo Winamp.

Todo se dibuja sobre un «lienzo» abstracto (ver interfaz/lienzo.py) con cuatro operaciones:
rect, linea, poligono y texto. Así el mismo código dibuja en Tk y en una imagen (para las
pruebas y la vista previa), y la posición de cada píxel se puede comprobar sin abrir ventanas.
Las coordenadas son píxeles; los rectángulos incluyen sus dos esquinas.
"""

SEGMENTOS = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg",
             "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g"}


def bisel(l, x0, y0, x1, y1, claro, oscuro, relleno=None, hundido=False):
    """Recuadro con relieve (o hundido)."""
    if relleno:
        l.rect(x0, y0, x1, y1, relleno)
    arriba, abajo = (oscuro, claro) if hundido else (claro, oscuro)
    l.linea(x0, y0, x1, y0, arriba)
    l.linea(x0, y0, x0, y1, arriba)
    l.linea(x0, y1, x1, y1, abajo)
    l.linea(x1, y0, x1, y1, abajo)


def digito(l, x, y, caracter, color, ancho=9, alto=13, grosor=2):
    """Un dígito de 7 segmentos hecho de bloques, como la pantalla de Winamp."""
    t, m = grosor, alto // 2
    caja = {
        "a": (x + t, y, x + ancho - t - 1, y + t - 1),
        "d": (x + t, y + alto - t, x + ancho - t - 1, y + alto - 1),
        "g": (x + t, y + m - t // 2, x + ancho - t - 1, y + m - t // 2 + t - 1),
        "f": (x, y + 1, x + t - 1, y + m - 1),
        "b": (x + ancho - t, y + 1, x + ancho - 1, y + m - 1),
        "e": (x, y + m + 1, x + t - 1, y + alto - 2),
        "c": (x + ancho - t, y + m + 1, x + ancho - 1, y + alto - 2),
    }
    for segmento in SEGMENTOS.get(caracter, ""):
        l.rect(*caja[segmento], relleno=color)


def texto_lcd(l, x, y, cadena, color, ancho=9, alto=13, separacion=3):
    """'01:25' con dígitos de 7 segmentos; devuelve el x donde termina."""
    for c in cadena:
        if c == ":":
            l.rect(x + 1, y + 3, x + 2, y + 4, relleno=color)
            l.rect(x + 1, y + alto - 5, x + 2, y + alto - 4, relleno=color)
            x += 4 + separacion
        else:
            digito(l, x, y, c, color, ancho, alto)
            x += ancho + separacion
    return x


def barra_titulo(l, ancho, alto, texto, c, ancho_texto=None):
    """Barra de título: líneas doradas a los lados y el nombre de la ventana al centro."""
    l.rect(0, 0, ancho - 1, alto - 1, c["barra_titulo"])
    l.linea(0, 0, ancho - 1, 0, c["bisel_claro"])
    l.linea(0, alto - 1, ancho - 1, alto - 1, c["bisel_oscuro"])
    tw = ancho_texto if ancho_texto is not None else len(texto) * 7 + 6
    cx, cy = ancho // 2, alto // 2
    for y in (cy - 2, cy + 1):
        l.linea(20, y, cx - tw // 2 - 8, y, c["dorado"])
        l.linea(cx + tw // 2 + 8, y, ancho - 20, y, c["dorado"])
    l.texto(cx, cy, texto, c["titulo_texto"], "center", 7, True)


def marco_ventana(l, ancho, alto, c):
    """Fondo de una ventana: azul oscuro con borde en relieve."""
    bisel(l, 0, 0, ancho - 1, alto - 1, c["bisel_claro"], c["bisel_oscuro"], c["fondo_ventana"])


def boton(l, x, y, ancho, alto, c, presionado=False):
    bisel(l, x, y, x + ancho - 1, y + alto - 1, c["bisel_claro"], c["bisel_oscuro"], c["boton"], presionado)


def icono(l, nombre, x, y, ancho, alto, color, presionado=False):
    """Iconos de los botones de reproducción, centrados en el botón."""
    d = 1 if presionado else 0
    cx, cy = x + ancho // 2 + d, y + alto // 2 + d
    if nombre == "anterior":
        l.rect(cx - 5, cy - 4, cx - 4, cy + 4, relleno=color)
        l.poligono([(cx + 4, cy - 4), (cx + 4, cy + 4), (cx - 3, cy)], color)
    elif nombre == "reproducir":
        l.poligono([(cx - 3, cy - 5), (cx - 3, cy + 5), (cx + 4, cy)], color)
    elif nombre == "pausa":
        l.rect(cx - 4, cy - 4, cx - 2, cy + 4, relleno=color)
        l.rect(cx + 1, cy - 4, cx + 3, cy + 4, relleno=color)
    elif nombre == "detener":
        l.rect(cx - 4, cy - 4, cx + 3, cy + 3, relleno=color)
    elif nombre == "siguiente":
        l.rect(cx + 4, cy - 4, cx + 5, cy + 4, relleno=color)
        l.poligono([(cx - 4, cy - 4), (cx - 4, cy + 4), (cx + 3, cy)], color)
    elif nombre == "expulsar":
        l.poligono([(cx - 5, cy + 1), (cx + 5, cy + 1), (cx, cy - 4)], color)
        l.rect(cx - 5, cy + 3, cx + 5, cy + 4, relleno=color)
    elif nombre == "repetir":
        l.linea(cx - 5, cy - 3, cx + 4, cy - 3, color)
        l.linea(cx + 4, cy - 3, cx + 4, cy + 3, color)
        l.linea(cx + 4, cy + 3, cx - 5, cy + 3, color)
        l.linea(cx - 5, cy + 3, cx - 5, cy - 1, color)
        l.poligono([(cx - 8, cy - 1), (cx - 2, cy - 1), (cx - 5, cy + 2)], color)


def boton_texto(l, x, y, ancho, alto, texto, c, presionado=False, activo=None, tam=6):
    """Botón con texto; si 'activo' no es None lleva un LED a la izquierda (EQ, PL, ON...)."""
    boton(l, x, y, ancho, alto, c, presionado)
    d = 1 if presionado else 0
    desplazamiento = 0
    if activo is not None:
        led = c["led_encendido"] if activo else c["led_apagado"]
        l.rect(x + 3 + d, y + alto // 2 - 2 + d, x + 5 + d, y + alto // 2 + 1 + d, relleno=led)
        desplazamiento = 3
    l.texto(x + ancho // 2 + d + desplazamiento, y + alto // 2 + d, texto, c["boton_texto"], "center", tam, True)


def caja_lcd(l, x, y, ancho, alto, c):
    bisel(l, x, y, x + ancho - 1, y + alto - 1, c["bisel_claro"], c["bisel_oscuro"], c["lcd_fondo"], hundido=True)


def deslizador_h(l, x, y, ancho, alto, fraccion, c, relleno=None, pulgar_ancho=14, estilo="pulgar"):
    """Deslizador horizontal (volumen, balance, posición de la canción)."""
    gy = y + (alto - 7) // 2
    bisel(l, x, gy, x + ancho - 1, gy + 6, c["bisel_claro"], c["bisel_oscuro"], c["ranura"], hundido=True)
    recorrido = ancho - pulgar_ancho
    px = x + int(round(max(0.0, min(1.0, fraccion)) * recorrido))
    if relleno and px > x + 2:
        l.rect(x + 1, gy + 1, px + 2, gy + 5, relleno=relleno)
    color = c["pulgar_posicion"] if estilo == "posicion" else c["pulgar"]
    bisel(l, px, y, px + pulgar_ancho - 1, y + alto - 1, c["bisel_claro"], c["bisel_oscuro"], color)
    if estilo != "posicion":
        mitad = px + pulgar_ancho // 2
        for dx in (-2, 0, 2):
            l.linea(mitad + dx, y + 3, mitad + dx, y + alto - 4, c["bisel_oscuro"])
    return px


def deslizador_v(l, x, y, alto, fraccion, c, ancho=14, pulgar_alto=11, ranura_ancho=5):
    """Deslizador vertical del ecualizador. fraccion 1.0 = arriba (+12 dB). x = borde izquierdo."""
    cx = x + ancho // 2
    r = ranura_ancho // 2
    bisel(l, cx - r - 1, y, cx + r + 1, y + alto - 1, c["bisel_claro"], c["bisel_oscuro"], c["eq_barra"], hundido=True)
    recorrido = alto - pulgar_alto
    py = y + int(round((1.0 - max(0.0, min(1.0, fraccion))) * recorrido))
    bisel(l, x, py, x + ancho - 1, py + pulgar_alto - 1, c["bisel_claro"], c["bisel_oscuro"], c["pulgar"])
    l.linea(cx - 3, py + pulgar_alto // 2, cx + 3, py + pulgar_alto // 2, c["bisel_oscuro"])
    return py
