"""Superficies: ventanas dibujadas a mano (reproductor, ecualizador...) con botones y
deslizadores propios, como en Winamp. Esta parte no usa Tk: recibe «eventos» con coordenadas y
dibuja sobre un lienzo, así se puede probar entera sin abrir ventanas.
"""
from interfaz import pintores


class Elemento:
    def __init__(self, x, y, ancho, alto):
        self.x, self.y, self.ancho, self.alto = x, y, ancho, alto

    def contiene(self, px, py):
        return self.x <= px < self.x + self.ancho and self.y <= py < self.y + self.alto

    def dibujar(self, l, c):
        pass

    def presionar(self, px, py):
        return False  # True = este elemento captura el ratón hasta soltarlo (arrastre)

    def mover(self, px, py):
        pass

    def soltar(self, px, py):
        pass


class Rotulo(Elemento):
    """Texto suelto. 'color' es el nombre de un color de la paleta."""

    def __init__(self, x, y, texto, color="texto", ancla="izq", tam=6, negrita=False):
        super().__init__(x, y, 0, 0)
        self.texto, self.color, self.ancla, self.tam, self.negrita = texto, color, ancla, tam, negrita

    def dibujar(self, l, c):
        l.texto(self.x, self.y, self.texto, c[self.color], self.ancla, self.tam, self.negrita)


class Boton(Elemento):
    def __init__(self, x, y, ancho, alto, icono=None, texto=None, comando=None, activable=False,
                 con_led=False, tam=6, indicador=False):
        super().__init__(x, y, ancho, alto)
        self.icono, self.texto, self.comando = icono, texto, comando
        self.activable, self.con_led, self.tam = activable, con_led, tam
        self.indicador = indicador  # muestra la marca de «encendido» aunque 'activo' lo cambie quien lo usa
        self.activo = False
        self.presionado = False
        self.extra = ""  # texto pequeño sobre el icono (p. ej. el «1» de repetir una pista)

    def dibujar(self, l, c):
        if self.texto:
            pintores.boton_texto(l, self.x, self.y, self.ancho, self.alto, self.texto, c, self.presionado,
                                 self.activo if self.con_led else None, self.tam)
            return
        pintores.boton(l, self.x, self.y, self.ancho, self.alto, c, self.presionado)
        if self.icono:
            pintores.icono(l, self.icono, self.x, self.y, self.ancho, self.alto, c["boton_texto"], self.presionado)
        if (self.activable or self.indicador) and self.activo:  # los botones de modo encendidos se ven iluminados
            l.rect(self.x + 2, self.y + self.alto - 3, self.x + self.ancho - 3, self.y + self.alto - 2, c["led_encendido"])
        if self.extra:
            l.texto(self.x + self.ancho - 5, self.y + 5, self.extra, c["boton_texto"], "center", 5, True)

    def presionar(self, px, py):
        self.presionado = True
        return True

    def mover(self, px, py):
        self.presionado = self.contiene(px, py)

    def soltar(self, px, py):
        dentro = self.presionado and self.contiene(px, py)
        self.presionado = False
        if dentro:
            if self.activable:
                self.activo = not self.activo
            if self.comando:
                self.comando(self.activo) if self.activable else self.comando()


class Deslizador(Elemento):
    """Horizontal ('h') o vertical ('v', 1.0 arriba). El valor es una fracción de 0 a 1."""

    def __init__(self, x, y, ancho, alto, orientacion="h", valor=0.0, al_cambiar=None, al_soltar=None,
                 relleno=None, estilo="pulgar", pulgar=14):
        super().__init__(x, y, ancho, alto)
        self.orientacion, self.valor = orientacion, valor
        self.al_cambiar, self.al_soltar = al_cambiar, al_soltar
        self.relleno, self.estilo, self.pulgar = relleno, estilo, pulgar
        self.arrastrando = False

    def poner(self, fraccion):
        """Cambia el valor sin avisar (se usa al actualizar desde el motor)."""
        if not self.arrastrando:
            self.valor = max(0.0, min(1.0, fraccion))

    def _fraccion(self, px, py):
        if self.orientacion == "h":
            recorrido = max(1, self.ancho - self.pulgar)
            return (px - self.x - self.pulgar / 2.0) / recorrido
        recorrido = max(1, self.alto - self.pulgar)
        return 1.0 - (py - self.y - self.pulgar / 2.0) / recorrido

    def _poner_desde(self, px, py):
        self.valor = max(0.0, min(1.0, self._fraccion(px, py)))
        if self.al_cambiar:
            self.al_cambiar(self.valor)

    def dibujar(self, l, c):
        if self.orientacion == "h":
            relleno = c[self.relleno] if self.relleno else None
            pintores.deslizador_h(l, self.x, self.y, self.ancho, self.alto, self.valor, c, relleno,
                                  self.pulgar, self.estilo)
        else:
            pintores.deslizador_v(l, self.x, self.y, self.alto, self.valor, c, self.ancho, self.pulgar)

    def presionar(self, px, py):
        self.arrastrando = True
        self._poner_desde(px, py)
        return True

    def mover(self, px, py):
        if self.arrastrando:
            self._poner_desde(px, py)

    def soltar(self, px, py):
        if self.arrastrando:
            self.arrastrando = False
            if self.al_soltar:
                self.al_soltar(self.valor)


class Pintado(Elemento):
    """Elemento que se dibuja con una función propia: f(lienzo, paleta, elemento)."""

    def __init__(self, x, y, ancho, alto, funcion):
        super().__init__(x, y, ancho, alto)
        self.funcion = funcion

    def dibujar(self, l, c):
        self.funcion(l, c, self)


class Superficie:
    """Conjunto de elementos sobre un fondo. El fondo es una función f(lienzo, ancho, alto, paleta)."""

    def __init__(self, ancho, alto, fondo, elementos=None, ajustador=None):
        self.ancho, self.alto, self.fondo = ancho, alto, fondo
        self.elementos = list(elementos or [])
        self._capturado = None
        if ajustador:  # para ventanas que se estiran: ajustador(ancho) recoloca los elementos
            self.ajustar_a = ajustador

    def agregar(self, elemento):
        self.elementos.append(elemento)
        return elemento

    def dibujar(self, l, c):
        self.fondo(l, self.ancho, self.alto, c)
        for elemento in self.elementos:
            elemento.dibujar(l, c)

    def presionar(self, px, py):
        for elemento in reversed(self.elementos):
            if elemento.contiene(px, py) and elemento.presionar(px, py):
                self._capturado = elemento
                return True
        return False

    def mover(self, px, py):
        if self._capturado is not None:
            self._capturado.mover(px, py)

    def soltar(self, px, py):
        if self._capturado is not None:
            capturado, self._capturado = self._capturado, None
            capturado.soltar(px, py)
