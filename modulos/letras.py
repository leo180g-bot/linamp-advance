"""Panel de letras / información: muestra letra o info de la canción actual.

- Letras: carga .txt local, busca en internet (lrclib.net) y guarda .txt.
- Información: busca resumen en Wikipedia (artista/canción).
- Fuente configurable, tema claro/oscuro y centrado.
"""
import math
import os
import queue
import random
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, font as tkfont

from interfaz.widgets_tk import BarraTitulo
from nucleo import registro_errores, rutas
from nucleo.utilidades import es_url
import json
from servicios import letras as servicio_letras
from servicios import progreso as svc_progreso
from servicios import descargas_podcast as svc_descargas
from servicios import caratula as svc_caratula

log = registro_errores.obtener("letras")

TEMAS_LETRAS = {
    "claro": {"bg": "#ffffff", "fg": "#1a1a1a", "insert": "#1a1a1a", "select_bg": "#cce5ff"},
    "oscuro": {"bg": "#1e1e1e", "fg": "#e6e6e6", "insert": "#e6e6e6", "select_bg": "#444444"},
}


class ModuloLetras(ttk.Frame):
    nombre = "letras"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._pista = None
        self._cola = queue.Queue()
        self._buscando = False
        self._pendientes = []
        self._lote_activo = False
        self._modo = ctx.config.obtener("letras_modo") or "letras"  # letras | info
        self._cache_info = {}
        self._lrc_lineas = []
        self._lrc_indice = -1
        self._sync_after = None
        self._offset_ms = 0
        self._offsets_cache = None
        self._scroll_manual_hasta = 0
        self._construir()
        ctx.bus.suscribir("pista_iniciada", self._al_iniciar_pista)
        ctx.bus.suscribir("pista_detenida", self._al_detener)
        ctx.bus.suscribir("agregar_pistas", self._encolar_pistas)
        ctx.bus.suscribir("tema_cambiado", self._barra.poner_tema)
        ctx.bus.suscribir("letras_apariencia_cambiada", lambda *_: self.recargar_apariencia())
        self.after(200, self._revisar_cola)
        self.after(2000, self._procesar_lote)

    def _construir(self):
        cfg = self.ctx.config
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._barra = BarraTitulo(self, "LETRAS", cfg.obtener("tema"))
        self._barra.grid(row=0, column=0, sticky="ew")

        centro = ttk.Frame(self)
        centro.grid(row=1, column=0, sticky="nsew")
        centro.columnconfigure(0, weight=1)
        centro.rowconfigure(1, weight=1)

        barra = ttk.Frame(centro)
        barra.grid(row=0, column=0, sticky="ew", padx=4, pady=2)
        # Información se abre desde menú contextual (separada de letras)
        self._modo = "letras"
        self._modo_var = tk.StringVar(value="Letras")

        self._btn_buscar = ttk.Button(barra, text="Buscar en internet", command=self._buscar)
        self._btn_buscar.pack(side="left")
        self._btn_guardar = ttk.Button(barra, text="Guardar", command=self._guardar)
        self._btn_guardar.pack(side="left", padx=(4, 0))
        self._btn_abrir = ttk.Button(barra, text="Abrir .lrc", command=self._abrir_txt)
        self._btn_abrir.pack(side="left", padx=(4, 0))
        self._btn_tiempos = ttk.Button(barra, text="Tiempos…", command=self._dialogo_marcar_tiempos)
        self._btn_tiempos.pack(side="left", padx=(4, 0))

        ttk.Separator(barra, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Label(barra, text="Sync:").pack(side="left")
        ttk.Button(barra, text="-0.1s", width=4, command=lambda: self._ajustar_offset(-100)).pack(side="left", padx=(2,0))
        ttk.Button(barra, text="+0.1s", width=4, command=lambda: self._ajustar_offset(100)).pack(side="left", padx=(2,0))
        self._offset_var = tk.StringVar(value="0.0s")
        ttk.Label(barra, textvariable=self._offset_var, width=6).pack(side="left", padx=(4,0))

        # Apariencia (fuente/tema/centrado) se configura desde Preferencias.

        marco = ttk.Frame(centro)
        marco.grid(row=1, column=0, sticky="nsew", padx=4, pady=(0, 4))
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        self._texto = tk.Text(marco, wrap="word", borderwidth=1, relief="solid", width=1, height=1)
        self._scroll = ttk.Scrollbar(marco, orient="vertical", command=self._texto.yview)
        self._texto.configure(yscrollcommand=self._scroll.set)
        self._texto.grid(row=0, column=0, sticky="nsew")
        self._scroll.grid(row=0, column=1, sticky="ns")
        self._texto.bind("<MouseWheel>", self._bloquear_scroll_lrc)
        self._texto.bind("<Button-4>", self._bloquear_scroll_lrc)
        self._texto.bind("<Button-5>", self._bloquear_scroll_lrc)
        self._texto.bind("<Prior>", self._bloquear_scroll_lrc)
        self._texto.bind("<Next>", self._bloquear_scroll_lrc)

        # Carátula/visualización se movió al panel principal (derecha de la lista).
        self._cover_img = None
        self._cover_label = None
        self._viz_canvas = None
        self._viz_after = None
        self._viz_params = None
        self._texto.tag_configure("centrado", justify="center")
        self._texto.tag_configure("izquierda", justify="left")
        self._aplicar_fuente(guardar=False)
        self._aplicar_tema(guardar=False)
        self._aplicar_formato(guardar=False)
        # aplicar visibilidad de botones según modo inicial
        if self._modo == "info":
            self._btn_guardar.state(["disabled"])
            self._btn_abrir.state(["disabled"])
        else:
            self._btn_guardar.state(["!disabled"])
            self._btn_abrir.state(["!disabled"])

        self._estado = tk.StringVar(value="Sin canción.")
        ttk.Label(centro, textvariable=self._estado, anchor="w").grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 4))

    def _cambiar_modo(self):
        self._modo = "info" if self._modo_var.get() == "Información" else "letras"
        self.ctx.config.establecer("letras_modo", self._modo)
        # en modo info no se guarda/abre txt (se deshabilitan para mantener ancho)
        if self._modo == "info":
            self._btn_guardar.state(["disabled"])
            self._btn_abrir.state(["disabled"])
        else:
            self._btn_guardar.state(["!disabled"])
            self._btn_abrir.state(["!disabled"])
        self._mostrar_actual()
        if self._modo == "letras" and self._lrc_lineas:
            self._iniciar_sync_lrc()
        self._aplicar_scroll_lrc()

    def _aplicar_fuente(self, guardar=True):
        cfg = self.ctx.config
        familia = (cfg.obtener("letras_fuente") or "Sans")
        try:
            tamano = max(8, min(48, int(cfg.obtener("letras_tamano") or 12)))
        except Exception:
            tamano = 12
        self._texto.configure(font=(familia, tamano))
        # guardar=False: ya se guarda desde Preferencias

    def _aplicar_tema(self, guardar=True):
        cfg = self.ctx.config
        nombre = cfg.obtener("letras_tema") or "claro"
        colores = TEMAS_LETRAS.get(nombre, TEMAS_LETRAS["claro"])
        self._texto.configure(bg=colores["bg"], fg=colores["fg"], insertbackground=colores["insert"],
                              selectbackground=colores["select_bg"])

    def _aplicar_formato(self, guardar=True):
        centrado = bool(self.ctx.config.obtener("letras_centrado"))
        tag = "centrado" if centrado else "izquierda"
        self._texto.tag_remove("centrado", "1.0", "end")
        self._texto.tag_remove("izquierda", "1.0", "end")
        self._texto.tag_add(tag, "1.0", "end")

    def recargar_apariencia(self):
        self._aplicar_fuente(guardar=False)
        self._aplicar_tema(guardar=False)
        self._aplicar_formato(guardar=False)
        # actualizar panel derecho (carátula / visualización)
        try:
            self._actualizar_caratula(self._pista)
        except Exception:
            pass

    def _poner_texto(self, texto, editable=True):
        self._texto.configure(state="normal")
        self._texto.delete("1.0", "end")
        if texto:
            self._texto.insert("1.0", texto)
        self._aplicar_formato(guardar=False)
        if not editable:
            self._texto.configure(state="disabled")

    def _leer_texto(self):
        return self._texto.get("1.0", "end").strip()

    def _nombre_pista(self, pista):
        if pista and pista.get("anuncio"):
            return str(pista["anuncio"])
        nombre = (pista or {}).get("titulo") or ""
        if pista and pista.get("artista"):
            nombre = pista["artista"] + " - " + nombre
        return nombre

    def _al_iniciar_pista(self, pista):
        self._pista = pista
        self._actualizar_caratula(pista)
        self._mostrar_actual()

    def _mostrar_actual(self):
        pista = self._pista
        if not pista:
            self._poner_texto("")
            self._estado.set("Sin canción.")
            self._limpiar_caratula()
            self._detener_visualizacion()
            self._offset_ms = 0
            self._poner_offset_label()
            return
        if self._modo == "info":
            self._mostrar_info(pista)
        else:
            self._mostrar_letra(pista)

    def _modo_panel_derecho(self):
        return (self.ctx.config.obtener("letras_panel_derecho") or "caratula").strip().lower()

    def _limpiar_caratula(self):
        self._cover_img = None
        if not getattr(self, "_cover_label", None):
            return
        try:
            self._cover_label.configure(image="", text="")
            self._cover_label.grid_remove()
        except Exception:
            pass

    def _detener_visualizacion(self):
        if self._viz_after is not None:
            try:
                self.after_cancel(self._viz_after)
            except Exception:
                pass
            self._viz_after = None
        if not getattr(self, "_viz_canvas", None):
            return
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
        # movido al módulo de visualización en ventana principal
        return

    def _dibujar_visualizacion(self):
        if not getattr(self, "_viz_canvas", None):
            return
        if self._modo_panel_derecho() != "visualizacion":
            self._detener_visualizacion()
            return
        if not self.winfo_exists():
            return
        p = self._viz_params or {}
        c = self._viz_canvas
        try:
            w = max(120, int(c.winfo_width() or 180))
            h = max(120, int(c.winfo_height() or 180))
            c.delete("all")
            c.configure(bg=p.get("bg", "#111"))
            n = p.get("n", 16)
            t = (getattr(self, "_viz_t", 0.0) + 0.12 * p.get("vel", 1.0))
            self._viz_t = t
            cols = p.get("cols", ["#39ff14"])
            modo = p.get("modo", "barras")
            # barras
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
            # onda
            if modo in ("ondas", "mixto"):
                puntos = []
                for x in range(0, w + 6, 6):
                    y = h/2 + math.sin(t * 1.2 + x * 0.05 + p.get("fase", 0)) * (h * 0.22)
                    y += math.sin(t * 0.7 + x * 0.02) * (h * 0.08)
                    puntos.extend([x, y])
                if len(puntos) >= 4:
                    c.create_line(*puntos, fill=cols[-1], width=2, smooth=True)
            # marco
            c.create_rectangle(1, 1, w-1, h-1, outline=cols[0])
        except Exception:
            pass
        self._viz_after = self.after(80, self._dibujar_visualizacion)

    def _actualizar_caratula(self, pista):
        # Carátula/visualización movidas al panel principal (ModuloVisualizacion).
        return

    def _ruta_offsets(self):
        return os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "letras_offsets.json")

    def _cargar_offsets(self):
        if self._offsets_cache is not None:
            return self._offsets_cache
        try:
            with open(self._ruta_offsets(), encoding="utf-8") as f:
                data = json.load(f)
            self._offsets_cache = data if isinstance(data, dict) else {}
        except Exception:
            self._offsets_cache = {}
        return self._offsets_cache

    def _guardar_offsets(self):
        data = self._cargar_offsets()
        try:
            os.makedirs(os.path.dirname(self._ruta_offsets()), exist_ok=True)
            tmp = self._ruta_offsets() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._ruta_offsets())
        except Exception:
            pass

    def _clave_offset(self, pista=None):
        p = pista or self._pista or {}
        ruta = (p.get("ruta") or "").strip()
        return ruta

    def _offset_para(self, pista=None):
        clave = self._clave_offset(pista)
        if not clave:
            return 0
        try:
            return int((self._cargar_offsets().get(clave) or 0))
        except Exception:
            return 0

    def _poner_offset_label(self):
        try:
            v = self._offset_ms / 1000.0
            self._offset_var.set(f"{v:+.1f}s")
        except Exception:
            pass

    def _ajustar_offset(self, delta_ms):
        if not self._lrc_lineas:
            return
        self._offset_ms = int(self._offset_ms + delta_ms)
        self._offset_ms = max(-10000, min(10000, self._offset_ms))
        self._poner_offset_label()
        clave = self._clave_offset()
        if clave:
            data = self._cargar_offsets()
            if self._offset_ms == 0:
                data.pop(clave, None)
            else:
                data[clave] = self._offset_ms
            self._guardar_offsets()
        # refrescar resaltado
        self._lrc_indice = -1
        self._sincronizar_lrc()

    def _lrc_activo(self):
        return bool(self._lrc_lineas) and self._modo == "letras"

    def _bloquear_scroll_lrc(self, event=None):
        # Scroll manual permitido (para prueba/ajuste). Si el usuario scrollea durante LRC,
        # se pausa el auto-scroll unos segundos.
        if self._lrc_activo():
            try:
                import time
                self._scroll_manual_hasta = time.time() + 5
            except Exception:
                pass
        return None

    def _aplicar_scroll_lrc(self):
        # Permitir scroll manual también en modo LRC sincronizado.
        try:
            self._scroll.configure(command=self._yview_manual)
        except Exception:
            pass

    def _yview_manual(self, *args):
        # llamado por scrollbar (acción manual)
        if self._lrc_activo():
            try:
                import time
                self._scroll_manual_hasta = time.time() + 5
            except Exception:
                pass
        try:
            self._texto.yview(*args)
        except Exception:
            pass

    def _limpiar_lrc(self):
        self._lrc_lineas = []
        self._lrc_indice = -1
        if self._sync_after is not None:
            try:
                self.after_cancel(self._sync_after)
            except Exception:
                pass
            self._sync_after = None
        try:
            self._texto.tag_remove("lrc_activa", "1.0", "end")
        except Exception:
            pass
        self._aplicar_scroll_lrc()

    def _cargar_lrc_si_hay(self, pista):
        lineas, _texto, ruta = servicio_letras.cargar_lrc((pista or {}).get("ruta", ""))
        if lineas:
            self._lrc_lineas = lineas
            self._lrc_indice = -1
            self._offset_ms = self._offset_para(pista)
            self._poner_offset_label()
            self._poner_texto("\n".join(t for _ms, t in lineas))
            try:
                self._texto.tag_configure("lrc_activa", background="#ffe08a", foreground="#000000")
            except Exception:
                pass
            self._estado.set(self._nombre_pista(pista) + "  —  " + os.path.basename(ruta))
            self._iniciar_sync_lrc()
            self._aplicar_scroll_lrc()
            return True
        self._limpiar_lrc()
        self._offset_ms = 0
        self._poner_offset_label()
        return False

    def _iniciar_sync_lrc(self):
        if self._sync_after is not None:
            try:
                self.after_cancel(self._sync_after)
            except Exception:
                pass
            self._sync_after = None
        if not self._lrc_lineas or self._modo != "letras":
            return
        self._sync_after = self.after(300, self._sincronizar_lrc)

    def _sincronizar_lrc(self):
        self._sync_after = None
        if not self._lrc_lineas or self._modo != "letras" or not self._pista:
            return
        try:
            pos = int(self.ctx.motor.tiempo_ms() or 0)
        except Exception:
            pos = 0
        pos_ef = pos + int(getattr(self, "_offset_ms", 0) or 0)
        idx = 0
        for i, (ms, _t) in enumerate(self._lrc_lineas):
            if ms <= pos_ef:
                idx = i
            else:
                break
        if idx != self._lrc_indice:
            self._lrc_indice = idx
            try:
                self._texto.tag_remove("lrc_activa", "1.0", "end")
                linea = idx + 1
                self._texto.tag_add("lrc_activa", f"{linea}.0", f"{linea}.end")
                # mantener la línea activa visible (sin saltos bruscos)
                try:
                    import time as _time
                    pausa_manual = _time.time() < float(getattr(self, "_scroll_manual_hasta", 0) or 0)
                except Exception:
                    pausa_manual = False
                if not pausa_manual:
                    try:
                        self._texto.update_idletasks()
                        h = max(1, int(self._texto.winfo_height()))
                        line_y = self._texto.count("1.0", f"{linea}.0", "ypixels")
                        total_y = self._texto.count("1.0", "end-1c", "ypixels")
                        line_h = self._texto.count(f"{linea}.0", f"{linea}.0 lineend", "ypixels")
                        if isinstance(line_y, tuple):
                            line_y = line_y[0]
                        if isinstance(total_y, tuple):
                            total_y = total_y[0]
                        if isinstance(line_h, tuple):
                            line_h = line_h[0]
                        line_y = int(line_y or 0)
                        total_y = int(total_y or 0)
                        line_h = max(1, int(line_h or 16))
                        if total_y > h:
                            denom = max(1, total_y - h)
                            try:
                                line_space = int(self._fuente_letras.metrics("linespace"))
                            except Exception:
                                line_space = 18
                            margen_sup = max(4, line_space)       # mínimo 1 renglón arriba
                            margen_inf = max(4, line_space)       # mínimo 1 renglón abajo
                            try:
                                top_frac = float(self._texto.yview()[0])
                            except Exception:
                                top_frac = 0.0
                            top_px = top_frac * denom
                            line_top = line_y - top_px
                            line_bottom = line_top + line_h

                            target = top_frac
                            # Si la línea activa está por encima de la zona visible: bajarla justo bajo el margen.
                            if line_top < margen_sup:
                                target = (line_y - margen_sup) / denom
                            # Si está por debajo: desplazar lo mínimo, dejándola en la parte baja-media
                            # (no saltar arriba; así no "sube mucho" y no pierde foco).
                            elif line_bottom > (h - margen_inf):
                                target = (line_y - int(h * 0.65)) / denom

                            # Asegurar que quede visible (clamp final)
                            if (line_y - target * denom) < margen_sup:
                                target = (line_y - margen_sup) / denom
                            if (line_y + line_h - target * denom) > (h - margen_inf):
                                target = (line_y + line_h - h + margen_inf) / denom
                            # Prioridad: no tapar por arriba
                            if (line_y - target * denom) < margen_sup:
                                target = (line_y - margen_sup) / denom

                            target = max(0.0, min(1.0, target))
                            if abs(target - top_frac) > 0.002:
                                self._texto.yview_moveto(target)
                        else:
                            self._texto.yview_moveto(0.0)
                    except Exception:
                        try:
                            self._texto.see(f"{linea}.0")
                        except Exception:
                            pass
            except Exception:
                pass
        self._sync_after = self.after(300, self._sincronizar_lrc)

    def _mostrar_letra(self, pista):
        nombre = self._nombre_pista(pista)
        anuncio = (pista or {}).get("anuncio")
        self._estado.set(nombre)
        # preferir letra sincronizada (.lrc)
        if self._cargar_lrc_si_hay(pista):
            return
        texto, ruta = servicio_letras.cargar_local(pista.get("ruta", ""))
        if texto:
            self._poner_texto(texto)
            self._estado.set(nombre if anuncio else (nombre + "  —  " + os.path.basename(ruta)))
        else:
            self._poner_texto("")
            if es_url(pista.get("ruta", "")) and not anuncio:
                self._estado.set(nombre + "  —  (letra no disponible para enlaces)")
            else:
                # Para radio en vivo mantenemos el mismo texto que el reproductor.
                if not anuncio:
                    self._estado.set(nombre + "  —  buscando letra en internet…")
                self._buscar(automatico=True)

    def _es_podcast(self, pista):
        return (pista or {}).get("album") == "Podcast" or bool(svc_descargas.ruta_local((pista or {}).get("ruta", "")))

    def _info_podcast(self, pista):
        ruta = (pista or {}).get("ruta", "")
        titulo = (pista or {}).get("titulo") or ruta
        dur = int((pista or {}).get("duracion") or 0)
        prog = svc_progreso.obtener(ruta) or {}
        local = svc_descargas.ruta_local(ruta)
        lineas = [f"Título: {titulo}", ""]
        lineas.append("Tipo: Podcast")
        if dur > 0:
            m, s = divmod(dur, 60)
            h, m = divmod(m, 60)
            lineas.append("Duración: %d:%02d:%02d" % (h, m, s) if h else "Duración: %d:%02d" % (m, s))
        if prog.get("escuchado"):
            lineas.append("Estado: escuchado")
        elif (prog.get("pos_ms") or 0) > 0:
            pos = int(prog.get("pos_ms") or 0) // 1000
            m, s = divmod(pos, 60); h, m = divmod(m, 60)
            pos_txt = ("%d:%02d:%02d" % (h,m,s)) if h else ("%d:%02d" % (m,s))
            lineas.append(f"Estado: en progreso ({pos_txt})")
        else:
            lineas.append("Estado: sin escuchar")
        lineas.append("Descargado: sí" if local else "Descargado: no")
        if ruta:
            lineas.append("")
            lineas.append(f"URL: {ruta}")
        return "\n".join(lineas)

    def _mostrar_info(self, pista):
        nombre = self._nombre_pista(pista)
        anuncio = (pista or {}).get("anuncio")
        if self._es_podcast(pista) and not anuncio:
            self._poner_texto(self._info_podcast(pista))
            self._estado.set(nombre)
            return
        clave = (pista.get("artista", ""), pista.get("titulo", ""))
        if clave in self._cache_info:
            self._poner_texto(self._cache_info[clave])
            self._estado.set(nombre)
            return
        self._poner_texto("")
        if not anuncio:
            self._estado.set(nombre + "  —  buscando información…")
        self._buscar_info(automatico=True)

    def _al_metadatos_radio(self, pista):
        # Metadatos en vivo de una radio (título/artista anunciados por la emisora).
        anuncio = (pista or {}).get("anuncio", "")
        anterior = (self._pista or {}).get("anuncio", "") if self._pista else ""
        self._pista = pista
        # Mostrar siempre la misma info que el reproductor.
        if anuncio:
            self._estado.set(anuncio)
        if anuncio == anterior and anuncio:
            return  # misma canción: no relanzar búsqueda
        self._mostrar_actual()

    def _al_detener(self):
        self._pista = None
        self._poner_texto("")
        self._limpiar_caratula()
        self._limpiar_lrc()
        self._estado.set("Sin canción.")

    def _buscar(self, automatico=False):
        if self._modo == "info":
            self._buscar_info(automatico=automatico)
            return
        if not self._pista:
            if not automatico:
                self._estado.set("No hay canción en reproducción.")
            return
        if self._buscando:
            return
        titulo = (self._pista.get("titulo") or "").strip()
        artista = (self._pista.get("artista") or "").strip()
        if not titulo:
            if not automatico:
                self._estado.set("La canción no tiene título para buscar.")
            return
        self._buscando = True
        self._estado.set("Buscando letra en internet…")
        pista = dict(self._pista)

        def trabajo():
            try:
                texto, synced = servicio_letras.descargar(pista.get("artista", ""), pista.get("titulo", ""), pista.get("duracion"))
                if synced and automatico:
                    try:
                        ruta_lrc = servicio_letras.ruta_lrc(pista.get("ruta", ""))
                        if ruta_lrc:
                            with open(ruta_lrc, "w", encoding="utf-8") as f:
                                f.write(synced.strip() + "\n")
                    except Exception:
                        pass
                elif texto and automatico:
                    # sin tiempos: guardar como .lrc (texto plano)
                    servicio_letras.guardar(pista["ruta"], texto)
                # preferir mostrar texto plano; la sincronización se carga desde .lrc
                self._cola.put(("ok", pista, texto or (synced and "\n".join(l for _m,l in servicio_letras.parsear_lrc(synced))) or None))
            except Exception as e:
                self._cola.put(("error", pista, str(e)))

        threading.Thread(target=trabajo, name="letras", daemon=True).start()

    def _buscar_info(self, automatico=False):
        if not self._pista:
            if not automatico:
                self._estado.set("No hay canción en reproducción.")
            return
        if self._es_podcast(self._pista):
            nombre = self._nombre_pista(self._pista)
            self._poner_texto(self._info_podcast(self._pista))
            self._estado.set(nombre)
            return
        if self._buscando:
            return
        artista = (self._pista.get("artista") or "").strip()
        titulo = (self._pista.get("titulo") or "").strip()
        if not artista and not titulo:
            if not automatico:
                self._estado.set("No hay datos para buscar información.")
            return
        self._buscando = True
        self._estado.set("Buscando información en internet…")
        pista = dict(self._pista)

        def trabajo():
            try:
                texto = servicio_letras.descargar_info(pista.get("artista", ""), pista.get("titulo", ""), self.ctx.config.obtener("info_fuente"))
                self._cola.put(("info", pista, texto))
            except Exception as e:
                self._cola.put(("error", pista, str(e)))

        threading.Thread(target=trabajo, name="letras-info", daemon=True).start()

    def _revisar_cola(self):
        try:
            while True:
                tipo, pista, dato = self._cola.get_nowait()
                if tipo == "lote":
                    self._lote_activo = False
                    if self._pista and pista.get("ruta") == self._pista.get("ruta") and self._modo == "letras" and not self._leer_texto():
                        nombre = self._nombre_pista(self._pista)
                        if self._cargar_lrc_si_hay(self._pista):
                            pass
                        elif dato:
                            self._poner_texto(dato)
                            self._estado.set(nombre + "  —  letra descargada automáticamente")
                    continue
                self._buscando = False
                if not self._pista or pista.get("ruta") != self._pista.get("ruta"):
                    continue
                nombre = self._nombre_pista(self._pista)
                if tipo == "error":
                    self._estado.set("Error al buscar: %s" % dato)
                elif tipo == "info":
                    if dato:
                        self._cache_info[(pista.get("artista", ""), pista.get("titulo", ""))] = dato
                        if self._modo == "info":
                            self._poner_texto(dato)
                            self._estado.set(nombre + "  —  información (Wikipedia)")
                    else:
                        if self._modo == "info":
                            self._estado.set("No se encontró información para esta canción.")
                elif dato:
                    if self._modo == "letras":
                        if self._cargar_lrc_si_hay(self._pista):
                            pass
                        else:
                            self._poner_texto(dato)
                            self._estado.set(nombre + "  —  letra descargada (puedes guardarla)")
                else:
                    if self._modo == "letras":
                        self._estado.set("No se encontró letra en internet para esta canción.")
        except queue.Empty:
            pass
        self.after(200, self._revisar_cola)

    def _fmt_lrc(self, ms):
        ms = max(0, int(ms))
        m = ms // 60000
        s = (ms % 60000) // 1000
        cs = (ms % 1000) // 10
        return f"[{m:02d}:{s:02d}.{cs:02d}]"

    def _dialogo_marcar_tiempos(self):
        if not self._pista or es_url((self._pista or {}).get("ruta", "")):
            self._estado.set("No hay canción local para marcar tiempos.")
            return
        # base de líneas
        if self._lrc_lineas:
            lineas = [{"ms": ms, "texto": t} for ms, t in self._lrc_lineas]
        else:
            texto = self._leer_texto()
            lineas = [{"ms": None, "texto": ln} for ln in texto.splitlines()]
        if not lineas:
            lineas = [{"ms": None, "texto": ""}]

        dlg = tk.Toplevel(self)
        dlg.title("Marcar tiempos LRC")
        dlg.geometry("760x460")
        dlg.transient(self.winfo_toplevel())

        info = ttk.Label(dlg, text="Reproduce la canción y pulsa F8 (o 'Marcar') para asignar el tiempo actual a la línea seleccionada. Luego guarda.")
        info.grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8,4))

        marco = ttk.Frame(dlg)
        marco.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=8, pady=4)
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(1, weight=1)
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)

        lb = tk.Listbox(marco, activestyle="dotbox")
        sb = ttk.Scrollbar(marco, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")

        pos_var = tk.StringVar(value="Línea: 1")

        def refrescar(seleccionar=None):
            lb.delete(0, "end")
            for it in lineas:
                marca = self._fmt_lrc(it["ms"]) if it.get("ms") is not None else "[--:--.--]"
                lb.insert("end", f"{marca} {it.get('texto','')}")
            if seleccionar is None:
                seleccionar = min(lb.size()-1, max(0, lb.curselection()[0] if lb.curselection() else 0))
            if 0 <= seleccionar < lb.size():
                lb.selection_clear(0, "end")
                lb.selection_set(seleccionar)
                lb.activate(seleccionar)
                lb.see(seleccionar)
                pos_var.set(f"Línea: {seleccionar+1}/{len(lineas)}")

        def indice_actual():
            sel = lb.curselection()
            return int(sel[0]) if sel else 0

        def marcar_actual(_e=None):
            i = indice_actual()
            if not (0 <= i < len(lineas)):
                return "break"
            try:
                pos = int(self.ctx.motor.tiempo_ms() or 0)
            except Exception:
                pos = 0
            lineas[i]["ms"] = pos
            siguiente = min(len(lineas)-1, i+1)
            refrescar(siguiente)
            return "break"

        def borrar_marca():
            i = indice_actual()
            if 0 <= i < len(lineas):
                lineas[i]["ms"] = None
                refrescar(i)

        def desplazar(delta_ms):
            i = indice_actual()
            if 0 <= i < len(lineas) and lineas[i].get("ms") is not None:
                lineas[i]["ms"] = max(0, int(lineas[i]["ms"]) + delta_ms)
                refrescar(i)

        def insertar_linea():
            i = indice_actual() + 1
            lineas.insert(i, {"ms": None, "texto": ""})
            refrescar(i)

        def eliminar_linea():
            i = indice_actual()
            if len(lineas) <= 1:
                lineas[0] = {"ms": None, "texto": ""}
                refrescar(0)
                return
            if 0 <= i < len(lineas):
                del lineas[i]
                refrescar(min(i, len(lineas)-1))

        def editar_texto_linea():
            i = indice_actual()
            if not (0 <= i < len(lineas)):
                return
            actual = lineas[i].get("texto", "")
            top = tk.Toplevel(dlg)
            top.title("Editar línea")
            top.transient(dlg)
            top.resizable(False, False)
            frm = ttk.Frame(top, padding=10)
            frm.grid()
            v = tk.StringVar(value=actual)
            e = ttk.Entry(frm, textvariable=v, width=70)
            e.grid(row=0, column=0, columnspan=2)
            e.focus_set()
            def ok():
                lineas[i]["texto"] = v.get()
                top.destroy()
                refrescar(i)
            ttk.Button(frm, text="OK", command=ok).grid(row=1, column=0, sticky="e", pady=(8,0))
            ttk.Button(frm, text="Cancelar", command=top.destroy).grid(row=1, column=1, sticky="w", pady=(8,0))
            top.bind("<Return>", lambda e: ok())

        def guardar_lrc():
            # ordenar por ms solo si todas las marcadas? no; conservar orden de líneas y escribir marcas presentes
            # si hay marcas, guardar como LRC; líneas sin marca se guardan como [mm:ss.xx]? mejor sin marca no.
            out = []
            for it in lineas:
                texto = (it.get("texto") or "").rstrip()
                ms = it.get("ms")
                if ms is None:
                    out.append(texto)
                else:
                    out.append(self._fmt_lrc(ms) + texto)
            contenido = "\n".join(out).strip() + "\n"
            ruta = servicio_letras.guardar((self._pista or {}).get("ruta", ""), contenido)
            if ruta:
                self._estado.set("LRC guardado en " + os.path.basename(ruta))
                # recargar
                self._mostrar_actual()
            else:
                self._estado.set("No se pudo guardar el LRC.")

        def importar_texto_actual():
            texto = self._leer_texto()
            nuevas = [{"ms": None, "texto": ln} for ln in texto.splitlines()]
            if nuevas:
                lineas[:] = nuevas
                refrescar(0)

        btns = ttk.Frame(dlg, padding=8)
        btns.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(btns, text="Marcar (F8)", command=marcar_actual).pack(side="left")
        ttk.Button(btns, text="Borrar marca", command=borrar_marca).pack(side="left", padx=(4,0))
        ttk.Button(btns, text="-0.1s", command=lambda: desplazar(-100)).pack(side="left", padx=(4,0))
        ttk.Button(btns, text="+0.1s", command=lambda: desplazar(100)).pack(side="left", padx=(2,0))
        ttk.Button(btns, text="Editar línea", command=editar_texto_linea).pack(side="left", padx=(8,0))
        ttk.Button(btns, text="Insertar línea", command=insertar_linea).pack(side="left", padx=(4,0))
        ttk.Button(btns, text="Eliminar línea", command=eliminar_linea).pack(side="left", padx=(4,0))
        ttk.Button(btns, text="Importar texto actual", command=importar_texto_actual).pack(side="left", padx=(8,0))
        ttk.Button(btns, text="Guardar LRC", command=guardar_lrc).pack(side="right")
        ttk.Label(btns, textvariable=pos_var).pack(side="right", padx=(0,10))

        dlg.bind("<F8>", marcar_actual)
        lb.bind("<Double-Button-1>", lambda e: editar_texto_linea())
        refrescar(0)

    def _guardar(self):
        if not self._pista:
            self._estado.set("No hay canción en reproducción.")
            return
        texto = self._leer_texto()
        if not texto:
            self._estado.set("No hay texto para guardar.")
            return
        if self._modo == "info":
            ruta = servicio_letras.ruta_txt(self._pista.get("ruta", ""))
            if not ruta:
                self._estado.set("No se pudo guardar (¿es una canción local?).")
                return
            ruta = ruta[:-4] + ".info.txt"
            try:
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(texto.strip() + "\n")
                self._estado.set("Guardada en " + ruta)
            except OSError:
                self._estado.set("No se pudo guardar la información.")
            return
        # Si hay LRC sincronizado cargado, preservar timestamps cuando sea posible
        if self._lrc_lineas:
            nuevas = texto.splitlines()
            viejas = [t for _ms, t in self._lrc_lineas]
            if nuevas == viejas:
                # sin cambios de texto: guardar con timestamps originales
                contenido = "\n".join(self._fmt_lrc(ms) + t for ms, t in self._lrc_lineas).strip() + "\n"
                ruta = servicio_letras.guardar(self._pista.get("ruta", ""), contenido)
                if ruta:
                    self._estado.set("Guardada en " + os.path.basename(ruta))
                else:
                    self._estado.set("No se pudo guardar (¿es una canción local?).")
                return
            if len(nuevas) == len(self._lrc_lineas):
                # mismo número de líneas: conservar timestamps por posición
                contenido = "\n".join(self._fmt_lrc(ms) + nuevas[i] for i, (ms, _t) in enumerate(self._lrc_lineas)).strip() + "\n"
                ruta = servicio_letras.guardar(self._pista.get("ruta", ""), contenido)
                if ruta:
                    self._estado.set("Guardada en " + os.path.basename(ruta) + " (tiempos conservados)")
                else:
                    self._estado.set("No se pudo guardar (¿es una canción local?).")
                return
            # texto cambiado y cantidad distinta: guardar texto plano (se pierden marcas)
        ruta = servicio_letras.guardar(self._pista.get("ruta", ""), texto)
        if ruta:
            self._estado.set("Guardada en " + os.path.basename(ruta))
        else:
            self._estado.set("No se pudo guardar (¿es una canción local?).")

    def _abrir_txt(self):
        if not self._pista:
            return
        ruta = servicio_letras.ruta_sincronizada_existente(self._pista.get("ruta", "")) or servicio_letras.ruta_lrc(self._pista.get("ruta", ""))
        if not ruta:
            self._estado.set("La canción no es un archivo local.")
            return
        if self._modo == "info":
            ruta = os.path.splitext(servicio_letras.ruta_lrc(self._pista.get("ruta", "")) or ruta)[0] + ".info.txt"
        if not os.path.exists(ruta):
            # compat: abrir txt antiguo si existe
            alt = servicio_letras.ruta_txt(self._pista.get("ruta", ""))
            if alt and os.path.exists(alt) and self._modo != "info":
                ruta = alt
            else:
                try:
                    with open(ruta, "w", encoding="utf-8") as f:
                        f.write(self._leer_texto())
                except OSError:
                    self._estado.set("No se pudo crear el archivo.")
                    return
        try:
            subprocess.Popen(["xdg-open", ruta], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self._estado.set("No se pudo abrir el archivo.")

    # --- descarga automática en lote (lista) ---------------------------------------
    def _encolar_pistas(self, pistas, *args, **kwargs):
        intentados = getattr(self, "_lrc_intentados", None)
        if intentados is None:
            intentados = set()
            self._lrc_intentados = intentados
        for p in pistas or []:
            ruta = p.get("ruta", "")
            if not ruta or es_url(ruta):
                continue
            existente = servicio_letras.ruta_sincronizada_existente(ruta)
            txt = servicio_letras.ruta_txt(ruta)
            falta_sync = not existente
            falta_txt = (not txt) or (not os.path.exists(txt))
            # Buscar si falta letra sincronizada (aunque haya TXT) o si falta TXT.
            if (falta_sync or falta_txt) and ruta not in intentados:
                self._pendientes.append({"ruta": ruta, "titulo": p.get("titulo", ""), "artista": p.get("artista", ""), "duracion": p.get("duracion", 0)})
        vistas = set()
        unicas = []
        for p in self._pendientes:
            if p["ruta"] in vistas:
                continue
            vistas.add(p["ruta"])
            unicas.append(p)
        self._pendientes = unicas

    def _procesar_lote(self):
        if not self._lote_activo and self._pendientes and not self._buscando:
            pista = self._pendientes.pop(0)
            intentados = getattr(self, "_lrc_intentados", None)
            if intentados is None:
                intentados = set()
                self._lrc_intentados = intentados
            ruta = pista["ruta"]
            existente = servicio_letras.ruta_sincronizada_existente(ruta)
            lrc = servicio_letras.ruta_lrc(ruta)
            txt = servicio_letras.ruta_txt(ruta)
            tiene_sync = bool(existente)
            tiene_txt = bool(txt and os.path.exists(txt))
            # Si ya hay archivo sincronizado, no hace falta buscar. Si ya se intentó, saltar.
            if tiene_sync or ruta in intentados:
                self.after(300, self._procesar_lote)
                return
            # Si hay TXT pero no LRC: migrar localmente a .lrc (sin descargar)
            if tiene_txt and lrc:
                try:
                    with open(txt, "r", encoding="utf-8", errors="replace") as f:
                        contenido = f.read()
                    with open(lrc, "w", encoding="utf-8") as f:
                        f.write(contenido.strip() + "\n")
                    intentados.add(ruta)
                    self.after(50, self._procesar_lote)
                    return
                except Exception:
                    pass
            self._lote_activo = True
            def trabajo():
                try:
                    intentados.add(ruta)
                    texto, synced = servicio_letras.descargar(pista.get("artista", ""), pista.get("titulo", ""), pista.get("duracion"))
                    ruta_lrc = servicio_letras.ruta_lrc(ruta)
                    if synced and ruta_lrc:
                        try:
                            with open(ruta_lrc, "w", encoding="utf-8") as f:
                                f.write(synced.strip() + "\n")
                        except Exception:
                            pass
                    elif texto and ruta_lrc:
                        # sin tiempos: guardar como .lrc (texto plano)
                        servicio_letras.guardar(ruta, texto)
                    self._cola.put(("lote", pista, texto))
                except Exception:
                    try:
                        intentados.add(ruta)
                    except Exception:
                        pass
                    self._cola.put(("lote", pista, None))
            threading.Thread(target=trabajo, name="letras-lote", daemon=True).start()
        self.after(1500, self._procesar_lote)
