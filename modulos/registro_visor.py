"""Módulo 5 - Registro: muestra los mensajes y errores de todos los módulos."""
import tkinter as tk
from tkinter import ttk

from interfaz import temas
from nucleo import registro_errores

MAX_LINEAS = 500
COLORES_NIVEL = {"WARNING": "#d29922", "ERROR": "#e5534b", "CRITICAL": "#e5534b"}


class ModuloRegistro(ttk.Frame):
    nombre = "registro"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self.columnconfigure(0, weight=1)
        cabecera = ttk.Frame(self)
        cabecera.grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=(4, 2))
        ttk.Label(cabecera, text="Registro", style="Titulo.TLabel").pack(side="left")
        ttk.Button(cabecera, text="Limpiar", command=self._limpiar).pack(side="right")
        self._texto = tk.Text(self, height=7, wrap="word", state="disabled",
                              borderwidth=0, highlightthickness=0, font="TkFixedFont")
        barra = ttk.Scrollbar(self, orient="vertical", command=self._texto.yview)
        self._texto.configure(yscrollcommand=barra.set)
        self._texto.grid(row=1, column=0, sticky="ew", padx=(6, 0), pady=(0, 6))
        barra.grid(row=1, column=1, sticky="ns", pady=(0, 6))
        self._colorear(ctx.config.obtener("tema"))
        ctx.bus.suscribir("tema_cambiado", self._colorear)
        self._revisar_cola()

    def _colorear(self, nombre):
        c = temas.colores(nombre)
        self._texto.configure(background=c["campo"], foreground=c["texto"],
                              insertbackground=c["texto"])
        for nivel, color in COLORES_NIVEL.items():
            self._texto.tag_configure(nivel, foreground=color)

    def _limpiar(self):
        self._texto.configure(state="normal")
        self._texto.delete("1.0", "end")
        self._texto.configure(state="disabled")

    def _revisar_cola(self):
        nuevos = 0
        self._texto.configure(state="normal")
        try:
            while nuevos < 100:
                nivel, linea = registro_errores.COLA.get_nowait()
                self._texto.insert("end", linea + "\n", nivel)
                nuevos += 1
        except Exception:
            pass  # cola vacía
        if nuevos:
            lineas = int(self._texto.index("end-1c").split(".")[0])
            if lineas > MAX_LINEAS:
                self._texto.delete("1.0", "%d.0" % (lineas - MAX_LINEAS))
            self._texto.see("end")
        self._texto.configure(state="disabled")
        self.after(400, self._revisar_cola)
