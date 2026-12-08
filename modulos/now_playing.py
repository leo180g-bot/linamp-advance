"""Ventana Now Playing / carátula grande y letras."""
import json
import os
import tkinter as tk
from tkinter import ttk

from servicios import caratula as svc_caratula
from servicios import letras as servicio_letras
from nucleo import rutas
from nucleo.utilidades import es_url


class VentanaNowPlaying:
    def __init__(self, ctx):
        self.ctx = ctx
        self.win = None
        self._after = None
        self._track = None
        self._img = None
        self._lrc = []
        self._lrc_idx = -1
        self._lrc_offset_ms = 0
        self._ultima_pista = None
        self._cover_source = None
        self._cover_path = None
        self._cover_after = None
        # Registrar pista actual aunque la ventana aún no esté abierta.
        self.ctx.bus.suscribir("pista_iniciada", self._guardar_pista)
        self.ctx.bus.suscribir("pista_detenida", lambda _p=None: self._guardar_pista(None))

    def _guardar_pista(self, pista=None):
        self._ultima_pista = pista
        if self.win is None or not self.win.winfo_exists():
            return
        if pista:
            self._refrescar_pista(pista)
        else:
            self._on_detener()

    def mostrar(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.lift()
            return
        self._construir()
        pista = self._ultima_pista or getattr(self.ctx, "pista_actual", None)
        if not pista:
            # Fallback por compatibilidad si algún motor expone pista_actual().
            try:
                pista = self.ctx.motor.pista_actual() if hasattr(self.ctx.motor, "pista_actual") else None
            except Exception:
                pista = None
        self._refrescar_pista(pista)
        self._tick()

    def _construir(self):
        win = tk.Toplevel(self.ctx.raiz)
        win.title("Now Playing (carátula grande y letras) - Linamp advance")
        win.geometry("980x640")
        win.minsize(640, 420)
        win.configure(bg="#111111")
        self.win = win
        win.protocol("WM_DELETE_WINDOW", self._cerrar)

        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)

        top = tk.Frame(win, bg="#111111")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        top.columnconfigure(0, weight=1)
        self.lbl_titulo = tk.Label(top, text="Sin reproducción", fg="#ffffff", bg="#111111", font=("Sans", 20, "bold"), anchor="w")
        self.lbl_titulo.grid(row=0, column=0, sticky="ew")
        self.lbl_artista = tk.Label(top, text="", fg="#bbbbbb", bg="#111111", font=("Sans", 13), anchor="w")
        self.lbl_artista.grid(row=1, column=0, sticky="ew", pady=(2,0))
        self.lbl_meta = tk.Label(top, text="", fg="#888888", bg="#111111", font=("Sans", 10), anchor="w")
        self.lbl_meta.grid(row=2, column=0, sticky="ew", pady=(2,0))

        # Área central redimensionable: carátula | letras
        self._paned = ttk.PanedWindow(win, orient="horizontal")
        self._paned.grid(row=1, column=0, sticky="nsew", padx=16, pady=8)

        left = tk.Frame(self._paned, bg="#111111")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.cover = tk.Label(left, text="Sin carátula", fg="#888", bg="#1a1a1a")
        self.cover.grid(row=0, column=0, sticky="nsew")
        self.cover.bind("<Configure>", self._al_redimensionar_cover)
        self._cover_source = None
        self._cover_after = None
        self._paned.add(left, weight=2)

        right = tk.Frame(self._paned, bg="#111111")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.text = tk.Text(right, wrap="word", bg="#111111", fg="#dddddd", insertbackground="#fff", bd=0, highlightthickness=0, font=("Sans", 16))
        self.text.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(right, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns")
        self.text.tag_configure("actual", foreground="#ffe066", font=("Sans", 18, "bold"))
        self.text.tag_configure("normal", foreground="#cccccc")
        self.text.tag_configure("center", justify="center")
        self.text.configure(state="disabled")
        self._aplicar_apariencia_letras()

        # Ajuste de sincronización de letras
        sync = tk.Frame(right, bg="#111111")
        sync.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        tk.Label(sync, text="Sync letras:", fg="#aaaaaa", bg="#111111", font=("Sans", 9)).pack(side="left")
        tk.Button(sync, text="-0.5s", command=lambda: self._ajustar_offset(-500), bg="#222", fg="#eee",
                  activebackground="#333", activeforeground="#fff", bd=0, padx=8, pady=2).pack(side="left", padx=(8, 2))
        tk.Button(sync, text="+0.5s", command=lambda: self._ajustar_offset(500), bg="#222", fg="#eee",
                  activebackground="#333", activeforeground="#fff", bd=0, padx=8, pady=2).pack(side="left", padx=2)
        tk.Button(sync, text="0", command=lambda: self._ajustar_offset(None), bg="#222", fg="#eee",
                  activebackground="#333", activeforeground="#fff", bd=0, padx=8, pady=2).pack(side="left", padx=2)
        self.lbl_offset = tk.Label(sync, text="0.0s", fg="#bbbbbb", bg="#111111", font=("Sans", 9))
        self.lbl_offset.pack(side="left", padx=(8, 0))
        self._paned.add(right, weight=3)

        bottom = tk.Frame(win, bg="#111111")
        bottom.grid(row=2, column=0, sticky="ew", padx=16, pady=(6,14))
        bottom.columnconfigure(1, weight=1)
        controles = tk.Frame(bottom, bg="#111111")
        controles.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0,12))
        for txt, cmd in (("⏮", lambda: self.ctx.bus.emitir("pedir_anterior")),
                         ("▶/⏸", self._alternar),
                         ("⏹", self._detener),
                         ("⏭", lambda: self.ctx.bus.emitir("pedir_siguiente"))):
            tk.Button(controles, text=txt, command=cmd, bg="#222", fg="#eee", activebackground="#333",
                      activeforeground="#fff", bd=0, padx=10, pady=4).pack(side="left", padx=2)
        self.lbl_tiempo = tk.Label(bottom, text="0:00 / 0:00", fg="#bbbbbb", bg="#111111", font=("Sans", 11))
        self.lbl_tiempo.grid(row=0, column=1, sticky="e")
        self.progress = ttk.Progressbar(bottom, orient="horizontal", mode="determinate", maximum=1000)
        self.progress.grid(row=1, column=1, sticky="ew", pady=(6,0))

        # eventos
        self.ctx.bus.suscribir("letras_apariencia_cambiada", lambda *_: self._aplicar_apariencia_letras())
        win.after(80, self._ajustar_sash_inicial)

    def _cerrar(self):
        if self._after:
            try:
                self.win.after_cancel(self._after)
            except Exception:
                pass
            self._after = None
        if getattr(self, "_cover_after", None):
            try:
                self.win.after_cancel(self._cover_after)
            except Exception:
                pass
            self._cover_after = None
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None

    def _ajustar_sash_inicial(self):
        if self.win is None or not self.win.winfo_exists():
            return
        try:
            total = max(1, int(self._paned.winfo_width()))
            # Aproximadamente 45% carátula / 55% letras al abrir.
            self._paned.sashpos(0, max(220, int(total * 0.45)))
        except Exception:
            pass

    def _aplicar_apariencia_letras(self):
        if self.win is None or not self.win.winfo_exists():
            return
        cfg = self.ctx.config
        familia = (cfg.obtener("letras_fuente") or "Sans")
        try:
            tamano = max(8, min(48, int(cfg.obtener("letras_tamano") or 16)))
        except Exception:
            tamano = 16
        centrado = bool(cfg.obtener("letras_centrado"))
        try:
            self.text.configure(font=(familia, tamano))
            tam_actual = min(72, tamano + 2)
            self.text.tag_configure("actual", foreground="#ffe066", font=(familia, tam_actual, "bold"))
            self.text.tag_configure("center", justify="center" if centrado else "left")
            # Reaplicar alineación al contenido ya cargado.
            estado = str(self.text.cget("state"))
            self.text.configure(state="normal")
            self.text.tag_add("center", "1.0", "end")
            self.text.configure(state=estado)
        except Exception:
            pass

    def _on_pista(self, pista=None):
        if self.win is None or not self.win.winfo_exists():
            return
        self._refrescar_pista(pista)

    def _on_detener(self, _p=None):
        if self.win is None or not self.win.winfo_exists():
            return
        self._track = None
        self._lrc = []
        self._lrc_idx = -1
        self._lrc_offset_ms = 0
        self.lbl_titulo.configure(text="Sin reproducción")
        self.lbl_artista.configure(text="")
        try:
            self.lbl_meta.configure(text="")
        except Exception:
            pass
        self.lbl_tiempo.configure(text="0:00 / 0:00")
        self.progress.configure(value=0)
        self._set_cover(None)
        self._set_lyrics([])
        self._actualizar_label_offset()

    def _refrescar_pista(self, pista):
        if self.win is None or not self.win.winfo_exists():
            return
        self._track = pista or {}
        titulo = (self._track.get("titulo") or "Sin título")
        artista = (self._track.get("artista") or "")
        album = (self._track.get("album") or "")
        self.lbl_titulo.configure(text=titulo)
        self.lbl_artista.configure(text=" — ".join([x for x in [artista, album] if x]))
        meta = []
        if self._track.get("anio"):
            meta.append(str(self._track.get("anio")))
        if self._track.get("genero"):
            meta.append(str(self._track.get("genero")))
        br = self._track.get("bitrate")
        sr = self._track.get("frecuencia")
        ch = self._track.get("canales")
        if br:
            meta.append(f"{br} kbps")
        if sr:
            meta.append(f"{sr} kHz")
        if ch == 1:
            meta.append("Mono")
        elif ch == 2:
            meta.append("Stereo")
        ruta = self._track.get("ruta") or ""
        if ruta:
            meta.append("Stream" if ruta.startswith(("http://","https://")) else os.path.basename(ruta))
        self.lbl_meta.configure(text=" · ".join(meta))
        self._cargar_cover(self._track)
        self._cargar_letras(self._track)

    def _cargar_cover(self, pista):
        ruta = (pista or {}).get("ruta", "")
        try:
            ruta_img, data, mime = svc_caratula.obtener(ruta)
        except Exception:
            ruta_img, data, mime = None, None, None

        self._cover_source = None
        self._cover_path = ruta_img
        self._img = None

        # Preferir PIL para poder redimensionar al tamaño del cuadro.
        try:
            from PIL import Image
            import io
            if data:
                src = Image.open(io.BytesIO(data))
            elif ruta_img:
                src = Image.open(ruta_img)
            else:
                src = None
            if src is not None:
                # Copia en memoria para reescalar al cambiar tamaño.
                self._cover_source = src.copy()
                try:
                    src.close()
                except Exception:
                    pass
                self._render_cover()
                return
        except Exception:
            self._cover_source = None

        # Fallback sin PIL (solo formatos soportados por Tk): no se escala dinámicamente.
        if ruta_img and str(ruta_img).lower().endswith((".png", ".gif", ".ppm")):
            try:
                img = tk.PhotoImage(file=ruta_img)
                self._img = img
                self.cover.configure(image=img, text="")
                return
            except Exception:
                pass

        self.cover.configure(image="", text="Sin carátula")

    def _al_redimensionar_cover(self, _event=None):
        if self._cover_source is None or self.win is None or not self.win.winfo_exists():
            return
        # Debounce para evitar reescalar en cada pixel durante el arrastre.
        if getattr(self, "_cover_after", None):
            try:
                self.win.after_cancel(self._cover_after)
            except Exception:
                pass
        self._cover_after = self.win.after(80, self._render_cover)

    def _render_cover(self):
        self._cover_after = None
        if self.win is None or not self.win.winfo_exists():
            return
        src = getattr(self, "_cover_source", None)
        if src is None:
            return
        try:
            from PIL import ImageTk
        except Exception:
            return
        try:
            w = max(40, int(self.cover.winfo_width()) - 8)
            h = max(40, int(self.cover.winfo_height()) - 8)
            if w < 60 or h < 60:
                # Aún no tiene tamaño final; reintentar luego.
                self._cover_after = self.win.after(120, self._render_cover)
                return
            img = src.copy()
            try:
                resample = __import__("PIL.Image", fromlist=["Image"]).Resampling.LANCZOS
            except Exception:
                try:
                    resample = __import__("PIL.Image", fromlist=["Image"]).LANCZOS
                except Exception:
                    resample = None
            if resample is not None:
                img.thumbnail((w, h), resample)
            else:
                img.thumbnail((w, h))
            photo = ImageTk.PhotoImage(img)
            self._img = photo
            self.cover.configure(image=photo, text="")
        except Exception:
            # No romper la ventana si falla el reescalado.
            pass

    def _set_cover(self, img):
        # Compatibilidad interna.
        self._img = img
        if img is None:
            self.cover.configure(image="", text="Sin carátula")
        else:
            self.cover.configure(image=img, text="")

    def _alternar(self):
        try:
            rep = getattr(self.ctx, "modulos", {}).get("reproductor") if hasattr(self.ctx, "modulos") else None
        except Exception:
            rep = None
        # acceso directo por ventana principal no disponible aquí; usar bus/estado
        try:
            estado = self.ctx.motor.estado()
        except Exception:
            estado = "detenido"
        if estado == "detenido":
            self.ctx.bus.emitir("pedir_reproducir")
        else:
            try:
                self.ctx.motor.alternar_pausa()
            except Exception:
                pass

    def _detener(self):
        try:
            self.ctx.motor.detener()
            self.ctx.bus.emitir("pista_detenida")
        except Exception:
            pass

    def _ruta_offsets(self):
        return os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "letras_offsets.json")

    def _offset_para(self, pista):
        ruta = ((pista or {}).get("ruta") or "").strip()
        if not ruta:
            return 0
        try:
            with open(self._ruta_offsets(), encoding="utf-8") as f:
                data = json.load(f)
            return int((data.get(ruta) or 0)) if isinstance(data, dict) else 0
        except Exception:
            return 0

    def _guardar_offset(self, pista, offset_ms):
        ruta = ((pista or {}).get("ruta") or "").strip()
        if not ruta:
            return
        data = {}
        try:
            with open(self._ruta_offsets(), encoding="utf-8") as f:
                cargado = json.load(f)
            if isinstance(cargado, dict):
                data = cargado
        except Exception:
            data = {}
        if int(offset_ms) == 0:
            data.pop(ruta, None)
        else:
            data[ruta] = int(offset_ms)
        try:
            os.makedirs(os.path.dirname(self._ruta_offsets()), exist_ok=True)
            tmp = self._ruta_offsets() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._ruta_offsets())
        except Exception:
            pass

    def _actualizar_label_offset(self):
        try:
            v = int(getattr(self, "_lrc_offset_ms", 0) or 0) / 1000.0
            self.lbl_offset.configure(text=f"{v:+.1f}s")
        except Exception:
            pass

    def _ajustar_offset(self, delta_ms):
        if not self._lrc:
            return
        if delta_ms is None:
            self._lrc_offset_ms = 0
        else:
            self._lrc_offset_ms = max(-10000, min(10000, int(getattr(self, "_lrc_offset_ms", 0) or 0) + int(delta_ms)))
        self._guardar_offset(self._track, self._lrc_offset_ms)
        self._actualizar_label_offset()
        # forzar resincronización
        self._lrc_idx = -1
        try:
            pos = int(self.ctx.motor.tiempo_ms() or 0)
        except Exception:
            pos = 0
        self._sync_lyrics(pos)

    def _cargar_letras(self, pista):
        ruta = (pista or {}).get("ruta", "")
        self._lrc = []
        self._lrc_idx = -1
        self._lrc_offset_ms = self._offset_para(pista)
        self._actualizar_label_offset()
        try:
            lineas, _texto, _ruta = servicio_letras.cargar_sincronizada(ruta)
        except Exception:
            lineas = []
        if lineas:
            self._lrc = lineas
            self._set_lyrics([t for _ms, t in lineas])
            return
        try:
            texto, _r = servicio_letras.cargar_local(ruta)
        except Exception:
            texto = None
        if texto:
            self._set_lyrics(texto.splitlines())
        else:
            self._set_lyrics(["(Sin letra)"])

    def _set_lyrics(self, lines):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for i, ln in enumerate(lines):
            self.text.insert("end", ln + "\n")
        self.text.tag_add("center", "1.0", "end")
        self.text.configure(state="disabled")

    def _tick(self):
        if self.win is None or not self.win.winfo_exists():
            self._after = None
            return
        try:
            pos = int(self.ctx.motor.tiempo_ms() or 0)
            dur = int(self.ctx.motor.duracion_ms() or 0)
        except Exception:
            pos, dur = 0, 0
        def fmt(ms):
            s = max(0, int(ms // 1000)); return f"{s//60}:{s%60:02d}"
        self.lbl_tiempo.configure(text=f"{fmt(pos)} / {fmt(dur)}")
        if dur > 0:
            self.progress.configure(value=max(0, min(1000, int(pos * 1000 / dur))))
        else:
            self.progress.configure(value=0)
        self._sync_lyrics(pos)
        self._after = self.win.after(300, self._tick)

    def _sync_lyrics(self, pos_ms):
        if not self._lrc:
            return
        # Recarga offset por si se ajustó en la ventana de Letras.
        self._lrc_offset_ms = self._offset_para(self._track)
        pos_ef = int(pos_ms) + int(getattr(self, "_lrc_offset_ms", 0) or 0)
        idx = 0
        for i, (ms, _t) in enumerate(self._lrc):
            if ms <= pos_ef:
                idx = i
            else:
                break
        if idx == self._lrc_idx:
            return
        self._lrc_idx = idx
        self.text.configure(state="normal")
        self.text.tag_remove("actual", "1.0", "end")
        linea = idx + 1
        self.text.tag_add("actual", f"{linea}.0", f"{linea}.end")
        # Mantener la línea activa visible (sin saltos que la dejen fuera de vista)
        try:
            self.text.update_idletasks()
            h = max(1, int(self.text.winfo_height()))
            line_y = self.text.count("1.0", f"{linea}.0", "ypixels")
            total_y = self.text.count("1.0", "end-1c", "ypixels")
            line_h = self.text.count(f"{linea}.0", f"{linea}.0 lineend +1c", "ypixels")
            if isinstance(line_y, tuple):
                line_y = line_y[0]
            if isinstance(total_y, tuple):
                total_y = total_y[0]
            if isinstance(line_h, tuple):
                line_h = line_h[0]
            line_y = int(line_y or 0)
            total_y = max(int(total_y or 0), line_y + int(line_h or 18))
            line_h = max(1, int(line_h or 18))

            if total_y > h:
                denom = max(1, total_y - h)
                top_frac = float(self.text.yview()[0])
                top_px = top_frac * denom
                line_top = line_y - top_px
                line_bottom = line_top + line_h
                margen = max(24, line_h)  # margen cómodo arriba/abajo

                target = top_frac
                if line_top < margen:
                    # La línea quedó arriba: colocarla un poco debajo del margen superior.
                    target = (line_y - margen) / denom
                elif line_bottom > (h - margen):
                    # La línea quedó abajo: subir lo justo para que quede visible.
                    target = (line_y + line_h + margen - h) / denom

                # Si el salto es grande (p. ej. seek), centrar para recuperar contexto.
                if abs(target - top_frac) > 0.35:
                    target = (line_y - (h / 2) + (line_h / 2)) / denom

                self.text.yview_moveto(max(0.0, min(1.0, target)))
            else:
                self.text.yview_moveto(0.0)
        except Exception:
            try:
                self.text.see(f"{linea}.0")
            except Exception:
                pass
        self.text.configure(state="disabled")
