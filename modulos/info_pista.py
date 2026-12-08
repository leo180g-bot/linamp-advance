"""Ventana de información de una pista (Wikipedia / datos del medio)."""
import queue
import threading
import tkinter as tk
from tkinter import ttk

from servicios import letras as servicio_letras

TEMAS = {
    "claro": {"bg": "#ffffff", "fg": "#1a1a1a", "insert": "#1a1a1a", "select_bg": "#cce5ff"},
    "oscuro": {"bg": "#1e1e1e", "fg": "#e6e6e6", "insert": "#e6e6e6", "select_bg": "#444444"},
}


class VentanaInfoPista(tk.Toplevel):
    def __init__(self, padre, ctx, pista):
        super().__init__(padre)
        self.ctx = ctx
        self.pista = dict(pista or {})
        self._cola = queue.Queue()
        titulo = self.pista.get("titulo") or self.pista.get("ruta") or "Información"
        artista = (self.pista.get("artista") or "").strip()
        cab = f"{artista} - {titulo}" if artista else str(titulo)
        self.title(f"Información — {cab}")
        self.geometry("700x520")
        self.minsize(420, 300)
        self.transient(padre)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        top = ttk.Frame(self, padding=8)
        top.pack(fill="both", expand=True)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)

        self._estado = tk.StringVar(value="Buscando información…")
        ttk.Label(top, text=cab, font=("TkDefaultFont", 10, "bold"), anchor="w").grid(row=0, column=0, sticky="ew")
        marco = ttk.Frame(top)
        marco.grid(row=1, column=0, sticky="nsew", pady=(8, 6))
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        self._texto = tk.Text(marco, wrap="word", borderwidth=1, relief="solid")
        scroll = ttk.Scrollbar(marco, orient="vertical", command=self._texto.yview)
        self._texto.configure(yscrollcommand=scroll.set)
        self._texto.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        ttk.Label(top, textvariable=self._estado, anchor="w").grid(row=2, column=0, sticky="ew")

        btns = ttk.Frame(top)
        btns.grid(row=3, column=0, sticky="e", pady=(6, 0))
        ttk.Button(btns, text="Cerrar", command=self.destroy).pack(side="right")

        self._aplicar_apariencia()
        try:
            self.ctx.bus.suscribir("letras_apariencia_cambiada", lambda *_: self._aplicar_apariencia() if self.winfo_exists() else None)
        except Exception:
            pass
        self._cargar()
        self.after(200, self._revisar_cola)

    def _aplicar_apariencia(self):
        cfg = self.ctx.config
        familia = (cfg.obtener("info_texto_fuente") or "Sans")
        try:
            tamano = max(8, min(48, int(cfg.obtener("info_texto_tamano") or 11)))
        except Exception:
            tamano = 11
        tema = cfg.obtener("info_tema") or "claro"
        colores = TEMAS.get(tema, TEMAS["claro"])
        try:
            self._texto.configure(font=(familia, tamano), bg=colores["bg"], fg=colores["fg"],
                                  insertbackground=colores["insert"], selectbackground=colores["select_bg"])
        except Exception:
            pass

    def _poner(self, texto):
        self._texto.configure(state="normal")
        self._texto.delete("1.0", "end")
        self._texto.insert("1.0", texto or "")
        self._texto.configure(state="disabled")

    def _cargar(self):
        pista = self.pista
        # Podcast / info local rápida
        if (pista.get("tipo") or "").lower() == "podcast" or pista.get("podcast") or pista.get("enlace"):
            partes = []
            for k, label in (("titulo","Título"),("artista","Programa"),("album","Podcast"),("enlace","Enlace"),("descripcion","Descripción")):
                v = (pista.get(k) or "").strip()
                if v:
                    partes.append(f"{label}: {v}")
            if partes:
                self._poner("\n".join(partes))
                self._estado.set("Información del episodio")
                return
        artista = (pista.get("artista") or "").strip()
        titulo = (pista.get("titulo") or "").strip()
        if not artista and not titulo:
            self._poner("No hay datos para buscar información.")
            self._estado.set("")
            return
        self._estado.set("Buscando información en internet…")
        fuente = self.ctx.config.obtener("info_fuente")

        def trabajo():
            try:
                texto = servicio_letras.descargar_info(artista, titulo, fuente)
                self._cola.put(("ok", texto))
            except Exception as e:
                self._cola.put(("error", str(e)))

        threading.Thread(target=trabajo, name="info-pista", daemon=True).start()

    def _revisar_cola(self):
        try:
            while True:
                tipo, dato = self._cola.get_nowait()
                if tipo == "ok":
                    self._poner(dato or "No se encontró información.")
                    self._estado.set("")
                else:
                    self._poner("No se pudo obtener información.\n\n" + str(dato))
                    self._estado.set("Error")
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self._revisar_cola)
