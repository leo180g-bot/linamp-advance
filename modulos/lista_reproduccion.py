"""Módulo 2 - Lista de reproducción (ventana «Lista» al estilo Winamp): negra con texto verde, barra
inferior de botones, arrastrar y soltar desde la biblioteca, Supr para quitar, y se recuerda entre
sesiones. Aleatorio y repetir se controlan desde el reproductor (o el botón LISTA)."""
import os
import random
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk

from interfaz import dialogos, temas, ventanas_winamp
from interfaz.widgets_tk import BarraTitulo, LienzoSuperficie
from nucleo import almacen, registro_errores, rutas
from nucleo.utilidades import duracion_texto, es_url, formato_segundos, titulo_desde_ruta
from servicios import listas_reproduccion
from servicios import descargas_podcast as svc_descargas

log = registro_errores.obtener("lista")

MAX_ERRORES_SEGUIDOS = 10
MODOS_REPETIR = (("no", "No"), ("lista", "Lista"), ("pista", "Pista"))
CAMPOS_GUARDADOS = ("ruta", "titulo", "artista", "album", "genero", "duracion", "pista", "anio",
                    "bitrate", "frecuencia", "canales")


def _pista_desde_guardado(dato):
    """Convierte lo leído del archivo en una pista válida (o None si está dañado)."""
    if not isinstance(dato, dict) or not dato.get("ruta"):
        return None
    try:
        return {
            "ruta": str(dato["ruta"]),
            "titulo": str(dato.get("titulo") or titulo_desde_ruta(str(dato["ruta"]))),
            "artista": str(dato.get("artista") or ""),
            "album": str(dato.get("album") or ""),
            "genero": str(dato.get("genero") or ""),
            "duracion": float(dato.get("duracion") or 0),
            "pista": int(dato.get("pista") or 0),
            "anio": int(dato.get("anio") or 0),
            "bitrate": int(dato.get("bitrate") or 0),
            "frecuencia": int(dato.get("frecuencia") or 0),
            "canales": int(dato.get("canales") or 0),
        }
    except (TypeError, ValueError):
        return None


class ModuloLista(ttk.Frame):
    nombre = "lista"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._pistas = []
        self._indice = -1
        self._errores_seguidos = 0
        self._guardado = None
        self._cola_reproduccion = []
        self._acento = temas.colores(ctx.config.obtener("tema"))["lista_actual"]
        self._construir()
        self._cargar()
        bus = ctx.bus
        bus.suscribir("agregar_pistas", self.agregar)
        bus.suscribir("agregar_pistas_siguiente", self._agregar_a_continuacion)
        bus.suscribir("quitar_rutas_lista", self._quitar_por_rutas)
        bus.suscribir("arrastre_soltado", self._al_soltar_arrastre)
        bus.suscribir("pedir_reproducir", self._pedir_reproducir)
        bus.suscribir("pedir_siguiente", lambda: self._avanzar(auto=False))
        bus.suscribir("pedir_anterior", self._anterior)
        bus.suscribir("pista_terminada", self._al_terminar)
        bus.suscribir("pista_con_error", self._al_error)
        bus.suscribir("tema_cambiado", self._colorear)
        bus.suscribir("cerrando", self._al_cerrar)
        bus.suscribir("modo_cambiado", lambda: None)
        bus.suscribir("exportar_lista", self._exportar)
        self._colorear(ctx.config.obtener("tema"))

    def _construir(self):
        cfg = self.ctx.config
        tema = cfg.obtener("tema")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._barra = BarraTitulo(self, "LINAMP LISTA", tema)
        self._barra.grid(row=0, column=0, sticky="ew")
        marco = ttk.Frame(self)
        marco.grid(row=1, column=0, sticky="nsew")
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        self._arbol = ttk.Treeview(marco, columns=("titulo", "duracion"), show="", selectmode="extended")
        self._arbol.column("titulo", anchor="w", stretch=True, width=300)
        self._arbol.column("duracion", anchor="e", stretch=False, width=56)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self._arbol.yview)
        self._arbol.configure(yscrollcommand=barra.set)
        self._arbol.grid(row=0, column=0, sticky="nsew")
        barra.grid(row=0, column=1, sticky="ns")
        self._arbol.bind("<Double-1>", self._doble_clic)
        # Supr (y Supr del teclado numérico) quitan las canciones seleccionadas
        self._arbol.bind("<Delete>", self._tecla_suprimir)
        self._arbol.bind("<KP_Delete>", self._tecla_suprimir)
        self._arbol.bind("<Control-a>", self._seleccionar_todo)
        self._arbol.bind("<Control-A>", self._seleccionar_todo)
        self._arbol.bind("<Button-3>", self._menu_contextual)  # clic derecho
        self._arbol.bind("<Menu>", self._menu_contextual)
        self._arbol.bind("<Shift-F10>", self._menu_contextual)

        self.pie = ventanas_winamp.PanelPieLista()
        self._pie = LienzoSuperficie(self, self.pie.superficie, tema)
        self._pie.grid(row=2, column=0, sticky="ew")
        self.pie.anadir.comando = lambda: self._menu(self._menu_anadir(), self.pie.anadir)
        self.pie.quitar.comando = self._quitar
        self.pie.seleccion.comando = lambda: self._menu(self._menu_seleccion(), self.pie.seleccion)
        self.pie.mas.comando = lambda: self._menu(self._menu_mas(), self.pie.mas)
        self.pie.opciones.comando = lambda: self._menu(self._menu_opciones(), self.pie.opciones)

    # --- menús de la barra inferior ------------------------------------------------------------
    def _menu(self, menu, boton):
        menu.tk_popup(self._pie.winfo_rootx() + boton.x, self._pie.winfo_rooty() + boton.y)

    def _menu_anadir(self):
        bus = self.ctx.bus
        menu = tk.Menu(self, tearoff=False)
        for texto, tipo in (("Archivos…", "archivos"), ("Carpeta…", "carpeta"), ("Enlace o radio (URL)…", "url"),
                            ("Lista M3U / M3U8 / PLS…", "lista")):
            menu.add_command(label=texto, command=lambda t=tipo: bus.emitir("abrir_externo", t))
        menu.add_separator()
        menu.add_command(label="Recurso de red SMB…", command=lambda: bus.emitir("conectar_smb"))
        return menu

    def _seleccionar_todo(self, evento=None):
        self._arbol.selection_set(self._arbol.get_children())
        return "break"

    def _agregar_a_continuacion(self, pistas, al_final_cola=False):
        """Agrega pistas como siguientes: visibles en la lista y con prioridad en cola.

        al_final_cola=False -> 'Reproducir a continuación' (va justo después de la actual)
        al_final_cola=True  -> 'Agregar a la cola' (va al final de la cola existente)
        """
        if not pistas:
            return
        nuevas = list(pistas)
        if self._indice < 0 or not self._pistas:
            self.agregar(nuevas, reemplazar=False)
            return
        if al_final_cola:
            # al final de la cola ya existente
            pos_cola = len(self._cola_reproduccion)
            self._cola_reproduccion.extend(nuevas)
            pos = self._indice + 1 + pos_cola
        else:
            # justo después de la actual (adelanta a la cola existente)
            self._cola_reproduccion[0:0] = nuevas
            pos = self._indice + 1
        pos = max(self._indice + 1, min(pos, len(self._pistas)))
        self._pistas[pos:pos] = nuevas
        self._actualizar_titulo_cola()
        self._dibujar()

    def _actualizar_titulo_cola(self):
        try:
            n = len(self._cola_reproduccion)
            base = "LINAMP LISTA"
            self._barra.poner_titulo(base + (f"  [cola: {n}]" if n else ""))
        except Exception:
            pass

    def proximas_pistas(self, n=15):
        # Pistas próximas para prefetch (cola + siguientes de la lista).
        res = list(self._cola_reproduccion[:n])
        if len(res) >= n:
            return res[:n]
        i = self._indice + 1
        vistas = set()
        while len(res) < n and 0 <= i < len(self._pistas):
            if i in vistas:
                break
            vistas.add(i)
            res.append(self._pistas[i])
            i += 1
        return res[:n]

    def _vaciar_cola(self):
        self._cola_reproduccion = []
        self._actualizar_titulo_cola()

    def _ver_cola(self):
        dlg = tk.Toplevel(self)
        dlg.title("Cola de reproducción")
        dlg.geometry("700x360")
        dlg.transient(self.winfo_toplevel())
        cols = ("titulo", "artista")
        arbol = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="extended")
        arbol.heading("titulo", text="Título")
        arbol.heading("artista", text="Artista")
        arbol.column("titulo", width=380)
        arbol.column("artista", width=220)
        arbol.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(0, weight=1)
        sb = ttk.Scrollbar(dlg, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns", pady=8)

        def refrescar():
            arbol.delete(*arbol.get_children())
            for i, p in enumerate(self._cola_reproduccion):
                arbol.insert("", "end", iid=str(i), values=(p.get("titulo",""), p.get("artista","")))

        def quitar_sel():
            sel = sorted((int(i) for i in arbol.selection()), reverse=True)
            for i in sel:
                if 0 <= i < len(self._cola_reproduccion):
                    del self._cola_reproduccion[i]
            self._actualizar_titulo_cola()
            refrescar()

        def vaciar():
            self._vaciar_cola()
            refrescar()

        btns = ttk.Frame(dlg, padding=8)
        btns.grid(row=1, column=0, sticky="ew")
        ttk.Button(btns, text="Quitar seleccionados", command=quitar_sel).pack(side="left")
        ttk.Button(btns, text="Vaciar cola", command=vaciar).pack(side="left", padx=(6,0))
        ttk.Button(btns, text="Cerrar", command=dlg.destroy).pack(side="right")
        refrescar()

    # --- clic derecho ---------------------------------------------------------------------------
    def _seleccionadas(self):
        return [self._pistas[int(i)] for i in self._arbol.selection()]

    def _menu_contextual(self, evento):
        fila = self._arbol.identify_row(evento.y) if hasattr(evento, "y") else ""
        if fila and fila not in self._arbol.selection():
            self._arbol.selection_set(fila)
        if not self._arbol.selection():
            return "break"
        menu = self._crear_menu_contextual()
        try:
            menu.tk_popup(evento.x_root, evento.y_root)
        finally:
            menu.grab_release()
        return "break"

    def _crear_menu_contextual(self):
        pistas = self._seleccionadas()
        locales = [p for p in pistas if not es_url(p["ruta"])]
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Reproducir", command=self._reproducir_seleccion)
        menu.add_command(label="Agregar a la cola (siguiente)", command=self._encolar_seleccion)
        menu.add_command(label="Ver cola de reproducción…", command=self._ver_cola)
        menu.add_command(label="Quitar de la lista", command=self._quitar)
        menu.add_separator()
        menu.add_command(label="Propiedades…", command=self._propiedades)
        menu.add_command(label="Información…", command=self._mostrar_info_pista, state="normal" if len(pistas)==1 else "disabled")
        menu.add_command(label="Abrir carpeta contenedora", command=self._abrir_carpeta_contenedora,
                         state="normal" if locales else "disabled")
        menu.add_command(label="Copiar la ruta" if len(pistas) == 1 else "Copiar las rutas", command=self._copiar_rutas)
        menu.add_separator()
        menu.add_command(label="Agregar a favoritos", command=self._agregar_favoritos)
        menu.add_separator()
        menu.add_command(label="Seleccionar todo", command=self._seleccionar_todo)
        return menu

    def _reproducir_seleccion(self):
        seleccion = self._arbol.selection()
        if seleccion:
            self._reproducir(int(seleccion[0]), manual=True)

    def _encolar_seleccion(self):
        pistas = self._seleccionadas()
        if pistas:
            # "Agregar a la cola (siguiente)" = al final de la cola existente
            self._agregar_a_continuacion(pistas, al_final_cola=True)

    def _propiedades(self):
        pistas = self._seleccionadas()
        if pistas:
            dialogos.mostrar_propiedades(self, pistas)

    def _mostrar_info_pista(self):
        pistas = self._seleccionadas()
        if not pistas:
            return
        from modulos.info_pista import VentanaInfoPista
        VentanaInfoPista(self.ctx.raiz, self.ctx, pistas[0])

    def _abrir_carpeta_contenedora(self):
        for p in self._seleccionadas():
            if not es_url(p["ruta"]):
                self._abrir_carpeta(os.path.dirname(p["ruta"]))
                return

    def _abrir_carpeta(self, carpeta):
        try:
            subprocess.Popen(["xdg-open", carpeta], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except OSError:
            log.warning("No se pudo abrir la carpeta %s (¿está instalado xdg-open?)", carpeta)

    def _copiar_rutas(self):
        self._copiar("\n".join(p["ruta"] for p in self._seleccionadas()))

    def _agregar_favoritos(self):
        pistas = self._seleccionadas()
        if not pistas:
            return
        favs = list(self.ctx.config.obtener("favoritos") or [])
        rutas = {p.get("ruta") for p in favs if isinstance(p, dict)}
        for p in pistas:
            ruta = p.get("ruta")
            if not ruta or ruta in rutas:
                continue
            favs.append({"ruta": ruta, "titulo": p.get("titulo") or ruta, "artista": p.get("artista",""), "album": p.get("album",""), "duracion": p.get("duracion",0) or 0})
            rutas.add(ruta)
        self.ctx.config.establecer("favoritos", favs)

    def _copiar(self, texto):
        self.clipboard_clear()
        self.clipboard_append(texto)

    def _menu_seleccion(self):
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Seleccionar todo", command=self._seleccionar_todo)
        menu.add_command(label="Quitar la selección", command=lambda: self._arbol.selection_set(()))
        menu.add_command(label="Invertir la selección", command=self._invertir_seleccion)
        return menu

    def _invertir_seleccion(self):
        actual = set(self._arbol.selection())
        self._arbol.selection_set(tuple(i for i in self._arbol.get_children() if i not in actual))

    def _menu_mas(self):
        menu = tk.Menu(self, tearoff=False)
        n_cola = len(getattr(self, "_cola_reproduccion", []) or [])
        menu.add_command(label=f"Ver cola de reproducción… ({n_cola})", command=self._ver_cola)
        menu.add_command(label="Vaciar cola", command=self._vaciar_cola)
        menu.add_separator()
        menu.add_command(label="Vaciar la lista", command=self._vaciar)
        menu.add_command(label="Guardar la lista como M3U8…", command=lambda: self.ctx.bus.emitir("abrir_externo", "guardar"))
        return menu

    def _menu_opciones(self):
        cfg = self.ctx.config
        menu = tk.Menu(self, tearoff=False)
        aleatorio = tk.BooleanVar(value=self._aleatorio_activo())
        menu.add_checkbutton(label="Aleatorio", variable=aleatorio, command=lambda: self._poner_modo("aleatorio", aleatorio.get()))
        menu.add_separator()
        repetir = tk.StringVar(value=self._modo_repetir())
        for texto, valor in (("No repetir", "no"), ("Repetir la lista", "lista"), ("Repetir la canción", "pista")):
            menu.add_radiobutton(label=texto, value=valor, variable=repetir,
                                 command=lambda v=valor: self._poner_modo("repetir", v))
        return menu

    def _poner_modo(self, clave, valor):
        self.ctx.config.establecer(clave, valor)
        self.ctx.bus.emitir("modo_cambiado")
    def _colorear(self, nombre):
        c = temas.colores(nombre)
        self._acento = c["lista_actual"]
        self._arbol.tag_configure("actual", foreground=c["lista_actual"])
        self._barra.poner_tema(nombre)
        self._pie.poner_tema(nombre)
    def _modo_repetir(self):
        modo = self.ctx.config.obtener("repetir")
        return modo if modo in ("no", "lista", "pista") else "no"

    def _aleatorio_activo(self):
        return bool(self.ctx.config.obtener("aleatorio"))
    # --- guardado entre sesiones ------------------------------------------------------
    def _cargar(self):
        if not os.path.exists(rutas.RUTA_LISTA):
            plantilla = os.path.join(os.path.dirname(os.path.dirname(__file__)), "pruebas", "lista.json")
            if os.path.isfile(plantilla):
                try:
                    os.makedirs(os.path.dirname(rutas.RUTA_LISTA), exist_ok=True)
                    shutil.copyfile(plantilla, rutas.RUTA_LISTA)
                except OSError:
                    pass
        datos = almacen.cargar_json(rutas.RUTA_LISTA, {})
        if isinstance(datos, dict):
            guardadas = (_pista_desde_guardado(d) for d in datos.get("pistas", []))
            self._pistas = [p for p in guardadas if p]
            indice = datos.get("indice", -1)
            self._indice = indice if isinstance(indice, int) and 0 <= indice < len(self._pistas) else -1
        self._dibujar(guardar=False)
        if self._pistas:
            log.info("Lista de reproducción recuperada: %d pistas", len(self._pistas))

    def _guardar_diferido(self):
        # Se agrupan varios cambios seguidos en una sola escritura.
        if self._guardado is not None:
            self.after_cancel(self._guardado)
        self._guardado = self.after(500, self._guardar_ahora)

    def _guardar_ahora(self):
        self._guardado = None
        almacen.guardar_json(rutas.RUTA_LISTA, {
            "version": 1,
            "indice": self._indice,
            "pistas": [{k: p.get(k, "") for k in CAMPOS_GUARDADOS} for p in self._pistas],
        })

    def _al_cerrar(self):
        if self._guardado is not None:
            self.after_cancel(self._guardado)
        self._guardar_ahora()

    # --- dibujo ----------------------------------------------------------------------------
    def _dibujar(self, guardar=True):
        hijos = self._arbol.get_children()
        if hijos:
            self._arbol.delete(*hijos)
        for i, p in enumerate(self._pistas):
            nombre = "%s - %s" % (p["artista"], p["titulo"]) if p.get("artista") else p["titulo"]
            self._arbol.insert("", "end", iid=str(i),
                               tags=("actual",) if i == self._indice else (),
                               values=("%d. %s" % (i + 1, nombre), duracion_texto(p)))
        if 0 <= self._indice < len(self._pistas):
            self._arbol.see(str(self._indice))
        if guardar:
            self._guardar_diferido()
    # --- agregar (botones y arrastre) --------------------------------------------------------
    def agregar(self, pistas, iniciar=False, posicion=None):
        """Añade pistas al final, o antes de 'posicion' si se indica."""
        if not pistas:
            return
        if posicion is None or not 0 <= posicion <= len(self._pistas):
            posicion = len(self._pistas)
        self._pistas[posicion:posicion] = list(pistas)
        if self._indice >= posicion:
            self._indice += len(pistas)  # la pista que suena se desplazó
        self._dibujar()
        if iniciar:
            self._reproducir(posicion, manual=True)

    def _al_soltar_arrastre(self, pistas, x_root, y_root):
        """Se soltaron canciones arrastradas desde la biblioteca; ¿cayeron sobre esta lista?"""
        x0, y0 = self.winfo_rootx(), self.winfo_rooty()
        if not (x0 <= x_root < x0 + self.winfo_width() and y0 <= y_root < y0 + self.winfo_height()):
            return
        posicion = None
        ax, ay = self._arbol.winfo_rootx(), self._arbol.winfo_rooty()
        if ax <= x_root < ax + self._arbol.winfo_width() and ay <= y_root < ay + self._arbol.winfo_height():
            fila = self._arbol.identify_row(y_root - ay)
            if fila:
                posicion = int(fila)  # se inserta antes de la fila sobre la que se soltó
        self.agregar(pistas, False, posicion)

    # --- reproducción ----------------------------------------------------------------------------
    def _reproducir(self, indice, manual):
        if not 0 <= indice < len(self._pistas):
            return
        if manual:
            self._errores_seguidos = 0
        try:
            crossfade = float(self.ctx.config.obtener("crossfade_seg") or 0)
        except Exception:
            crossfade = 0
        if manual and crossfade > 0 and self.ctx.motor.estado() == "reproduciendo" and self._indice != indice:
            self._crossfade_out_y_reproducir(indice, manual, crossfade)
            return
        self._reproducir_ahora(indice, manual)

    def _crossfade_out_y_reproducir(self, indice, manual, seg):
        # Fade-out simple antes de cambiar de pista manualmente.
        base = int(self.ctx.config.obtener("volumen") or 100)
        try:
            base = int(self.ctx.motor._player.audio_get_volume() or base)
        except Exception:
            pass
        pasos = max(4, int(seg * 8))
        intervalo = max(30, int((seg * 1000) / pasos))
        estado = {"i": 0}
        def paso():
            estado["i"] += 1
            v = int(round(base * (1 - (estado["i"] / pasos))))
            if estado["i"] >= pasos:
                try:
                    self.ctx.motor.volumen(0)
                except Exception:
                    pass
                self._reproducir_ahora(indice, manual)
                return
            try:
                self.ctx.motor.volumen(max(0, min(100, v)))
            except Exception:
                pass
            self.after(intervalo, paso)
        paso()

    def _reproducir_ahora(self, indice, manual):
        if not 0 <= indice < len(self._pistas):
            return
        pista = self._pistas[indice]
        self._indice = indice
        self._dibujar()
        ruta_repro = pista["ruta"]
        if es_url(ruta_repro):
            local = svc_descargas.ruta_local(ruta_repro)
            if local:
                ruta_repro = local
        if not es_url(ruta_repro) and not os.path.isfile(ruta_repro):
            log.warning("El archivo ya no existe: %s", ruta_repro)
            self._al_error()
            return
        try:
            self.ctx.motor.cargar_y_reproducir(ruta_repro)
        except Exception:
            log.exception("No se pudo iniciar la reproducción de %s", ruta_repro)
            self._al_error()
            return
        # mantener la ruta original en la pista emitida (para progreso/favoritos)
        self.ctx.bus.emitir("pista_iniciada", pista)

    def _doble_clic(self, evento):
        fila = self._arbol.identify_row(evento.y)
        if fila:
            self._reproducir(int(fila), manual=True)

    def _pedir_reproducir(self):
        if not self._pistas:
            return
        seleccion = self._arbol.selection()
        if seleccion:
            indice = int(seleccion[0])
        else:
            indice = self._indice if self._indice >= 0 else 0
        self._reproducir(indice, manual=True)

    def _al_terminar(self):
        if getattr(self.ctx, "sleep_fin_pista", False):
            self.ctx.sleep_fin_pista = False
            return
        self._errores_seguidos = 0
        self._avanzar(auto=True)

    def _al_error(self):
        self._errores_seguidos += 1
        if self._errores_seguidos >= MAX_ERRORES_SEGUIDOS:
            log.error("Demasiados errores seguidos; se detiene la reproducción")
            self._errores_seguidos = 0
            self._detener_todo()
            return
        self._avanzar(auto=True, ignorar_repetir_pista=True)

    def _detener_todo(self):
        self.ctx.motor.detener()
        self.ctx.bus.emitir("pista_detenida")

    def _avanzar(self, auto, ignorar_repetir_pista=False):
        # Repetir pista tiene prioridad en avance automático
        if (auto and not ignorar_repetir_pista and self._indice >= 0
                and self._modo_repetir() == "pista" and self._pistas):
            self._reproducir(self._indice, manual=False)
            return
        # Cola separada (prioridad sobre el orden normal)
        if self._cola_reproduccion:
            siguiente = self._cola_reproduccion.pop(0)
            self._actualizar_titulo_cola()
            pos = (self._indice + 1) if self._indice >= 0 else len(self._pistas)
            # si ya está visible en esa posición (insertado por "a continuación"), no duplicar
            if 0 <= pos < len(self._pistas) and self._pistas[pos] is siguiente:
                self._dibujar()
                self._reproducir(pos, manual=not auto)
                return
            # si está en otra posición cercana, quitar duplicado visual y reproducir desde pos
            for i in range(pos, min(len(self._pistas), pos + len(self._cola_reproduccion) + 5)):
                if self._pistas[i] is siguiente:
                    self._pistas.pop(i)
                    break
            self._pistas.insert(pos, siguiente)
            if self._indice >= pos:
                self._indice += 1
            self._dibujar()
            self._reproducir(pos, manual=not auto)
            return
        total = len(self._pistas)
        if total == 0:
            return
        if self._aleatorio_activo() and total > 1:
            destino = random.choice([i for i in range(total) if i != self._indice])
        else:
            destino = self._indice + 1
            if destino >= total:
                if self._modo_repetir() == "lista":
                    destino = 0
                else:
                    if auto:
                        self._detener_todo()
                    return
        self._reproducir(destino, manual=not auto)

    def _anterior(self):
        if not self._pistas:
            return
        if self._indice < 0:
            self._reproducir(0, manual=True)
        elif self.ctx.motor.tiempo_ms() > 3000:
            self.ctx.motor.buscar(0.0)
        else:
            self._reproducir(max(0, self._indice - 1), manual=True)

    def _exportar(self, ruta):
        """Guarda la lista actual como M3U/M3U8/XSPF."""
        try:
            if str(ruta).lower().endswith(".xspf"):
                listas_reproduccion.escribir_xspf(ruta, self._pistas)
            else:
                listas_reproduccion.escribir_m3u8(ruta, self._pistas)
            log.info("Lista guardada en %s (%d pistas)", ruta, len(self._pistas))
        except Exception:
            log.exception("No se pudo guardar la lista en %s", ruta)

    # --- quitar ------------------------------------------------------------------------------------
    def _tecla_suprimir(self, evento=None):
        self._quitar()
        return "break"

    def _mover_a_continuacion(self):
        seleccion = [int(i) for i in self._arbol.selection()]
        if not seleccion:
            return
        seleccion_set = set(seleccion)
        actual = self._pistas[self._indice] if 0 <= self._indice < len(self._pistas) else None
        # no mover la que está sonando; no tiene sentido
        mover = [self._pistas[i] for i in seleccion if i != self._indice]
        if not mover:
            return
        restantes = [p for i, p in enumerate(self._pistas) if i not in seleccion_set or i == self._indice]
        # recalcular índice de la actual
        nuevo_indice = -1
        for i, p in enumerate(restantes):
            if p is actual:
                nuevo_indice = i
                break
        pos = (nuevo_indice + 1) if nuevo_indice >= 0 else len(restantes)
        restantes[pos:pos] = mover
        # recalcular índice final
        self._pistas = restantes
        self._indice = -1
        for i, p in enumerate(self._pistas):
            if p is actual:
                self._indice = i
                break
        self._dibujar()

    def _quitar_por_rutas(self, rutas):
        rutas = {r for r in (rutas or []) if r}
        if not rutas:
            return
        actual = self._pistas[self._indice] if 0 <= self._indice < len(self._pistas) else None
        self._pistas = [p for p in self._pistas if p.get("ruta") not in rutas]
        self._cola_reproduccion = [p for p in self._cola_reproduccion if p.get("ruta") not in rutas]
        self._indice = -1
        for i, p in enumerate(self._pistas):
            if p is actual:
                self._indice = i
        if actual is not None and self._indice == -1:
            self.ctx.motor.detener()
            self.ctx.bus.emitir("pista_detenida")
        self._actualizar_titulo_cola()
        self._dibujar()

    def _quitar(self):
        quitar = set(int(i) for i in self._arbol.selection())
        if not quitar:
            return
        actual = self._pistas[self._indice] if 0 <= self._indice < len(self._pistas) else None
        self._pistas = [p for i, p in enumerate(self._pistas) if i not in quitar]
        self._indice = -1
        for i, p in enumerate(self._pistas):
            if p is actual:
                self._indice = i
        if actual is not None and self._indice == -1:
            self.ctx.motor.detener()
            self.ctx.bus.emitir("pista_detenida")
        self._dibujar()

    def _vaciar(self):
        if not self._pistas:
            return
        self._pistas = []
        self._indice = -1
        self.ctx.motor.detener()
        self.ctx.bus.emitir("pista_detenida")
        self._dibujar()
