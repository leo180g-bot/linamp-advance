"""Generador automático de listas de reproducción por criterios."""
import tkinter as tk
from tkinter import ttk

from interfaz.widgets_tk import BarraTitulo


class ModuloGeneradorListas(ttk.Frame):
    nombre = "generador"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._construir()
        ctx.bus.suscribir("tema_cambiado", self._barra.poner_tema)

    def _construir(self):
        cfg = self.ctx.config
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._barra = BarraTitulo(self, "GENERADOR DE LISTA", cfg.obtener("tema"))
        self._barra.grid(row=0, column=0, sticky="ew")

        cuerpo = ttk.Frame(self, padding=8)
        cuerpo.grid(row=1, column=0, sticky="nsew")
        cuerpo.columnconfigure(1, weight=1)

        self._genero = tk.StringVar()
        self._artista = tk.StringVar()
        self._album = tk.StringVar()
        self._anio = tk.StringVar()
        self._carpeta = tk.StringVar()
        self._texto = tk.StringVar()
        self._limite = tk.StringVar(value="20")
        self._aleatorio = tk.BooleanVar(value=True)

        filas = [
            ("Género / ritmo", self._genero),
            ("Artista / banda", self._artista),
            ("Álbum", self._album),
            ("Año (o rango)", self._anio),
            ("Carpeta contiene", self._carpeta),
            ("Texto libre", self._texto),
        ]
        for i, (label, var) in enumerate(filas):
            ttk.Label(cuerpo, text=label).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(cuerpo, textvariable=var).grid(row=i, column=1, sticky="ew", padx=(6, 0), pady=2)

        r = len(filas)
        fila_opts = ttk.Frame(cuerpo)
        fila_opts.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        ttk.Label(fila_opts, text="Cantidad").pack(side="left")
        ttk.Spinbox(fila_opts, from_=1, to=500, textvariable=self._limite, width=5).pack(side="left", padx=(6, 10))
        ttk.Checkbutton(fila_opts, text="Aleatorio", variable=self._aleatorio).pack(side="left")

        r += 1
        btns = ttk.Frame(cuerpo)
        btns.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(10, 2))
        ttk.Button(btns, text="Generar y agregar", command=self._generar_agregar).pack(side="left")
        ttk.Button(btns, text="Generar y reemplazar", command=self._generar_reemplazar).pack(side="left", padx=(6, 0))
        ttk.Button(btns, text="Limpiar", command=self._limpiar).pack(side="left", padx=(6, 0))

        r += 1
        self._estado = tk.StringVar(value="Elegí criterios y generá una lista.")
        ttk.Label(cuerpo, textvariable=self._estado, wraplength=260, justify="left").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0))

        # ejemplo útil
        ttk.Label(cuerpo, text="Ej.: Género=rock, Cantidad=20, Aleatorio.", style="Suave.TLabel",
                  wraplength=260, justify="left").grid(row=r+1, column=0, columnspan=2, sticky="w", pady=(8, 0))

    def _criterios(self):
        try:
            limite = int(float(self._limite.get() or 20))
        except Exception:
            limite = 20
        return dict(
            genero=self._genero.get(),
            artista=self._artista.get(),
            album=self._album.get(),
            anio=self._anio.get(),
            ruta_contiene=self._carpeta.get(),
            texto=self._texto.get(),
            limite=limite,
            aleatorio=bool(self._aleatorio.get()),
        )

    def _obtener(self):
        c = self._criterios()
        try:
            pistas = self.ctx.db.generar_lista(**c)
        except Exception as e:
            self._estado.set(f"Error: {e}")
            return []
        return pistas

    def _generar_agregar(self):
        pistas = self._obtener()
        if not pistas:
            if not self._estado.get().startswith("Error"):
                self._estado.set("No se encontraron pistas con esos criterios.")
            return
        self.ctx.bus.emitir("agregar_pistas", pistas, False)
        self._estado.set(f"Se agregaron {len(pistas)} pista(s) a la lista.")

    def _generar_reemplazar(self):
        pistas = self._obtener()
        if not pistas:
            if not self._estado.get().startswith("Error"):
                self._estado.set("No se encontraron pistas con esos criterios.")
            return
        self.ctx.bus.emitir("agregar_pistas", pistas, True)
        self._estado.set(f"Lista reemplazada con {len(pistas)} pista(s).")

    def _limpiar(self):
        for v in (self._genero, self._artista, self._album, self._anio, self._carpeta, self._texto):
            v.set("")
        self._limite.set("20")
        self._aleatorio.set(True)
        self._estado.set("Criterios limpiados.")
