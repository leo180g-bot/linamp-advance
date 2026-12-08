"""Piezas de Tk que dibujan con los pintores: una superficie interactiva, la barra de título de
las ventanas que cambian de tamaño y la marquesina con el título que se desplaza."""
import tkinter as tk
from tkinter import font as tkfont

from interfaz import pintores, temas
from interfaz.lienzo import LienzoTk, familia_base


class LienzoSuperficie(tk.Canvas):
    """Un Canvas que muestra una Superficie y le pasa los clics y arrastres del ratón."""

    def __init__(self, padre, superficie, tema):
        super().__init__(padre, width=superficie.ancho, height=superficie.alto, highlightthickness=0, bd=0)
        self.superficie, self._tema = superficie, tema
        self._lienzo = LienzoTk(self)
        self.bind("<ButtonPress-1>", lambda e: self._evento("presionar", e))
        self.bind("<B1-Motion>", lambda e: self._evento("mover", e))
        self.bind("<ButtonRelease-1>", lambda e: self._evento("soltar", e))
        if hasattr(superficie, "ajustar_a"):
            self.bind("<Configure>", self._al_cambiar_tamano)
        self.poner_tema(tema)

    def _al_cambiar_tamano(self, e):
        self.superficie.ajustar_a(e.width)
        self.redibujar()

    def _evento(self, nombre, e):
        getattr(self.superficie, nombre)(e.x, e.y)
        self.redibujar()

    def poner_tema(self, tema):
        self._tema = tema
        self.configure(background=temas.colores(tema)["fondo_ventana"])
        self.redibujar()

    def redibujar(self):
        self._lienzo.limpiar()
        self.superficie.dibujar(self._lienzo, temas.colores(self._tema))


class BarraTitulo(tk.Canvas):
    """Barra de título de una ventana que se estira (lista y biblioteca)."""

    def __init__(self, padre, texto, tema):
        super().__init__(padre, height=14, highlightthickness=0, bd=0)
        self.texto, self._tema = texto, tema
        self._lienzo = LienzoTk(self)
        self.bind("<Configure>", lambda e: self.redibujar())

    def poner_tema(self, tema):
        self._tema = tema
        self.redibujar()

    def redibujar(self):
        ancho = max(40, self.winfo_width())
        tipografia = tkfont.Font(family=familia_base(), size=7, weight="bold")
        self._lienzo.limpiar()
        pintores.barra_titulo(self._lienzo, ancho, 14, self.texto, temas.colores(self._tema),
                              tipografia.measure(self.texto))


class Marquesina(tk.Canvas):
    """Texto de la pantalla LCD; si no cabe, se desplaza. Se coloca encima del hueco del reproductor."""

    PASO = 2
    INTERVALO = 140

    def __init__(self, padre, tema):
        super().__init__(padre, highlightthickness=0, bd=0)
        self._tema, self._texto, self._desplazamiento = tema, "", 0
        self._tipografia = tkfont.Font(family=familia_base(), size=7)
        self._tarea = None
        self.poner_tema(tema)
        self._avanzar()

    def poner_tema(self, tema):
        self._tema = tema
        c = temas.colores(tema)
        self.configure(background=c["lcd_fondo"])
        self._dibujar()

    def poner_texto(self, texto):
        if texto != self._texto:
            self._texto, self._desplazamiento = texto, 0
            self._dibujar()

    def _dibujar(self):
        c = temas.colores(self._tema)
        self.delete("all")
        y = max(6, self.winfo_height() // 2)
        self.create_text(2 - self._desplazamiento, y, text=self._texto, anchor="w", fill=c["lcd_texto"],
                         font=self._tipografia)
        ancho_texto = self._tipografia.measure(self._texto)
        if ancho_texto > self.winfo_width() - 4:  # dar la vuelta: se ve el inicio detrás del final
            self.create_text(2 - self._desplazamiento + ancho_texto + 30, y, text=self._texto, anchor="w",
                             fill=c["lcd_texto"], font=self._tipografia)

    def _avanzar(self):
        ancho_texto = self._tipografia.measure(self._texto)
        if ancho_texto > self.winfo_width() - 4:
            self._desplazamiento = (self._desplazamiento + self.PASO) % (ancho_texto + 30)
            self._dibujar()
        self._tarea = self.after(self.INTERVALO, self._avanzar)

    def destroy(self):
        if self._tarea is not None:
            self.after_cancel(self._tarea)
        super().destroy()
