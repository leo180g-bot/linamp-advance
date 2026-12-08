"""Panel de carátula / visualización (a la derecha de la lista de reproducción)."""
import math
import random
import tkinter as tk
from tkinter import ttk

from interfaz.widgets_tk import BarraTitulo
from nucleo import registro_errores
from servicios import caratula as svc_caratula

log = registro_errores.obtener("visualizacion")


class ModuloVisualizacion(ttk.Frame):
    nombre = "visualizacion"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._pista = None
        self._cover_img = None
        self._viz_after = None
        self._viz_params = None
        self._viz_t = 0.0
        self._construir()
        ctx.bus.suscribir("pista_iniciada", self._al_iniciar_pista)
        ctx.bus.suscribir("pista_detenida", self._al_detener)
        ctx.bus.suscribir("tema_cambiado", self._barra.poner_tema)
        ctx.bus.suscribir("letras_apariencia_cambiada", lambda *_: self._refrescar())

    def _construir(self):
        cfg = self.ctx.config
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._barra = BarraTitulo(self, "CARÁTULA / VISUALIZACIÓN", cfg.obtener("tema"))
        self._barra.grid(row=0, column=0, sticky="ew")

        cuerpo = ttk.Frame(self)
        cuerpo.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        cuerpo.columnconfigure(0, weight=1)
        cuerpo.rowconfigure(0, weight=1)

        self._cover_label = tk.Label(cuerpo, text="", anchor="center")
        self._cover_label.grid(row=0, column=0, sticky="nsew")

        self._viz_canvas = tk.Canvas(cuerpo, width=220, height=220, highlightthickness=0, bd=0)
        self._viz_canvas.grid(row=0, column=0, sticky="nsew")
        self._viz_canvas.grid_remove()

        self._estado = tk.StringVar(value="Sin carátula")
        ttk.Label(cuerpo, textvariable=self._estado, anchor="center").grid(row=1, column=0, sticky="ew", pady=(4, 0))

    def _modo_panel_derecho(self):
        return (self.ctx.config.obtener("letras_panel_derecho") or "caratula").strip().lower()

    def _al_iniciar_pista(self, pista):
        self._pista = dict(pista or {})
        self._actualizar(pista)

    def _al_detener(self):
        # mantener última carátula/visualización
        pass

    def _refrescar(self):
        self._actualizar(self._pista)

    def _limpiar_caratula(self):
        self._cover_img = None
        try:
            self._cover_label.configure(image="", text="")
        except Exception:
            pass

    def _detener_visualizacion(self):
        if self._viz_after is not None:
            try:
                self.after_cancel(self._viz_after)
            except Exception:
                pass
            self._viz_after = None
        try:
            self._viz_canvas.delete("all")
            self._viz_canvas.grid_remove()
        except Exception:
            pass

    def _randomizar_visualizacion(self):
        paletas = [
            ("#0a0e14", ["#39ff14", "#00e5ff", "#ffe600"]),
            ("#101018", ["#ff4fd8", "#7c4dff", "#00e5ff"]),
            ("#0b1020", ["#ff9800", "#ff5252", "#ffd740"]),
            ("#08140f", ["#7CFC00", "#00ffaa", "#40c4ff"]),
            ("#140b14", ["#ff6ec7", "#ffa726", "#fff176"]),
        ]
        bg, cols = random.choice(paletas)
        tipo = (self.ctx.config.obtener("visualizacion_tipo") or "aleatorio").strip().lower()
        if tipo not in ("barras", "ondas", "mixto", "aleatorio"):
            tipo = "aleatorio"
        modo = random.choice(["barras", "ondas", "mixto"]) if tipo == "aleatorio" else tipo
        self._viz_params = {
            "bg": bg,
            "cols": cols,
            "n": random.randint(10, 28),
            "modo": modo,
            "vel": random.uniform(0.6, 1.8),
            "fase": random.uniform(0, math.pi * 2),
            "seed": random.random() * 100,
        }
        try:
            self._viz_canvas.configure(bg=bg)
        except Exception:
            pass

    def _mostrar_visualizacion(self):
        if not self._viz_params:
            self._randomizar_visualizacion()
        try:
            self._cover_label.grid_remove()
            self._viz_canvas.grid()
        except Exception:
            return
        self._estado.set("Visualización")
        self._dibujar_visualizacion()

    def _dibujar_visualizacion(self):
        if self._modo_panel_derecho() != "visualizacion":
            self._detener_visualizacion()
            return
        if not self.winfo_exists():
            return
        p = self._viz_params or {}
        c = self._viz_canvas
        try:
            w = max(120, int(c.winfo_width() or 220))
            h = max(120, int(c.winfo_height() or 220))
            c.delete("all")
            c.configure(bg=p.get("bg", "#111"))
            n = p.get("n", 16)
            t = (getattr(self, "_viz_t", 0.0) + 0.12 * p.get("vel", 1.0))
            self._viz_t = t
            cols = p.get("cols", ["#39ff14"])
            modo = p.get("modo", "barras")
            if modo in ("barras", "mixto"):
                bw = max(2, w / n)
                for i in range(n):
                    v = (math.sin(t + i * 0.55 + p.get("fase", 0)) + 1) / 2
                    v2 = (math.sin(t * 1.3 + i * 0.25 + p.get("seed", 0)) + 1) / 2
                    val = (0.55 * v + 0.45 * v2)
                    bh = max(4, int(val * (h - 10)))
                    x0 = i * bw + 1
                    x1 = (i + 1) * bw - 2
                    color = cols[i % len(cols)]
                    c.create_rectangle(x0, h - bh, x1, h - 2, fill=color, outline="")
            if modo in ("ondas", "mixto"):
                puntos = []
                for x in range(0, w + 6, 6):
                    y = h/2 + math.sin(t * 1.2 + x * 0.05 + p.get("fase", 0)) * (h * 0.22)
                    y += math.sin(t * 0.7 + x * 0.02) * (h * 0.08)
                    puntos.extend([x, y])
                if len(puntos) >= 4:
                    c.create_line(*puntos, fill=cols[-1], width=2, smooth=True)
            c.create_rectangle(1, 1, w-1, h-1, outline=cols[0])
        except Exception:
            pass
        self._viz_after = self.after(80, self._dibujar_visualizacion)

    def _actualizar(self, pista):
        if self._modo_panel_derecho() == "visualizacion":
            self._limpiar_caratula()
            self._randomizar_visualizacion()
            self._mostrar_visualizacion()
            return
        self._detener_visualizacion()
        ruta = (pista or {}).get("ruta", "")
        try:
            ruta_img, data, mime = svc_caratula.obtener(ruta)
        except Exception:
            ruta_img, data, mime = None, None, None
        if not ruta_img and not data:
            self._limpiar_caratula()
            try:
                self._cover_label.grid()
            except Exception:
                pass
            self._estado.set("Sin carátula")
            return
        img = None
        try:
            from PIL import Image, ImageTk
            import io
            if data:
                src = Image.open(io.BytesIO(data))
            else:
                src = Image.open(ruta_img)
            try:
                resample = Image.Resampling.LANCZOS
            except Exception:
                resample = Image.LANCZOS
            src.thumbnail((260, 260), resample)
            img = ImageTk.PhotoImage(src)
        except Exception:
            img = None
        if img is None:
            try:
                if ruta_img and ruta_img.lower().endswith((".png", ".gif", ".ppm")):
                    img = tk.PhotoImage(file=ruta_img)
                    w, h = img.width(), img.height()
                    factor = max(1, max(w, h) // 260)
                    if factor > 1:
                        img = img.subsample(factor, factor)
                elif data and (mime or "").lower() in ("image/png", "image/gif"):
                    img = tk.PhotoImage(data=data)
            except Exception:
                img = None
        if img is None:
            self._limpiar_caratula()
            self._estado.set("Sin carátula")
            return
        self._cover_img = img
        try:
            self._cover_label.configure(image=img, text="")
            self._cover_label.grid()
            self._estado.set("")
        except Exception:
            self._limpiar_caratula()
            self._estado.set("Sin carátula")
