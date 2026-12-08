"""Ensambla los módulos en la ventana principal con la distribución de Winamp: reproductor y
ecualizador a la izquierda, lista a la derecha y biblioteca abajo. También el menú y los atajos."""
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk

from interfaz.geometria import geometria_segura
from modulos.ajustes_temas import ModuloAjustes
from modulos.abrir import ModuloAbrir
from modulos.biblioteca import ModuloBiblioteca
from modulos.ecualizador import ModuloEcualizador

from modulos.visualizacion import ModuloVisualizacion
from modulos.generador_listas import ModuloGeneradorListas
from modulos.lista_reproduccion import ModuloLista
from modulos.red_local import ModuloRed
from modulos.reproductor import ModuloReproductor
from modulos.registro_visor import ModuloRegistro
from nucleo import registro_errores

log = registro_errores.obtener("ventana")

VERSION_ACTUAL = "7.1.9"

NOMBRES_PANELES = (("reproductor", "Reproductor"), ("ecualizador", "Ecualizador"),
                   ("lista", "Lista de reproducción"), ("generador", "Generador de listas"),
                   ("visualizacion", "Carátula/Visualización"),
                   ("biblioteca", "Biblioteca"), ("registro", "Registro"))
VISIBLE_POR_DEFECTO = {"registro": False}  # letras se muestran en Now Playing
GEOMETRIA_INICIAL = "1120x720"
# Posiciones en el panel superior: (fila, columna, rowspan, colspan, sticky)
POSICIONES_TOP = {"reproductor": (0, 0, 1, 1, "nw"), "ecualizador": (1, 0, 1, 1, "nw"),
                  "lista": (0, 1, 2, 1, "nsew")}
# Paneles inferiores (se apilan bajo el panel superior)
POSICIONES_BOTTOM = ("biblioteca", "registro")


class VentanaPrincipal:
    def __init__(self, ctx):
        self.ctx = ctx
        raiz = ctx.raiz
        raiz.title("Linamp advance")
        raiz.minsize(900, 500)
        guardada = geometria_segura(ctx.config.obtener("geometria_ventana"),
                                    raiz.winfo_screenwidth(), raiz.winfo_screenheight())
        raiz.geometry(guardada or GEOMETRIA_INICIAL)
        raiz.columnconfigure(0, weight=1)
        raiz.rowconfigure(0, weight=1)

        # División vertical: arriba reproductor/lista/letras, abajo biblioteca/registro.
        self._division = ttk.PanedWindow(raiz, orient="vertical")
        self._division.grid(row=0, column=0, sticky="nsew")
        self._top = ttk.Frame(self._division)
        self._bottom = ttk.Frame(self._division)
        self._division.add(self._top, weight=1)
        self._division.add(self._bottom, weight=3)
        self._top.columnconfigure(0, weight=0)
        self._top.columnconfigure(1, weight=1)
        self._top.rowconfigure(0, weight=1)
        # PanedWindow horizontal para redimensionar lista/letras manualmente
        self._top_paned = ttk.PanedWindow(self._top, orient="horizontal")
        self._top_paned.grid(row=0, column=1, rowspan=2, sticky="nsew")
        self._top_sash_guardado = int(ctx.config.obtener("panel_top_sash") or 0)
        self._top_paned.bind("<ButtonRelease-1>", lambda e: self.ctx.raiz.after(80, self._guardar_sash_top))
        self._top_paned.bind("<B1-Motion>", lambda e: None)
        self._bottom.columnconfigure(0, weight=1)
        self._bottom.rowconfigure(0, weight=1)

        self.modulos = {
            "reproductor": ModuloReproductor(self._top, ctx),
            "ecualizador": ModuloEcualizador(self._top, ctx),
            "lista": ModuloLista(self._top, ctx),
            "generador": ModuloGeneradorListas(self._top, ctx),
            "visualizacion": ModuloVisualizacion(self._top, ctx),
            "biblioteca": ModuloBiblioteca(self._bottom, ctx),
            "registro": ModuloRegistro(self._bottom, ctx),
        }
        # Letras: se muestran en Now Playing (carátula grande y letras).
        self.ajustes = ModuloAjustes(ctx)
        self.abrir = ModuloAbrir(ctx)
        self.red = ModuloRed(ctx)
        self._variables = {}
        self._crear_menu()
        self._aplicar_visibilidad()
        raiz.after(0, self._ajustar_division)
        self._sleep_after_id = None
        self._sleep_fin_pista = False
        self._modo_compacto = False
        self._geom_normal = None
        self._crear_atajos()
        self._historial = list(self.ctx.config.obtener("historial_reproduccion") or [])
        self.ctx.pista_actual = None
        self.ctx.bus.suscribir("pista_iniciada", lambda p: setattr(self.ctx, "pista_actual", p))
        self.ctx.bus.suscribir("pista_detenida", lambda: setattr(self.ctx, "pista_actual", None))
        self.ctx.bus.suscribir("pista_iniciada", self._registrar_historial)
        self.ctx.bus.suscribir("pista_iniciada", self._actualizar_titulo_compacto)
        self.ctx.bus.suscribir("pista_detenida", lambda: self._actualizar_titulo_compacto(None))
        self._control_web = None
        if self.ctx.config.obtener("control_web_activo"):
            self.ctx.raiz.after(1200, self._control_web_iniciar)
        self._mpris = None
        try:
            from servicios.mpris import ServicioMPRIS
            self._mpris = ServicioMPRIS(self.ctx)
            self.ctx.bus.suscribir("pista_iniciada", lambda p: self._mpris.actualizar_pista(p) if self._mpris else None)
            self.ctx.bus.suscribir("pista_detenida", lambda: self._mpris.actualizar_estado("detenido") if self._mpris else None)
            self.ctx.raiz.after(1200, self._mpris.iniciar)
            self.ctx.raiz.after(2000, self._mpris_tick)
        except Exception:
            self._mpris = None
        # Descarga de letras en segundo plano
        self._prefetch_letras = None
        try:
            from servicios.letras import PrefetchLetras
            self._prefetch_letras = PrefetchLetras()
            self._prefetch_letras.iniciar()
            self.ctx.bus.suscribir("pista_iniciada", self._prefetch_letras_evento)
            self.ctx.bus.suscribir("prefetch_letras_pistas", lambda pistas=None: self._prefetch_letras.encolar(pistas or [], prioridad=True) if self._prefetch_letras else None)
        except Exception:
            self._prefetch_letras = None
        if self.ctx.config.obtener("reanudar_sesion"):
            self.ctx.raiz.after(900, self._restaurar_sesion)
        ctx.bus.suscribir("alternar_panel", self._poner_panel)
        ctx.bus.suscribir("pista_terminada", self._sleep_al_terminar)
        raiz.protocol("WM_DELETE_WINDOW", self.cerrar)

    def ejecutar(self):
        self.ctx.raiz.mainloop()

    def cerrar(self):
        """Guarda el estado (tamaño de la ventana, lista, ecualizador) y cierra."""
        try:
            vals = {"geometria_ventana": self.ctx.raiz.geometry()}
            try:
                if hasattr(self, "_top_paned") and self._visible("lista"):
                    panes = self._top_paned.panes()
                    if len(panes) >= 2:
                        vals["panel_top_sash"] = int(self._top_paned.sashpos(0))
                elif getattr(self, "_top_sash_guardado", 0):
                    vals["panel_top_sash"] = int(self._top_sash_guardado)
            except Exception:
                pass
            # guardar sesión (última pista/posición)
            try:
                lista = self.modulos.get("lista")
                rep = self.modulos.get("reproductor")
                if lista and 0 <= getattr(lista, "_indice", -1) < len(getattr(lista, "_pistas", [])):
                    p = lista._pistas[lista._indice]
                    vals["ultima_pista_ruta"] = p.get("ruta", "")
                    vals["ultima_pista_indice"] = int(lista._indice)
                if rep:
                    vals["ultima_pos_ms"] = int(rep.ctx.motor.tiempo_ms() or 0)
            except Exception:
                pass
            self.ctx.config.establecer_varios(vals)
        except Exception:
            log.exception("No se pudo guardar el tamaño de la ventana")
        self.ctx.bus.emitir("cerrando")
        try:
            if getattr(self, "_control_web", None):
                self._control_web.detener()
        except Exception:
            pass
        try:
            self.ctx.motor.detener()
        finally:
            self.ctx.raiz.destroy()

    # --- menú ------------------------------------------------------------------
    def _visible(self, clave):
        visibles = self.ctx.config.obtener("paneles_visibles")
        return bool(visibles.get(clave, VISIBLE_POR_DEFECTO.get(clave, True)))

    def _crear_menu(self):
        raiz = self.ctx.raiz
        bus = self.ctx.bus
        barra = tk.Menu(raiz)
        archivo = tk.Menu(barra, tearoff=False)
        for etiqueta, tipo, acelerador in (("Abrir archivos…", "archivos", "Ctrl+O"), ("Abrir carpeta…", "carpeta", ""),
                                           ("Abrir enlace o radio…", "url", "Ctrl+L")):
            archivo.add_command(label=etiqueta, accelerator=acelerador,
                                command=lambda t=tipo: bus.emitir("abrir_externo", t))
        archivo.add_command(label="Explorar red local (Samba, SFTP…)…", accelerator="Ctrl+R",
                            command=lambda: bus.emitir("explorar_red"))
        archivo.add_command(label="Conectar a recurso SMB…", accelerator="Ctrl+Mayús+R",
                            command=lambda: bus.emitir("conectar_smb"))
        archivo.add_command(label="Abrir lista M3U / M3U8 / PLS…", command=lambda: bus.emitir("abrir_externo", "lista"))
        archivo.add_command(label="Guardar lista de reproducción como M3U8…",
                            command=lambda: bus.emitir("abrir_externo", "guardar"))
        archivo.add_separator()
        archivo.add_command(label="Elegir carpeta de música…", command=self.ajustes.elegir_carpeta)
        archivo.add_command(label="Reescanear biblioteca", command=self.modulos["biblioteca"].iniciar_escaneo)
        archivo.add_command(label="Releer etiquetas de toda la biblioteca",
                            command=self.modulos["biblioteca"].releer_etiquetas)
        archivo.add_separator()
        archivo.add_command(label="Salir", command=self.cerrar)
        barra.add_cascade(label="Archivo", menu=archivo)

        ver = tk.Menu(barra, tearoff=False)
        for clave, nombre in NOMBRES_PANELES:
            variable = tk.BooleanVar(value=self._visible(clave))
            self._variables[clave] = variable
            ver.add_checkbutton(label=nombre, variable=variable,
                                command=lambda c=clave: self._poner_panel(c, self._variables[c].get()))
        ver.add_separator()
        self._compacto_var = tk.BooleanVar(value=False)
        ver.add_checkbutton(label="Modo compacto (mini reproductor)", variable=self._compacto_var,
                            command=self._alternar_compacto, accelerator="Ctrl+Shift+M")
        ver.add_command(label="Now Playing (carátula grande y letras)…", command=self._mostrar_now_playing)
        barra.add_cascade(label="Ver", menu=ver)

        repro = tk.Menu(barra, tearoff=False)
        repro.add_command(label="Búsqueda global…", command=self._busqueda_global, accelerator="Ctrl+K")
        repro.add_command(label="Historial reciente…", command=self._mostrar_historial)
        repro.add_command(label="Compartir canción actual…", command=self._compartir_cancion_actual)
        repro.add_separator()
        repro.add_command(label="Sleep timer…", command=self._sleep_timer_dialogo)
        repro.add_command(label="Cancelar sleep timer", command=self._sleep_timer_cancelar)
        repro.add_separator()
        repro.add_command(label="Descargar letras de la lista (segundo plano)", command=self._prefetch_letras_lista)
        repro.add_command(label="Descargar letras faltantes de la biblioteca (segundo plano)", command=self._prefetch_letras_biblioteca)
        repro.add_separator()
        repro.add_command(label="Control web local…", command=self._control_web_dialogo)
        barra.add_cascade(label="Reproducción", menu=repro)

        barra.add_command(label="Ajustes", command=self.ajustes.mostrar)
        ayuda = tk.Menu(barra, tearoff=False)
        ayuda.add_command(label="Guía / README…", command=self._mostrar_readme)
        ayuda.add_command(label="Buscar actualizaciones…", command=self._buscar_actualizaciones)
        ayuda.add_separator()
        ayuda.add_command(label="Acerca de Linamp advance", command=self._acerca_de)
        barra.add_cascade(label="Ayuda", menu=ayuda)
        raiz.configure(menu=barra)

    def _prefetch_letras_evento(self, _pista=None):
        if not self._prefetch_letras:
            return
        lista = self.modulos.get("lista")
        pistas = []
        if lista and hasattr(lista, "proximas_pistas"):
            try:
                pistas = lista.proximas_pistas(20)
            except Exception:
                pistas = []
        if pistas:
            self._prefetch_letras.encolar(pistas, prioridad=True)

    def _prefetch_letras_lista(self):
        if not self._prefetch_letras:
            messagebox.showinfo("Letras", "El descargador de letras no está disponible.", parent=self.ctx.raiz)
            return
        lista = self.modulos.get("lista")
        pistas = []
        if lista:
            try:
                # cola + toda la lista visible
                pistas = list(getattr(lista, "_cola_reproduccion", [])) + list(getattr(lista, "_pistas", []))
            except Exception:
                pistas = []
        if not pistas:
            messagebox.showinfo("Letras", "No hay pistas en la lista de reproducción.", parent=self.ctx.raiz)
            return
        self._prefetch_letras.encolar(pistas, prioridad=True)
        messagebox.showinfo("Letras", f"Descarga en segundo plano iniciada para la lista ({len(pistas)} pistas revisadas).", parent=self.ctx.raiz)

    def _prefetch_letras_biblioteca(self):
        if not self._prefetch_letras:
            messagebox.showinfo("Letras", "El descargador de letras no está disponible.", parent=self.ctx.raiz)
            return
        def trabajo():
            try:
                pistas = self.ctx.db.consultar(limite=200000)
            except Exception:
                pistas = []
            self._prefetch_letras.encolar(pistas)
            try:
                self.ctx.raiz.after(0, lambda: messagebox.showinfo("Letras", f"Descarga en segundo plano iniciada para la biblioteca ({len(pistas)} pistas revisadas).", parent=self.ctx.raiz))
            except Exception:
                pass
        import threading
        threading.Thread(target=trabajo, name="letras-biblio", daemon=True).start()

    def _sleep_timer_dialogo(self):
        dlg = tk.Toplevel(self.ctx.raiz)
        dlg.title("Sleep timer")
        dlg.transient(self.ctx.raiz)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")
        ttk.Label(frm, text="Detener reproducción:").grid(row=0, column=0, columnspan=2, sticky="w")
        modo = tk.StringVar(value="minutos")
        ttk.Radiobutton(frm, text="Después de", variable=modo, value="minutos").grid(row=1, column=0, sticky="w", pady=(8,0))
        minutos = tk.IntVar(value=30)
        sp = ttk.Spinbox(frm, from_=1, to=600, textvariable=minutos, width=5)
        sp.grid(row=1, column=1, sticky="w", pady=(8,0))
        ttk.Label(frm, text="minutos").grid(row=1, column=2, sticky="w", padx=(4,0), pady=(8,0))
        ttk.Radiobutton(frm, text="Al finalizar la pista actual", variable=modo, value="pista").grid(row=2, column=0, columnspan=3, sticky="w", pady=(6,0))
        estado = tk.StringVar(value=self._sleep_estado_texto())
        ttk.Label(frm, textvariable=estado).grid(row=3, column=0, columnspan=3, sticky="w", pady=(10,0))

        def activar():
            self._sleep_timer_cancelar(silencioso=True)
            if modo.get() == "pista":
                self._sleep_fin_pista = True
                self.ctx.sleep_fin_pista = True
                estado.set("Activo: al finalizar la pista actual.")
            else:
                try:
                    m = max(1, min(600, int(minutos.get())))
                except Exception:
                    m = 30
                ms = m * 60 * 1000
                self._sleep_fin_pista = False
                self._sleep_after_id = self.ctx.raiz.after(ms, self._sleep_disparar)
                estado.set("Activo: en %d minuto(s)." % m)
            dlg.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=3, sticky="e", pady=(12,0))
        ttk.Button(btns, text="Activar", command=activar).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Cancelar timer", command=lambda: (self._sleep_timer_cancelar(), estado.set(self._sleep_estado_texto()))).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Cerrar", command=dlg.destroy).pack(side="left")

    def _sleep_estado_texto(self):
        if self._sleep_fin_pista:
            return "Estado: activo (al finalizar la pista)."
        if self._sleep_after_id is not None:
            return "Estado: activo (temporizador en curso)."
        return "Estado: sin sleep timer."

    def _sleep_timer_cancelar(self, silencioso=False):
        if self._sleep_after_id is not None:
            try:
                self.ctx.raiz.after_cancel(self._sleep_after_id)
            except Exception:
                pass
            self._sleep_after_id = None
        self._sleep_fin_pista = False
        self.ctx.sleep_fin_pista = False
        if not silencioso:
            try:
                messagebox.showinfo("Sleep timer", "Sleep timer cancelado.", parent=self.ctx.raiz)
            except Exception:
                pass

    def _sleep_disparar(self):
        self._sleep_after_id = None
        self._sleep_fin_pista = False
        self.ctx.sleep_fin_pista = False
        try:
            self.ctx.motor.detener()
            self.ctx.bus.emitir("pista_detenida")
        except Exception:
            pass

    def _mpris_tick(self):
        try:
            if self._mpris:
                estado = self.ctx.motor.estado()
                self._mpris.actualizar_estado(estado)
                try:
                    self._mpris.actualizar_volumen(self.ctx.config.obtener("volumen"))
                except Exception:
                    pass
        except Exception:
            pass
        try:
            self.ctx.raiz.after(2000, self._mpris_tick)
        except Exception:
            pass

    def _registrar_historial(self, pista):
        if not isinstance(pista, dict):
            return
        ruta = (pista.get("ruta") or "").strip()
        if not ruta:
            return
        entrada = {
            "ruta": ruta,
            "titulo": pista.get("titulo") or ruta,
            "artista": pista.get("artista") or "",
            "album": pista.get("album") or "",
            "duracion": int(pista.get("duracion") or 0),
        }
        hist = [h for h in getattr(self, "_historial", []) if isinstance(h, dict) and h.get("ruta") != ruta]
        hist.insert(0, entrada)
        self._historial = hist[:30]
        try:
            self.ctx.config.establecer("historial_reproduccion", self._historial)
        except Exception:
            pass

    def _mostrar_historial(self):
        dlg = tk.Toplevel(self.ctx.raiz)
        dlg.title("Historial reciente")
        dlg.transient(self.ctx.raiz)
        dlg.geometry("760x420")
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(0, weight=1)
        cols = ("titulo", "artista", "ruta")
        arbol = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="extended")
        for c, t, w in (("titulo", "Título", 280), ("artista", "Artista", 180), ("ruta", "Ruta/URL", 280)):
            arbol.heading(c, text=t)
            arbol.column(c, width=w)
        arbol.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        sb = ttk.Scrollbar(dlg, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns", pady=8)
        items = list(getattr(self, "_historial", []))
        for i, p in enumerate(items):
            arbol.insert("", "end", iid=str(i), values=(p.get("titulo",""), p.get("artista",""), p.get("ruta","")))
        def seleccionadas():
            res = []
            for iid in arbol.selection():
                try:
                    res.append(items[int(iid)])
                except Exception:
                    pass
            return res
        def reproducir(*_a):
            sel = seleccionadas()
            if sel:
                self.ctx.bus.emitir("agregar_pistas", sel, True)
        def agregar(*_a):
            sel = seleccionadas()
            if sel:
                self.ctx.bus.emitir("agregar_pistas", sel, False)
        def limpiar():
            self._historial = []
            self.ctx.config.establecer("historial_reproduccion", [])
            arbol.delete(*arbol.get_children())
        pie = ttk.Frame(dlg, padding=8)
        pie.grid(row=1, column=0, sticky="ew")
        ttk.Button(pie, text="Reproducir", command=reproducir).pack(side="left")
        ttk.Button(pie, text="Agregar a la lista", command=agregar).pack(side="left", padx=(6,0))
        ttk.Button(pie, text="Limpiar historial", command=limpiar).pack(side="left", padx=(6,0))
        ttk.Button(pie, text="Cerrar", command=dlg.destroy).pack(side="right")
        arbol.bind("<Double-1>", reproducir)

    def _alternar_reanudar_sesion(self):
        self.ctx.config.establecer("reanudar_sesion", bool(self._var_reanudar.get()))

    def _configurar_crossfade(self):
        dlg = tk.Toplevel(self.ctx.raiz)
        dlg.title("Crossfade")
        dlg.transient(self.ctx.raiz)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")
        ttk.Label(frm, text="Duración del crossfade (segundos, 0 = desactivado):").grid(row=0, column=0, sticky="w")
        var = tk.IntVar(value=int(self.ctx.config.obtener("crossfade_seg") or 0))
        tk.Spinbox(frm, from_=0, to=15, textvariable=var, width=6).grid(row=1, column=0, sticky="w", pady=(6,0))
        def guardar():
            try:
                v = max(0, min(15, int(var.get())))
            except Exception:
                v = 0
            self.ctx.config.establecer("crossfade_seg", v)
            dlg.destroy()
        btns = ttk.Frame(frm)
        btns.grid(row=2, column=0, sticky="e", pady=(12,0))
        ttk.Button(btns, text="Guardar", command=guardar).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Cancelar", command=dlg.destroy).pack(side="left")

    def _configurar_stream_lan(self):
        import socket
        dlg = tk.Toplevel(self.ctx.raiz)
        dlg.title("Transmitir por red local")
        dlg.transient(self.ctx.raiz)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        activo = tk.BooleanVar(value=bool(self.ctx.config.obtener("stream_lan_activo")))
        puerto = tk.IntVar(value=int(self.ctx.config.obtener("stream_lan_puerto") or 8000))

        ttk.Checkbutton(frm, text="Activar transmisión por red local (LAN)", variable=activo).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frm, text="Puerto:").grid(row=1, column=0, sticky="w", pady=(8,0))
        tk.Spinbox(frm, from_=1024, to=65535, textvariable=puerto, width=8).grid(row=1, column=1, sticky="w", pady=(8,0))

        def ip_local():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                ip = s.getsockname()[0]
                s.close()
                return ip
            except Exception:
                return "127.0.0.1"

        url_var = tk.StringVar()
        def actualizar_url(*_a):
            try:
                p = int(puerto.get())
            except Exception:
                p = 8000
            url_var.set(f"http://{ip_local()}:{p}/stream.mp3")
        actualizar_url()
        puerto.trace_add("write", actualizar_url)

        ttk.Label(frm, text="URL para otros dispositivos:").grid(row=2, column=0, columnspan=2, sticky="w", pady=(10,0))
        ttk.Entry(frm, textvariable=url_var, width=42, state="readonly").grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4,0))
        ttk.Label(frm, text="Nota: se aplica a la siguiente pista (o vuelve a reproducir la actual).", foreground="#666666").grid(row=4, column=0, columnspan=2, sticky="w", pady=(8,0))

        def guardar():
            try:
                p = max(1024, min(65535, int(puerto.get())))
            except Exception:
                p = 8000
            a = bool(activo.get())
            self.ctx.config.establecer_varios({"stream_lan_activo": a, "stream_lan_puerto": p})
            try:
                self.ctx.motor.configurar_stream(a, p)
            except Exception:
                pass
            dlg.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12,0))
        ttk.Button(btns, text="Guardar", command=guardar).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Cerrar", command=dlg.destroy).pack(side="left")

    def _restaurar_sesion(self):
        # Restaura la última pista/posición si el usuario lo activó.
        try:
            lista = self.modulos.get("lista")
            rep = self.modulos.get("reproductor")
            if not lista or not rep:
                return
            indice = int(self.ctx.config.obtener("ultima_pista_indice") or -1)
            ruta = (self.ctx.config.obtener("ultima_pista_ruta") or "").strip()
            pos_ms = int(self.ctx.config.obtener("ultima_pos_ms") or 0)
            objetivo = -1
            pistas = getattr(lista, "_pistas", [])
            if 0 <= indice < len(pistas) and pistas[indice].get("ruta") == ruta:
                objetivo = indice
            else:
                for i, p in enumerate(pistas):
                    if p.get("ruta") == ruta and ruta:
                        objetivo = i
                        break
            if objetivo < 0:
                return
            lista._reproducir(objetivo, manual=False)
            def aplicar_pos():
                try:
                    dur = rep.ctx.motor.duracion_ms()
                    if pos_ms > 0 and dur > 0:
                        rep.ctx.motor.buscar(max(0.0, min(0.999, pos_ms / dur)))
                    rep.ctx.motor.pausar()
                except Exception:
                    pass
            self.ctx.raiz.after(600, aplicar_pos)
        except Exception:
            pass

    def _mostrar_now_playing(self):
        if not hasattr(self, "_now_playing") or self._now_playing is None:
            from modulos.now_playing import VentanaNowPlaying
            self._now_playing = VentanaNowPlaying(self.ctx)
        self._now_playing.mostrar()

    def _control_web_iniciar(self, mostrar=False):
        try:
            from servicios.control_web import ControlWeb
        except Exception as e:
            if mostrar:
                messagebox.showerror("Control web", f"No se pudo cargar el control web: {e}", parent=self.ctx.raiz)
            return
        puerto = self.ctx.config.obtener("control_web_puerto") or 8765
        try:
            puerto = int(puerto)
        except Exception:
            puerto = 8765
        if self._control_web and self._control_web.activo():
            if mostrar:
                messagebox.showinfo("Control web", f"El control web ya está activo en:\n{self._control_web.url}", parent=self.ctx.raiz)
            return
        try:
            self._control_web = ControlWeb(self.ctx, host="127.0.0.1", puerto=puerto)
            self._control_web.iniciar()
            self.ctx.config.establecer("control_web_activo", True)
            if mostrar:
                messagebox.showinfo("Control web", f"Control web activo (solo local):\n{self._control_web.url}\n\nÁbrelo desde el navegador en este equipo.", parent=self.ctx.raiz)
        except Exception as e:
            self._control_web = None
            self.ctx.config.establecer("control_web_activo", False)
            if mostrar:
                messagebox.showerror("Control web", f"No se pudo iniciar el control web:\n{e}", parent=self.ctx.raiz)

    def _control_web_detener(self, mostrar=False):
        if self._control_web:
            try:
                self._control_web.detener()
            except Exception:
                pass
        self._control_web = None
        self.ctx.config.establecer("control_web_activo", False)
        if mostrar:
            messagebox.showinfo("Control web", "Control web detenido.", parent=self.ctx.raiz)

    def _control_web_dialogo(self):
        dlg = tk.Toplevel(self.ctx.raiz)
        dlg.title("Control web local")
        dlg.transient(self.ctx.raiz)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")
        ttk.Label(frm, text="Permite controlar Linamp desde el navegador (solo este equipo).").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frm, text="Puerto:").grid(row=1, column=0, sticky="w", pady=(10,2))
        var_puerto = tk.StringVar(value=str(self.ctx.config.obtener("control_web_puerto") or 8765))
        ttk.Entry(frm, textvariable=var_puerto, width=8).grid(row=1, column=1, sticky="w", pady=(10,2))
        estado = tk.StringVar(value=("Activo: " + self._control_web.url) if (self._control_web and self._control_web.activo()) else "Inactivo")
        ttk.Label(frm, textvariable=estado).grid(row=2, column=0, columnspan=2, sticky="w", pady=(8,8))

        def iniciar():
            try:
                puerto = int(var_puerto.get().strip() or "8765")
            except Exception:
                puerto = 8765
            self.ctx.config.establecer("control_web_puerto", puerto)
            self._control_web_iniciar(mostrar=False)
            if self._control_web and self._control_web.activo():
                estado.set("Activo: " + self._control_web.url)
            else:
                estado.set("Inactivo")

        def detener():
            self._control_web_detener(mostrar=False)
            estado.set("Inactivo")

        def abrir():
            url = self._control_web.url if (self._control_web and self._control_web.activo()) else f"http://127.0.0.1:{var_puerto.get().strip() or '8765'}/"
            try:
                import webbrowser
                webbrowser.open(url)
            except Exception:
                messagebox.showinfo("Control web", url, parent=dlg)

        botones = ttk.Frame(frm)
        botones.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6,0))
        ttk.Button(botones, text="Iniciar", command=iniciar).pack(side="left")
        ttk.Button(botones, text="Detener", command=detener).pack(side="left", padx=6)
        ttk.Button(botones, text="Abrir en navegador", command=abrir).pack(side="left")
        ttk.Button(botones, text="Cerrar", command=dlg.destroy).pack(side="right")

    def _compartir_cancion_actual(self):
        rep = self.modulos.get("reproductor")
        pista = getattr(rep, "_pista", None) or {}
        titulo = (pista.get("titulo") or "").strip()
        artista = (pista.get("artista") or "").strip()
        album = (pista.get("album") or "").strip()
        ruta = (pista.get("ruta") or "").strip()
        if not titulo and not ruta:
            messagebox.showinfo("Compartir", "No hay ninguna canción reproduciéndose.", parent=self.ctx.raiz)
            return
        if not titulo:
            from nucleo.utilidades import titulo_desde_ruta
            titulo = titulo_desde_ruta(ruta)
        linea = f"{artista} - {titulo}" if artista else titulo
        texto = f"Estoy escuchando: {linea}"
        if album:
            texto += f"\nÁlbum: {album}"
        if ruta and (ruta.startswith("http://") or ruta.startswith("https://")):
            texto += f"\nEnlace: {ruta}"
        texto += "\n#LinampAdvance"
        try:
            self.ctx.raiz.clipboard_clear()
            self.ctx.raiz.clipboard_append(texto)
            self.ctx.raiz.update()
        except Exception as e:
            messagebox.showerror("Compartir", f"No se pudo copiar al portapapeles: {e}", parent=self.ctx.raiz)
            return
        messagebox.showinfo("Compartir", "Texto copiado al portapapeles:\n\n" + texto, parent=self.ctx.raiz)

    def _busqueda_global(self, evento=None):
        dlg = tk.Toplevel(self.ctx.raiz)
        dlg.title("Búsqueda global")
        dlg.transient(self.ctx.raiz)
        dlg.geometry("820x480")
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(2, weight=1)

        frm = ttk.Frame(dlg, padding=8)
        frm.grid(row=0, column=0, sticky="ew")
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Buscar:").grid(row=0, column=0, padx=(0,6))
        var = tk.StringVar()
        ent = ttk.Entry(frm, textvariable=var)
        ent.grid(row=0, column=1, sticky="ew")
        ttk.Button(frm, text="Buscar", command=lambda: buscar()).grid(row=0, column=2, padx=(6,0))

        estado = tk.StringVar(value="Busca en biblioteca local, favoritos, historial, podcasts y radios.")
        ttk.Label(dlg, textvariable=estado).grid(row=1, column=0, sticky="w", padx=8)

        cols = ("tipo", "titulo", "detalle")
        arbol = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="extended")
        arbol.heading("tipo", text="Tipo")
        arbol.heading("titulo", text="Título")
        arbol.heading("detalle", text="Detalle")
        arbol.column("tipo", width=110, stretch=False)
        arbol.column("titulo", width=320)
        arbol.column("detalle", width=340)
        arbol.grid(row=2, column=0, sticky="nsew", padx=8, pady=4)
        sb = ttk.Scrollbar(dlg, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=sb.set)
        sb.grid(row=2, column=1, sticky="ns", pady=4)

        resultados = []  # dicts con pista/tipo

        def buscar(*_a):
            q = var.get().strip().lower()
            arbol.delete(*arbol.get_children())
            resultados.clear()
            if not q:
                estado.set("Escribe algo para buscar.")
                return
            # biblioteca local
            try:
                filas = self.ctx.db.consultar(var.get().strip(), "todo", None, 200)
            except Exception:
                filas = []
            for p in filas:
                resultados.append({"tipo": "Biblioteca", "pista": p})
            # favoritos
            for p in (self.ctx.config.obtener("favoritos") or []):
                if not isinstance(p, dict):
                    continue
                texto = ((p.get("titulo") or "") + " " + (p.get("artista") or "") + " " + (p.get("ruta") or "")).lower()
                if q in texto:
                    resultados.append({"tipo": "Favorito", "pista": p})
            # podcasts (feeds guardados)
            for item in (self.ctx.config.obtener("podcasts_fuentes") or []):
                if isinstance(item, str):
                    url, nombre = item, item
                elif isinstance(item, dict):
                    url, nombre = item.get("url", ""), item.get("nombre", "") or item.get("url", "")
                else:
                    continue
                if q in (nombre or "").lower() or q in (url or "").lower():
                    resultados.append({"tipo": "Podcast", "pista": {"ruta": url, "titulo": nombre, "artista": "", "album": "Podcast", "duracion": 0}})
            # historial reciente
            for h in (self.ctx.config.obtener("historial_reproduccion") or []):
                if not isinstance(h, dict):
                    continue
                texto = ((h.get("titulo") or "") + " " + (h.get("artista") or "") + " " + (h.get("ruta") or "")).lower()
                if q in texto:
                    resultados.append({"tipo": "Historial", "pista": {"ruta": h.get("ruta",""), "titulo": h.get("titulo") or h.get("ruta",""), "artista": h.get("artista",""), "album": h.get("album",""), "duracion": h.get("duracion",0) or 0}})
            # radios (nombres de listas)
            try:
                from modulos.biblioteca import _radios_por_defecto
                radios = list(_radios_por_defecto())
            except Exception:
                radios = []
            for url in radios:
                nombre = url.rstrip('/').split('/')[-1].rsplit('.',1)[0].replace('_',' ').replace('-',' ')
                if q in nombre.lower() or q in url.lower():
                    resultados.append({"tipo": "Radio", "pista": {"ruta": url, "titulo": nombre, "artista": "", "album": "Radio online", "duracion": 0}})
            # pintar
            for i, r in enumerate(resultados[:500]):
                p = r["pista"]
                detalle = p.get("artista") or p.get("album") or p.get("ruta", "")
                arbol.insert("", "end", iid=str(i), values=(r["tipo"], p.get("titulo") or p.get("ruta",""), detalle))
            tipos = {}
            for r in resultados:
                tipos[r["tipo"]] = tipos.get(r["tipo"], 0) + 1
            resumen = ", ".join(f"{k}: {v}" for k, v in tipos.items())
            estado.set(("%d resultado(s)" % len(resultados)) + (f"  ({resumen})" if resumen else ""))

        def seleccionadas():
            pistas = []
            for iid in arbol.selection():
                try:
                    r = resultados[int(iid)]
                except Exception:
                    continue
                p = r["pista"]
                if r["tipo"] == "Radio":
                    # cargar lista de radio como fuente (abrir en biblioteca)
                    pass
                pistas.append(p)
            return pistas

        def reproducir(*_a):
            sel = arbol.selection()
            if not sel:
                return
            # si es radio (url de lista m3u), resolverla
            items = []
            for iid in sel:
                r = resultados[int(iid)]
                p = r["pista"]
                if r["tipo"] == "Radio":
                    try:
                        from servicios import listas_reproduccion as svc
                        entradas, _av = svc.resolver_enlace(p["ruta"])
                        for e in entradas[:200]:
                            items.append({"ruta": e.get("ruta",""), "titulo": e.get("titulo") or e.get("ruta",""), "artista":"", "album":"Radio online", "duracion": e.get("duracion",0) or 0})
                    except Exception:
                        items.append(p)
                elif r["tipo"] == "Podcast":
                    try:
                        from servicios import listas_reproduccion as svc
                        entradas, _av = svc.resolver_podcast(p["ruta"])
                        for e in entradas[:200]:
                            items.append({"ruta": e.get("ruta",""), "titulo": e.get("titulo") or e.get("ruta",""), "artista":"", "album":"Podcast", "duracion": e.get("duracion",0) or 0})
                    except Exception:
                        pass
                else:
                    items.append(p)
            if items:
                self.ctx.bus.emitir("agregar_pistas", items, True)

        def agregar(*_a):
            sel = arbol.selection()
            if not sel:
                return
            items = []
            for iid in sel:
                r = resultados[int(iid)]
                p = r["pista"]
                if r["tipo"] == "Radio":
                    try:
                        from servicios import listas_reproduccion as svc
                        entradas, _av = svc.resolver_enlace(p["ruta"])
                        for e in entradas[:200]:
                            items.append({"ruta": e.get("ruta",""), "titulo": e.get("titulo") or e.get("ruta",""), "artista":"", "album":"Radio online", "duracion": e.get("duracion",0) or 0})
                    except Exception:
                        items.append(p)
                elif r["tipo"] == "Podcast":
                    try:
                        from servicios import listas_reproduccion as svc
                        entradas, _av = svc.resolver_podcast(p["ruta"])
                        for e in entradas[:200]:
                            items.append({"ruta": e.get("ruta",""), "titulo": e.get("titulo") or e.get("ruta",""), "artista":"", "album":"Podcast", "duracion": e.get("duracion",0) or 0})
                    except Exception:
                        pass
                else:
                    items.append(p)
            if items:
                self.ctx.bus.emitir("agregar_pistas", items, False)

        def agregar_siguiente(*_a):
            sel = arbol.selection()
            if not sel:
                return
            items = []
            for iid in sel:
                r = resultados[int(iid)]
                p = r["pista"]
                if r["tipo"] in ("Radio", "Podcast"):
                    # para fuentes, agregar a lista (resolución completa) es más seguro
                    pass
                items.append(p)
            items = [p for p in items if p.get("ruta")]
            if items:
                self.ctx.bus.emitir("agregar_pistas_siguiente", items)

        def copiar_ruta(*_a):
            sel = arbol.selection()
            if not sel:
                return
            rutas = []
            for iid in sel:
                try:
                    p = resultados[int(iid)]["pista"]
                except Exception:
                    continue
                if p.get("ruta"):
                    rutas.append(p["ruta"])
            if rutas:
                txt = "\n".join(rutas)
                try:
                    dlg.clipboard_clear(); dlg.clipboard_append(txt); dlg.update()
                    estado.set(f"Copiada(s) {len(rutas)} ruta(s) al portapapeles.")
                except Exception:
                    pass

        pie = ttk.Frame(dlg, padding=8)
        pie.grid(row=3, column=0, sticky="ew")
        ttk.Button(pie, text="Reproducir", command=reproducir).pack(side="left")
        ttk.Button(pie, text="Agregar a la lista", command=agregar).pack(side="left", padx=(6,0))
        ttk.Button(pie, text="Agregar siguiente", command=agregar_siguiente).pack(side="left", padx=(6,0))
        ttk.Button(pie, text="Copiar ruta", command=copiar_ruta).pack(side="left", padx=(6,0))
        ttk.Button(pie, text="Cerrar", command=dlg.destroy).pack(side="right")
        arbol.bind("<Double-1>", reproducir)
        ent.bind("<Return>", buscar)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())
        ent.focus_set()

    def _sleep_al_terminar(self):
        if self._sleep_fin_pista:
            self._sleep_fin_pista = False
            self.ctx.sleep_fin_pista = False
            try:
                self.ctx.motor.detener()
                self.ctx.bus.emitir("pista_detenida")
            except Exception:
                pass

    def _buscar_actualizaciones(self):
        import json
        import threading
        import urllib.request

        def trabajo():
            url = "https://api.github.com/repos/leo180g-bot/linamp-advance/releases/latest"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Linamp-advance/%s" % VERSION_ACTUAL})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    datos = json.loads(resp.read().decode("utf-8", errors="replace"))
                ultima = str(datos.get("tag_name", "")).strip().lstrip("v")
                if not ultima:
                    raise ValueError("No se pudo leer la versión más reciente.")
            except Exception as e:
                msg = (
                    "No se pudo comprobar si hay actualizaciones.\n\n"
                    "Detalle: %s\n\n"
                    "Para actualizar manualmente cuando haya conexión:\n"
                    "  sudo apt update\n"
                    "  sudo apt install --only-upgrade linamp-advance" % e
                )
                self.ctx.raiz.after(0, lambda: messagebox.showwarning("Actualizaciones", msg, parent=self.ctx.raiz))
                return

            def parsear(v):
                partes = []
                for p in str(v).replace("-", ".").split("."):
                    try:
                        partes.append(int(p))
                    except ValueError:
                        partes.append(0)
                return tuple(partes)

            actual = VERSION_ACTUAL
            if parsear(ultima) > parsear(actual):
                msg = (
                    "Hay una nueva versión disponible.\n\n"
                    "Instalada: %s\n"
                    "Disponible: %s\n\n"
                    "Para actualizar (Debian/Ubuntu/Mint):\n"
                    "  sudo apt update\n"
                    "  sudo apt install --only-upgrade linamp-advance\n\n"
                    "Luego cierra y vuelve a abrir Linamp advance." % (actual, ultima)
                )
                self.ctx.raiz.after(0, lambda: messagebox.showinfo("Actualizaciones", msg, parent=self.ctx.raiz))
            else:
                msg = (
                    "Linamp advance está actualizado.\n\n"
                    "Instalada: %s\n"
                    "Última disponible: %s\n\n"
                    "Si más adelante quieres comprobar manualmente:\n"
                    "  apt policy linamp-advance\n"
                    "  sudo apt update\n"
                    "  sudo apt install --only-upgrade linamp-advance" % (actual, ultima)
                )
                self.ctx.raiz.after(0, lambda: messagebox.showinfo("Actualizaciones", msg, parent=self.ctx.raiz))

        threading.Thread(target=trabajo, name="buscar-actualizaciones", daemon=True).start()

    def _acerca_de(self):
        messagebox.showinfo(
            "Acerca de Linamp advance",
            "Linamp advance %s\n\n"
            "Reproductor de audio para Linux con estilo Winamp.\n"
            "Python 3 + Tkinter + libVLC + SQLite.\n\n"
            "Incluye biblioteca, ecualizador, listas, letras, radios y podcasts." % VERSION_ACTUAL,
            parent=self.ctx.raiz,
        )

    def _mostrar_readme(self):
        from pathlib import Path
        raiz = self.ctx.raiz
        ruta = Path(__file__).resolve().parents[1] / "README.md"
        texto = ""
        try:
            texto = ruta.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            messagebox.showwarning("Guía / README", f"No se pudo leer README.md:\n\n{e}", parent=raiz)
            return

        dlg = tk.Toplevel(raiz)
        dlg.title("Linamp advance - Guía / README")
        dlg.geometry("900x700")
        dlg.minsize(600, 400)
        dlg.transient(raiz)
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(0, weight=1)

        marco = ttk.Frame(dlg, padding=8)
        marco.grid(row=0, column=0, sticky="nsew")
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)

        txt = tk.Text(marco, wrap="word", padx=10, pady=10)
        txt.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(marco, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns")

        txt.insert("1.0", texto)
        txt.configure(state="disabled")

        pie = ttk.Frame(marco)
        pie.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Label(pie, text=str(ruta)).pack(side="left")
        ttk.Button(pie, text="Cerrar", command=dlg.destroy).pack(side="right")

    def _actualizar_titulo_compacto(self, pista=None):
        if not self._modo_compacto:
            return
        if not pista:
            self.ctx.raiz.title("Linamp advance (compacto)")
            return
        titulo = (pista.get("titulo") or "").strip()
        artista = (pista.get("artista") or "").strip()
        if artista and titulo:
            texto = f"{artista} - {titulo}"
        else:
            texto = titulo or "Linamp advance"
        self.ctx.raiz.title(texto + "  •  Linamp (compacto)")

    def _alternar_compacto(self):
        raiz = self.ctx.raiz
        if not self._modo_compacto:
            # entrar en modo compacto
            self._geom_normal = raiz.geometry()
            self._modo_compacto = True
            self._compacto_var.set(True)

            # Ocultar paneles secundarios manualmente (sin modificar la config guardada).
            for clave in ("ecualizador", "lista", "generador", "visualizacion", "biblioteca", "registro"):
                mod = self.modulos.get(clave)
                if mod is None:
                    continue
                try:
                    mod.grid_remove()
                except Exception:
                    pass
            try:
                for clave in ("lista", "generador", "visualizacion"):
                    self._top_paned.forget(self.modulos[clave])
            except Exception:
                pass
            try:
                self._top_paned.grid_remove()
            except Exception:
                pass
            try:
                self._division.forget(self._bottom)
            except Exception:
                pass

            # mostrar solo reproductor
            try:
                self.modulos["reproductor"].grid(row=0, column=0, rowspan=2, columnspan=1, sticky="nsew")
            except Exception:
                pass

            raiz.attributes("-topmost", True)
            raiz.minsize(420, 130)
            raiz.update_idletasks()
            raiz.geometry("560x170")
            try:
                pista = getattr(self.ctx, "pista_actual", None)
            except Exception:
                pista = None
            self._actualizar_titulo_compacto(pista)
        else:
            # salir de modo compacto
            self._modo_compacto = False
            self._compacto_var.set(False)
            raiz.attributes("-topmost", False)
            raiz.minsize(900, 500)
            raiz.title("Linamp advance")

            # restaurar división y paneles
            try:
                self._division.add(self._bottom, weight=3)
            except Exception:
                pass
            try:
                self._top_paned.grid(row=0, column=1, rowspan=2, sticky="nsew")
            except Exception:
                pass

            # restaurar visibilidad desde la config (sin alterarla al entrar a compacto)
            visibles = self.ctx.config.obtener("paneles_visibles")
            for clave, nombre in NOMBRES_PANELES:
                val = bool(visibles.get(clave, VISIBLE_POR_DEFECTO.get(clave, True)))
                if clave in self._variables:
                    self._variables[clave].set(val)
            self._aplicar_visibilidad()

            raiz.update_idletasks()
            geom = self._geom_normal or GEOMETRIA_INICIAL
            raiz.geometry(geom)
            self._geom_normal = None

    def _poner_panel(self, clave, visible):
        """Mostrar u ocultar una ventana (desde el menú Ver o los botones EQ y PL del reproductor)."""
        if self._modo_compacto:
            # salir de compacto para poder mostrar paneles
            self._alternar_compacto()
        visibles = dict(self.ctx.config.obtener("paneles_visibles"))
        visibles[clave] = bool(visible)
        self.ctx.config.establecer("paneles_visibles", visibles)
        if clave in self._variables:
            self._variables[clave].set(bool(visible))
        self._aplicar_visibilidad()
        self.ctx.bus.emitir("panel_cambiado", clave, bool(visible))

    # --- distribución -------------------------------------------------------------
    def _guardar_sash_top(self):
        try:
            # Guarda la posición del primer sash del paned superior (lista/generador/visualización).
            if hasattr(self, "_top_paned") and len(self._top_paned.panes()) >= 2:
                pos = int(self._top_paned.sashpos(0))
                if pos > 50:
                    self._top_sash_guardado = pos
                    self.ctx.config.establecer("panel_top_sash", pos)
        except Exception:
            pass

    def _aplicar_visibilidad(self):
        # guardar ancho actual antes de desmontar (si hay panes)
        self._guardar_sash_top()
        # paneles dentro del paned horizontal (orden estable) - letras va en ventana separada
        for clave in ("lista", "generador", "visualizacion"):
            mod = self.modulos.get(clave)
            if not mod:
                continue
            try:
                self._top_paned.forget(mod)
            except Exception:
                pass
        for clave, modulo in self.modulos.items():
            if clave in ("lista", "generador", "visualizacion", "letras"):
                continue
            if not self._visible(clave):
                modulo.grid_remove()
                continue
            if clave in POSICIONES_TOP:
                fila, columna, filas, columnas, pegado = POSICIONES_TOP[clave]
                modulo.grid(row=fila, column=columna, rowspan=filas, columnspan=columnas, sticky=pegado)
            elif clave == "biblioteca":
                modulo.grid(row=0, column=0, sticky="nsew")
            elif clave == "registro":
                # el registro va debajo de la biblioteca
                modulo.grid(row=1, column=0, sticky="nsew")
                self._bottom.rowconfigure(1, weight=0)
        # agregar lista/generador/visualizacion al paned (letras es ventana separada)
        for clave, peso in (("lista", 3), ("generador", 2), ("visualizacion", 2)):
            modulo = self.modulos.get(clave)
            if modulo and self._visible(clave):
                self._top_paned.add(modulo, weight=peso)
        # restaurar sashes si hay más de un panel en el paned (varios intentos por timing)
        if len(self._top_paned.panes()) >= 2:
            for ms in (50, 150, 400):
                self.ctx.raiz.after(ms, self._restaurar_sash_top)

    def _ajustar_division(self):
        """Da más espacio a la biblioteca (parte inferior) que al panel superior."""
        try:
            self.ctx.raiz.update_idletasks()
            alto = max(self.ctx.raiz.winfo_height(), 1)
            # el panel superior ocupa ~35% (reproductor/lista/letras)
            self._division.sashpos(0, max(180, int(alto * 0.35)))
        except Exception:
            pass
        self.ctx.raiz.after(100, self._restaurar_sash_top)

    def _restaurar_sash_top(self):
        try:
            if not hasattr(self, "_top_paned"):
                return
            panes = self._top_paned.panes()
            if len(panes) < 2:
                return
            total = max(0, int(self._top_paned.winfo_width()))
            if total <= 100:
                # esperar a que haya ancho real
                return

            if len(panes) == 2:
                pos = int(getattr(self, "_top_sash_guardado", 0) or self.ctx.config.obtener("panel_top_sash") or 0)
                if pos <= 50:
                    pos = int(total * 0.58)
                minimo = 160
                maximo = total - 180
                if maximo < minimo:
                    maximo = total - 100
                if maximo < minimo:
                    minimo = 80
                    maximo = total - 80
                pos = max(minimo, min(pos, maximo))
                self._top_paned.sashpos(0, pos)
                if pos > 50:
                    self._top_sash_guardado = pos
            else:
                # 3 paneles (lista/generador/visualizacion): distribuir proporcionalmente.
                pos0 = int(getattr(self, "_top_sash_guardado", 0) or self.ctx.config.obtener("panel_top_sash") or 0)
                if pos0 <= 50 or pos0 >= total - 200:
                    pos0 = int(total * 0.50)
                pos0 = max(160, min(pos0, total - 320))
                pos1 = pos0 + max(160, int((total - pos0) * 0.55))
                pos1 = max(pos0 + 140, min(pos1, total - 160))
                self._top_paned.sashpos(0, pos0)
                self._top_paned.sashpos(1, pos1)
                if pos0 > 50:
                    self._top_sash_guardado = pos0
        except Exception:
            pass

    # --- atajos de teclado ---------------------------------------------------------
    def _crear_atajos(self):
        raiz = self.ctx.raiz
        reproductor = self.modulos["reproductor"]
        bus = self.ctx.bus
        for secuencia, accion in (
                ("<Control-space>", reproductor.alternar_reproduccion),
                ("<Control-s>", reproductor.detener),
                ("<Alt-Right>", lambda: bus.emitir("pedir_siguiente")),
                ("<Alt-Left>", lambda: bus.emitir("pedir_anterior")),
                ("<Control-Up>", lambda: reproductor.cambiar_volumen_relativo(5)),
                ("<Control-Down>", lambda: reproductor.cambiar_volumen_relativo(-5)),
                ("<Control-o>", lambda: bus.emitir("abrir_externo", "archivos")),
                ("<Control-l>", lambda: bus.emitir("abrir_externo", "url")),
                ("<Control-k>", self._busqueda_global),
                ("<Control-r>", lambda: bus.emitir("explorar_red")),
                ("<Control-Shift-R>", lambda: bus.emitir("conectar_smb")),
                ("<Control-Shift-M>", lambda: self._alternar_compacto())):
            raiz.bind(secuencia, lambda evento, a=accion: a())
