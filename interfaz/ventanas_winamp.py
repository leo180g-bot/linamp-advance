"""Las dos ventanas «de tamaño fijo» al estilo Winamp: el reproductor y el ecualizador.
Aquí se define su aspecto y sus controles; la lógica (qué hace cada botón) la conectan los módulos
modulos/reproductor.py y modulos/ecualizador.py.
"""
from interfaz import pintores
from interfaz.superficie import Boton, Deslizador, Pintado, Rotulo, Superficie

ANCHO = 275
ALTO_REPRODUCTOR = 116
ALTO_ECUALIZADOR = 116
ALTO_TITULO = 14
FRECUENCIAS = ("60", "170", "310", "600", "1K", "3K", "6K", "12K", "14K", "16K")
RANGO_DB = 12.0

# zonas del reproductor que ocupan los widgets de Tk (la marquesina que se desplaza)
MARQUESINA = (114, 24, 157, 14)


def _fondo(titulo):
    def fondo(l, ancho, alto, c):
        pintores.marco_ventana(l, ancho, alto, c)
        pintores.barra_titulo(l, ancho, ALTO_TITULO, titulo, c)
    return fondo


class PanelReproductor:
    """Ventana principal: pantalla LCD, volumen, posición y botones de reproducción."""

    def __init__(self):
        self.tiempo = "00:00"
        self.estado = "detenido"  # reproduciendo | pausa | detenido
        self.titulo = ""
        self.kbps = ""
        self.khz = ""
        self.canales = ""  # "mono" | "stereo" | ""
        self.superficie = Superficie(ANCHO, ALTO_REPRODUCTOR, _fondo("LINAMP"))
        s = self.superficie.agregar
        s(Pintado(16, 24, 91, 46, self._pantalla))
        s(Pintado(MARQUESINA[0], MARQUESINA[1], MARQUESINA[2], MARQUESINA[3], self._caja_marquesina))
        s(Pintado(114, 42, 160, 12, self._datos))
        self.volumen = s(Deslizador(112, 59, 64, 12, "h", 0.7, relleno="vol_relleno", pulgar=14))
        self.btn_eq = s(Boton(222, 59, 24, 13, texto="EQ", activable=True, con_led=True, tam=6))
        self.btn_lista = s(Boton(248, 59, 24, 13, texto="PL", activable=True, con_led=True, tam=6))
        self.posicion = s(Deslizador(16, 76, 245, 12, "h", 0.0, estilo="posicion", pulgar=28))
        self.anterior = s(Boton(16, 92, 23, 18, icono="anterior"))
        self.reproducir = s(Boton(41, 92, 23, 18, icono="reproducir"))
        self.pausa = s(Boton(66, 92, 23, 18, icono="pausa"))
        self.detener = s(Boton(91, 92, 23, 18, icono="detener"))
        self.siguiente = s(Boton(116, 92, 23, 18, icono="siguiente"))
        self.expulsar = s(Boton(141, 92, 23, 18, icono="expulsar"))
        self.aleatorio = s(Boton(170, 92, 42, 18, texto="ALEAT.", activable=True, con_led=True, tam=6))
        self.repetir = s(Boton(216, 92, 28, 18, icono="repetir", indicador=True))

    # --- piezas dibujadas ----------------------------------------------------------------
    def _pantalla(self, l, c, e):
        pintores.caja_lcd(l, e.x, e.y, e.ancho, e.alto, c)
        pintores.texto_lcd(l, e.x + 20, e.y + 7, self.tiempo, c["lcd_texto"])
        ix, iy = e.x + 6, e.y + 8
        if self.estado == "reproduciendo":
            l.poligono([(ix, iy), (ix, iy + 8), (ix + 5, iy + 4)], c["lcd_texto"])
        elif self.estado == "pausa":
            l.rect(ix, iy, ix + 1, iy + 8, c["lcd_texto"])
            l.rect(ix + 4, iy, ix + 5, iy + 8, c["lcd_texto"])
        else:
            l.rect(ix, iy + 1, ix + 5, iy + 7, c["lcd_texto"])
        # línea de puntos donde Winamp dibuja el analizador de espectro
        for x in range(e.x + 6, e.x + e.ancho - 6, 4):
            l.rect(x, e.y + e.alto - 8, x + 1, e.y + e.alto - 8, c["led_apagado"])

    def _caja_marquesina(self, l, c, e):
        pintores.caja_lcd(l, e.x, e.y, e.ancho, e.alto, c)

    def _datos(self, l, c, e):
        for x, ancho, valor, etiqueta in ((e.x, 19, self.kbps, "kbps"), (e.x + 50, 15, self.khz, "kHz")):
            pintores.caja_lcd(l, x, e.y, ancho, 11, c)
            l.texto(x + ancho // 2, e.y + 6, valor or "---", c["lcd_texto"], "center", 6, True)
            l.texto(x + ancho + 3, e.y + 6, etiqueta, c["texto"], "izq", 6)
        mono = c["lcd_texto"] if self.canales == "mono" else c["led_apagado"]
        estereo = c["lcd_texto"] if self.canales == "stereo" else c["led_apagado"]
        l.texto(e.x + 105, e.y + 6, "mono", mono, "izq", 5, self.canales == "mono")
        l.texto(e.x + 127, e.y + 6, "stereo", estereo, "izq", 5, self.canales == "stereo")


class PanelEcualizador:
    """Ecualizador de 10 bandas más preamplificador."""

    def __init__(self):
        self.superficie = Superficie(ANCHO, ALTO_ECUALIZADOR, _fondo("LINAMP ECUALIZADOR"))
        s = self.superficie.agregar
        self.activar = s(Boton(16, 19, 30, 12, texto="ACT.", activable=True, con_led=True, tam=6))
        s(Pintado(52, 19, 150, 12, self._grafica))
        self.presets = s(Boton(212, 19, 52, 12, texto="PRESETS", tam=6))
        s(Pintado(16, 34, 250, 66, self._guias))
        self.preamp = s(Deslizador(24, 34, 14, 64, "v", 0.5, pulgar=11))
        self.bandas = [s(Deslizador(81 + 18 * i, 34, 14, 64, "v", 0.5, pulgar=11)) for i in range(10)]
        for y, texto in ((39, "+12 dB"), (66, "+0 dB"), (92, "-12 dB")):
            s(Rotulo(44, y, texto, "eq_texto", "izq", 6, True))
        s(Rotulo(31, 106, "PREAMP", "texto", "center", 6))
        for i, f in enumerate(FRECUENCIAS):
            s(Rotulo(88 + 18 * i, 106, f, "texto", "center", 6))

    @staticmethod
    def fraccion(db):
        return (max(-RANGO_DB, min(RANGO_DB, float(db))) + RANGO_DB) / (2 * RANGO_DB)

    @staticmethod
    def decibelios(fraccion):
        return round((fraccion * 2 - 1) * RANGO_DB * 2) / 2.0  # pasos de 0,5 dB

    def _guias(self, l, c, e):
        # líneas de puntos en +12, 0 y -12 dB, como en Winamp
        for y in (e.y + 5, e.y + 32, e.y + 58):
            for x in range(e.x, e.x + e.ancho, 6):
                l.rect(x, y, x + 2, y, c["eq_linea"])

    def _grafica(self, l, c, e):
        pintores.caja_lcd(l, e.x, e.y, e.ancho, e.alto, c)
        puntos = []
        for i, b in enumerate(self.bandas):
            puntos.append((e.x + 8 + int(i * (e.ancho - 16) / 9.0), e.y + 2 + int((1.0 - b.valor) * (e.alto - 5))))
        for (x0, y0), (x1, y1) in zip(puntos, puntos[1:]):
            l.linea(x0, y0, x1, y1, c["eq_barra"])


def crear_reproductor(c=None):
    return PanelReproductor()


def crear_ecualizador(c=None):
    return PanelEcualizador()


ALTO_PIE_LISTA = 30


class PanelPieLista:
    """Barra inferior de la lista: AÑADIR, QUITAR, SELEC., MÁS y LISTA (aleatorio y repetir)."""

    def __init__(self):
        self.superficie = Superficie(400, ALTO_PIE_LISTA, self._fondo, ajustador=self.ajustar)
        s = self.superficie.agregar
        self.anadir = s(Boton(6, 6, 44, 18, texto="AÑADIR", tam=6))
        self.quitar = s(Boton(52, 6, 44, 18, texto="QUITAR", tam=6))
        self.seleccion = s(Boton(98, 6, 44, 18, texto="SELEC.", tam=6))
        self.mas = s(Boton(144, 6, 34, 18, texto="MÁS", tam=6))
        self.opciones = s(Boton(180, 6, 46, 18, texto="LISTA", tam=6))

    def ajustar(self, ancho):
        """Al estirar la ventana, el fondo de la barra la cubre entera."""
        self.superficie.ancho = ancho

    @staticmethod
    def _fondo(l, ancho, alto, c):
        pintores.bisel(l, 0, 0, ancho - 1, alto - 1, c["bisel_claro"], c["bisel_oscuro"], c["fondo_ventana"])
