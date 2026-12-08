"""Módulo 3 - Biblioteca (ventana «Biblioteca» al estilo Winamp).

A la izquierda, las categorías (Audio, Agregado recientemente, Carpetas, Géneros). A la derecha,
la búsqueda, los paneles Artista y Álbum (o el árbol de carpetas) y la lista de canciones, con el
resumen «N elementos [duración] [tamaño]» abajo. Un clic en el encabezado de una columna ordena por
ella. Se pueden arrastrar canciones a la lista de reproducción. La vista, la carpeta y el orden
elegidos se recuerdan entre sesiones.
"""
import os
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import ttk

from interfaz import dialogos
from interfaz.widgets_tk import BarraTitulo
from nucleo import registro_errores
from nucleo.utilidades import formato_segundos, es_url
from servicios import escaneo_biblioteca, etiquetas, listas_reproduccion as svc_listas
from servicios.base_datos import SIN_DATO
from servicios import progreso as svc_progreso
from servicios import descargas_podcast as svc_descargas
import json as _json

def _radios_por_defecto():
    ruta = os.path.join(os.path.dirname(os.path.dirname(__file__)), "pruebas", "radios.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = _json.load(f)
        if isinstance(datos, list):
            return [str(u) for u in datos if isinstance(u, str) and u.strip()]
    except Exception:
        pass
    return []

log = registro_errores.obtener("biblioteca")

# (clave, nombre que se ve)
CATEGORIAS = (("recientes", "Agregado recientemente"), ("carpetas", "Carpetas"), ("radios", "Radio online"), ("podcasts", "Podcasts"), ("favoritos", "Favoritos"), ("dispositivos", "Dispositivos"))
LISTAS_INTELIGENTES_AUTO = [
    {"nombre": "★ Agregadas esta semana", "tipo": "auto_semana"},
    {"nombre": "★ Agregadas este mes", "tipo": "auto_mes"},
    {"nombre": "★ Nunca escuchadas", "tipo": "auto_no_escuchadas"},
    {"nombre": "★ Escuchadas recientemente", "tipo": "auto_historial"},
]
CLAVES_CATEGORIAS = tuple(c[0] for c in CATEGORIAS)
LIMITE_FILAS = 20000
# (clave, título del encabezado, ancho, alineación): el orden de Winamp
COLUMNAS = (("artista", "Artista", 130, "w"), ("album", "Álbum", 130, "w"), ("pista", "Nº", 40, "e"),
            ("titulo", "Título", 200, "w"), ("anio", "Año", 46, "e"), ("duracion", "Duración", 64, "e"))
CLAVES_COLUMNAS = tuple(c[0] for c in COLUMNAS)


def texto_dato(valor, vacio="(sin datos)"):
    return vacio if valor in ("", None, SIN_DATO) else valor


def tamano_texto(octetos):
    """54,83 MB"""
    return ("%.2f MB" % (octetos / 1048576.0)).replace(".", ",")


def _puntos_montaje():
    usuario = os.environ.get("USER") or os.path.basename(os.path.expanduser("~"))
    home = os.path.expanduser("~")
    vistos = set()
    puntos = []

    def agregar(nombre, ruta):
        try:
            real = os.path.realpath(ruta)
        except OSError:
            real = ruta
        if not os.path.isdir(ruta) or real in vistos:
            return
        vistos.add(real)
        puntos.append((nombre, ruta))

    # Accesos útiles
    agregar("Carpeta personal", home)
    agregar("Sistema de archivos", "/")

    # Dispositivos montados
    candidatos = [
        os.path.join("/run/media", usuario),
        os.path.join("/media", usuario),
        "/media",
        "/mnt",
    ]
    for base in candidatos:
        if not os.path.isdir(base):
            continue
        try:
            with os.scandir(base) as it:
                entradas = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            continue
        for e in entradas:
            try:
                if not e.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            agregar(e.name, e.path)
    return puntos


def _listar_carpeta_fs(carpeta, recursivo=True, texto="", profundidad_max=None):
    """Lista archivos de audio de una carpeta del sistema (sin tocar la biblioteca)."""
    if not carpeta or not os.path.isdir(carpeta):
        return []
    texto = (texto or "").strip().lower()
    filas = []
    try:
        if recursivo:
            caminador = os.walk(carpeta)
        else:
            try:
                nombres = sorted(os.listdir(carpeta), key=str.lower)
            except OSError:
                nombres = []
            caminador = [(carpeta, [], nombres)]
        base = os.path.normpath(carpeta)
        for raiz, dirs, archivos in caminador:
            dirs[:] = [d for d in sorted(dirs, key=str.lower) if not d.startswith(".")]
            if recursivo and profundidad_max is not None:
                rel = os.path.relpath(raiz, base)
                profundidad = 0 if rel == "." else len(rel.split(os.sep))
                if profundidad >= profundidad_max:
                    dirs[:] = []
            for nombre in sorted(archivos, key=str.lower):
                if nombre.startswith("."):
                    continue
                if not nombre.lower().endswith(etiquetas.EXTENSIONES):
                    continue
                ruta = os.path.join(raiz, nombre)
                titulo = os.path.splitext(nombre)[0]
                fila = {
                    "ruta": ruta,
                    "titulo": titulo,
                    "artista": "",
                    "album": "",
                    "genero": "",
                    "duracion": 0.0,
                    "pista": 0,
                    "anio": 0,
                    "bitrate": 0,
                    "frecuencia": 0,
                    "canales": 0,
                    "tamano": 0,
                }
                if texto:
                    hay = texto in titulo.lower() or texto in nombre.lower() or texto in ruta.lower()
                    if not hay:
                        continue
                try:
                    fila["tamano"] = os.path.getsize(ruta)
                except OSError:
                    pass
                filas.append(fila)
                if len(filas) >= LIMITE_FILAS:
                    return filas
    except Exception:
        log.exception("No se pudo explorar la carpeta %s", carpeta)
    return filas


class ModuloBiblioteca(ttk.Frame):
    nombre = "biblioteca"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._filas = []
        self._cola = queue.Queue()
        self._hilo = None
        self._pendiente = False
        self._progreso = None
        self._temporizador = None
        self._carpeta_sel = ctx.config.obtener("biblioteca_carpeta") or None
        self._iid_carpeta = {}
        self._arrastre = None
        self._poblando = False
        self._categoria = "todo"
        self._filtro_izq = None  # artista (o género) elegido en el panel izquierdo
        self._filtro_album = None
        self._izq, self._albumes = [], []
        self._segundos = 0.0
        self._llenado_id = 0
        orden = ctx.config.obtener("orden_columna")
        self._orden = orden if orden in CLAVES_COLUMNAS else None
        self._asc = bool(ctx.config.obtener("orden_ascendente"))
        self._construir()
        self._actualizar_encabezados()
        self._restaurar_vista()
        ctx.bus.suscribir("carpeta_cambiada", self.iniciar_escaneo)
        ctx.bus.suscribir("tema_cambiado", self._barra.poner_tema)
        self._elegir_categoria(self._categoria, guardar=False)
        self.after(400, self.iniciar_escaneo)
        self.after(1000, self._vigilar)
        self._revisar_cola()

    # --- construcción -------------------------------------------------------------------
    def _construir(self):
        cfg = self.ctx.config
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._barra = BarraTitulo(self, "LINAMP BIBLIOTECA", cfg.obtener("tema"))
        self._barra.grid(row=0, column=0, sticky="ew")
        cuerpo = ttk.Frame(self)
        cuerpo.grid(row=1, column=0, sticky="nsew")
        cuerpo.columnconfigure(1, weight=1)
        cuerpo.rowconfigure(0, weight=1)

        # categorías (árbol de la izquierda)
        izquierda = ttk.Frame(cuerpo)
        izquierda.grid(row=0, column=0, sticky="ns", padx=(4, 0), pady=4)
        izquierda.rowconfigure(0, weight=1)
        self._arbol_cat = ttk.Treeview(izquierda, show="tree", selectmode="browse", height=8)
        self._arbol_cat.column("#0", width=150, stretch=True)
        self._arbol_cat.insert("", "end", iid="local", text="Biblioteca local", open=True)
        for clave, nombre in CATEGORIAS:
            self._arbol_cat.insert("local", "end", iid=clave, text=nombre)
        self._arbol_cat.grid(row=0, column=0, sticky="ns")
        self._arbol_cat.bind("<<TreeviewSelect>>", self._al_elegir_categoria)

        derecha = ttk.Frame(cuerpo)
        derecha.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        derecha.columnconfigure(0, weight=1)
        derecha.rowconfigure(2, weight=1)
        buscar = ttk.Frame(derecha)
        buscar.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        buscar.columnconfigure(1, weight=1)
        ttk.Label(buscar, text="Buscar:").grid(row=0, column=0, padx=(0, 6))
        self._texto = tk.StringVar()
        entrada = ttk.Entry(buscar, textvariable=self._texto)
        entrada.grid(row=0, column=1, sticky="ew")
        entrada.bind("<KeyRelease>", self._buscar_diferido)
        ttk.Button(buscar, text="Limpiar búsqueda", command=self._limpiar_busqueda).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(buscar, text="Duplicados…", command=self._mostrar_duplicados).grid(row=0, column=3, padx=(6, 0))

        filtros = ttk.Frame(derecha)
        filtros.grid(row=1, column=0, sticky="ew", pady=(0, 3))
        filtros.columnconfigure(1, weight=1)
        ttk.Label(filtros, text="Lista inteligente:").grid(row=0, column=0, padx=(0,6))
        self._filtro_nombre = tk.StringVar()
        self._combo_filtros = ttk.Combobox(filtros, textvariable=self._filtro_nombre, state="readonly")
        self._combo_filtros.grid(row=0, column=1, sticky="ew")
        self._combo_filtros.bind("<<ComboboxSelected>>", lambda e: self._aplicar_lista_inteligente())
        ttk.Button(filtros, text="Guardar…", command=self._guardar_lista_inteligente).grid(row=0, column=2, padx=(6,0))
        ttk.Button(filtros, text="Borrar", command=self._borrar_lista_inteligente).grid(row=0, column=3, padx=(4,0))
        self._cargar_listas_inteligentes()

        self._marco_radios = ttk.Frame(derecha)
        self._marco_radios.columnconfigure(2, weight=1)
        ttk.Button(self._marco_radios, text="Agregar lista M3U…", command=self._agregar_fuente_radio).grid(row=0, column=0, padx=(0,4))
        ttk.Button(self._marco_radios, text="Quitar", command=self._quitar_fuente_radio).grid(row=0, column=1)
        self._fuente_radio = tk.StringVar()
        self._combo_radios = ttk.Combobox(self._marco_radios, textvariable=self._fuente_radio, state="readonly")
        self._combo_radios.grid(row=0, column=2, sticky="ew", padx=4)
        self._combo_radios.bind("<<ComboboxSelected>>", lambda e: self._cargar_fuente_radio())
        ttk.Button(self._marco_radios, text="Recargar", command=self._cargar_fuente_radio).grid(row=0, column=3)
        ttk.Button(self._marco_radios, text="Exportar M3U…", command=self._exportar_radios_m3u).grid(row=0, column=4, padx=(4,0))
        self._radios = []

        self._marco_podcasts = ttk.Frame(derecha)
        self._marco_podcasts.columnconfigure(3, weight=1)
        ttk.Button(self._marco_podcasts, text="Buscar podcast…", command=self._buscar_podcast).grid(row=0, column=0, padx=(0,4))
        ttk.Button(self._marco_podcasts, text="Agregar RSS…", command=self._agregar_fuente_podcast).grid(row=0, column=1, padx=(0,4))
        ttk.Button(self._marco_podcasts, text="Quitar", command=self._quitar_fuente_podcast).grid(row=0, column=2)
        self._fuente_podcast = tk.StringVar()
        self._combo_podcasts = ttk.Combobox(self._marco_podcasts, textvariable=self._fuente_podcast, state="readonly")
        self._combo_podcasts.grid(row=0, column=3, sticky="ew", padx=4)
        self._combo_podcasts.bind("<<ComboboxSelected>>", lambda e: self._cargar_fuente_podcast())
        ttk.Button(self._marco_podcasts, text="Recargar", command=self._cargar_fuente_podcast).grid(row=0, column=4)
        ttk.Button(self._marco_podcasts, text="Importar OPML…", command=self._importar_podcasts_opml).grid(row=0, column=5, padx=(4,0))
        ttk.Button(self._marco_podcasts, text="Exportar OPML…", command=self._exportar_podcasts_opml).grid(row=0, column=6, padx=(4,0))
        orden_guardado = self.ctx.config.obtener("podcast_orden") or "nuevos"
        valor_orden = "Más viejos primero" if orden_guardado == "viejos" else "Más nuevos primero"
        self._orden_podcast = tk.StringVar(value=valor_orden)
        cb = ttk.Combobox(self._marco_podcasts, textvariable=self._orden_podcast, state="readonly",
                          values=("Más nuevos primero", "Más viejos primero"), width=18)
        cb.grid(row=0, column=7, padx=(4,0))
        cb.set(valor_orden)
        cb.bind("<<ComboboxSelected>>", lambda e: self._cambiar_orden_podcast())
        self._podcasts = []

        # arriba: paneles Artista / Álbum, o el árbol de carpetas; abajo: las canciones
        division = ttk.PanedWindow(derecha, orient="vertical")
        division.grid(row=2, column=0, sticky="nsew")
        self._superior = ttk.Frame(division)
        self._superior.columnconfigure(0, weight=1)
        self._superior.rowconfigure(0, weight=1)
        division.add(self._superior, weight=1)
        self._marco_paneles = ttk.PanedWindow(self._superior, orient="horizontal")
        self._marco_paneles.grid(row=0, column=0, sticky="nsew")
        self._arbol_izq = self._crear_panel(("nombre", "albumes", "pistas"), (("Artista", 150, "w"), ("Álb.", 40, "e"), ("Pistas", 46, "e")))
        self._arbol_alb = self._crear_panel(("nombre", "anio", "pistas"), (("Álbum", 150, "w"), ("Año", 44, "e"), ("Pistas", 46, "e")))
        self._arbol_izq.bind("<<TreeviewSelect>>", self._al_elegir_izquierda)
        self._arbol_alb.bind("<<TreeviewSelect>>", self._al_elegir_album)

        self._marco_carpetas = ttk.Frame(self._superior)
        self._marco_carpetas.columnconfigure(0, weight=1)
        self._marco_carpetas.rowconfigure(0, weight=1)
        self._arbol_carp = ttk.Treeview(self._marco_carpetas, show="tree", selectmode="browse")
        barra_c = ttk.Scrollbar(self._marco_carpetas, orient="vertical", command=self._arbol_carp.yview)
        self._arbol_carp.configure(yscrollcommand=barra_c.set)
        self._arbol_carp.grid(row=0, column=0, sticky="nsew")
        barra_c.grid(row=0, column=1, sticky="ns")
        self._arbol_carp.bind("<<TreeviewSelect>>", self._al_elegir_carpeta)
        self._arbol_carp.bind("<<TreeviewOpen>>", self._al_expandir_carpeta)
        self._subcarpetas = tk.BooleanVar(value=True)
        self._chk_subcarpetas = ttk.Checkbutton(self._marco_carpetas, text="Incluir subcarpetas", variable=self._subcarpetas,
                        command=self._cambio_subcarpetas)
        self._chk_subcarpetas.grid(row=1, column=0, columnspan=2, sticky="w")

        marco_pistas = ttk.Frame(division)
        marco_pistas.columnconfigure(0, weight=1)
        marco_pistas.rowconfigure(0, weight=1)
        division.add(marco_pistas, weight=2)
        self._arbol = ttk.Treeview(marco_pistas, columns=CLAVES_COLUMNAS, show="headings", selectmode="extended")
        for clave, texto, ancho, ancla in COLUMNAS:
            self._arbol.heading(clave, text=texto, command=lambda c=clave: self._ordenar_por(c))
            self._arbol.column(clave, width=ancho, anchor=ancla, stretch=clave in ("artista", "album", "titulo"))
        barra_v = ttk.Scrollbar(marco_pistas, orient="vertical", command=self._arbol.yview)
        self._arbol.configure(yscrollcommand=barra_v.set)
        self._arbol.grid(row=0, column=0, sticky="nsew")
        barra_v.grid(row=0, column=1, sticky="ns")
        self._arbol.bind("<Double-1>", self._doble_clic)
        self._arbol.bind("<ButtonPress-1>", self._pulsar)
        self._arbol.bind("<B1-Motion>", self._arrastrar)
        self._arbol.bind("<ButtonRelease-1>", self._soltar)
        self._arbol.bind("<Control-a>", self._seleccionar_todo)
        self._arbol.bind("<Control-A>", self._seleccionar_todo)
        self._arbol.bind("<Button-3>", self._menu_contextual)  # clic derecho
        self._arbol.bind("<Menu>", self._menu_contextual)  # tecla de menú
        self._arbol.bind("<Shift-F10>", self._menu_contextual)

        pie = ttk.Frame(self)
        pie.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 4))
        ttk.Button(pie, text="Reproducir", command=lambda: self._enviar(True)).pack(side="left")
        opciones = ttk.Menubutton(pie, text="▾", width=2)
        menu = tk.Menu(opciones, tearoff=False)
        menu.add_command(label="Agregar a la lista", command=lambda: self._enviar(False))
        menu.add_separator()
        menu.add_command(label="Reescanear la biblioteca", command=self.iniciar_escaneo)
        menu.add_command(label="Releer las etiquetas de todo", command=self.releer_etiquetas)
        opciones.configure(menu=menu)
        opciones.pack(side="left", padx=(2, 10))
        self._estado = tk.StringVar()
        ttk.Label(pie, textvariable=self._estado, style="Estado.TLabel").pack(side="left")

    def _crear_panel(self, columnas, encabezados):
        marco = ttk.Frame(self._marco_paneles)
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        arbol = ttk.Treeview(marco, columns=columnas, show="headings", selectmode="browse")
        for clave, (texto, ancho, ancla) in zip(columnas, encabezados):
            arbol.heading(clave, text=texto)
            arbol.column(clave, width=ancho, anchor=ancla, stretch=clave == "nombre")
        barra = ttk.Scrollbar(marco, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=barra.set)
        arbol.grid(row=0, column=0, sticky="nsew")
        barra.grid(row=0, column=1, sticky="ns")
        self._marco_paneles.add(marco, weight=1)
        return arbol

    # --- recordar la vista entre sesiones ---------------------------------------------------
    def _restaurar_vista(self):
        cfg = self.ctx.config
        guardada = cfg.obtener("biblioteca_vista")
        if guardada in ("todo", "genero"):
            guardada = "carpetas"
        self._categoria = guardada if guardada in CLAVES_CATEGORIAS else "carpetas"
        self._subcarpetas.set(bool(cfg.obtener("biblioteca_subcarpetas")))

    def _guardar_vista(self):
        self.ctx.config.establecer_varios({
            "biblioteca_vista": self._categoria,
            "biblioteca_carpeta": self._carpeta_sel or "",
            "biblioteca_subcarpetas": bool(self._subcarpetas.get()),
        })

    def _vista_actual(self):
        return self._categoria

    def _limpiar_busqueda(self):
        self._texto.set("")
        self.refrescar()

    # --- categorías -----------------------------------------------------------------------------
    def _al_elegir_categoria(self, evento=None):
        if self._poblando:
            return
        seleccion = self._arbol_cat.selection()
        if seleccion and seleccion[0] in CLAVES_CATEGORIAS and seleccion[0] != self._categoria:
            self._elegir_categoria(seleccion[0])

    def _elegir_categoria(self, clave, guardar=True):
        self._categoria = clave
        self._filtro_izq = self._filtro_album = None
        self._poblando = True
        try:
            self._arbol_cat.selection_set(clave)
        finally:
            self._poblando = False
        es_radio = clave == "radios"
        es_podcast = clave == "podcasts"
        es_carpetas = clave == "carpetas"
        es_dispositivos = clave == "dispositivos"
        es_favoritos = clave == "favoritos"
        self._mostrar_carpetas(es_carpetas or es_dispositivos or es_radio or es_podcast)
        self._mostrar_paneles(clave in ("todo", "genero"))
        self._mostrar_radios(es_radio)
        self._mostrar_podcasts(es_podcast)
        try:
            if es_radio or es_podcast:
                self._chk_subcarpetas.grid_remove()
            else:
                self._chk_subcarpetas.grid()
        except Exception:
            pass
        if es_carpetas:
            self._poblar_carpetas()
        if es_dispositivos:
            self._poblar_dispositivos()
        if es_radio:
            self._poblar_fuentes_radios()
        if es_podcast:
            self._poblar_fuentes_podcasts()
        if es_favoritos:
            pass
        if guardar:
            self._guardar_vista()
        self.refrescar()

    def _mostrar_carpetas(self, mostrar):
        if mostrar:
            self._marco_carpetas.grid(row=0, column=0, sticky="nsew")
        else:
            self._marco_carpetas.grid_remove()

    def _mostrar_paneles(self, mostrar):
        if mostrar:
            self._marco_paneles.grid(row=0, column=0, sticky="nsew")
            self._arbol_izq.heading("nombre", text="Género" if self._categoria == "genero" else "Artista")
        else:
            self._marco_paneles.grid_remove()

    def _mostrar_radios(self, mostrar):
        if mostrar:
            self._marco_radios.grid(row=1, column=0, sticky="ew", pady=(0, 3))
        else:
            self._marco_radios.grid_remove()

    def _fuentes_radios(self):
        fuentes = list(_radios_por_defecto())
        for u in (self.ctx.config.obtener("radios_fuentes") or []):
            if isinstance(u, str) and u.strip() and u not in fuentes:
                fuentes.append(u)
        return fuentes

    def _poblar_fuentes_radios(self):
        fuentes = self._fuentes_radios()
        self._arbol_carp.delete(*self._arbol_carp.get_children())
        self._iid_carpeta = {}
        # agrupar por carpeta del repo (countries/genres/top/otras)
        grupos = {}
        for url in fuentes:
            nombre = url.rstrip('/').split('/')[-1]
            # etiqueta legible
            etiqueta = nombre.rsplit('.', 1)[0].replace('_', ' ').replace('-', ' ').strip() or nombre
            # grupo por ruta
            partes = url.split('/radio-playlists/main/')
            grupo = partes[1].split('/')[0] if len(partes) > 1 and '/' in partes[1] else 'listas'
            grupos.setdefault(grupo, []).append((etiqueta, url))
        nombres_grupo = {"countries": "Países", "genres": "Géneros", "top": "Top", "listas": "Listas"}
        paises = {
            "ad":"Andorra","ae":"Emiratos Árabes Unidos","af":"Afganistán","ag":"Antigua y Barbuda","ai":"Anguila",
            "al":"Albania","am":"Armenia","ao":"Angola","aq":"Antártida","ar":"Argentina","as":"Samoa Americana",
            "at":"Austria","au":"Australia","aw":"Aruba","az":"Azerbaiyán","ba":"Bosnia y Herzegovina","bb":"Barbados",
            "bd":"Bangladés","be":"Bélgica","bf":"Burkina Faso","bg":"Bulgaria","bh":"Baréin","bi":"Burundi",
            "bj":"Benín","bm":"Bermudas","bn":"Brunéi","bo":"Bolivia","bq":"Bonaire","br":"Brasil","bs":"Bahamas",
            "bt":"Bután","bw":"Botsuana","by":"Bielorrusia","bz":"Belice","ca":"Canadá","cd":"Congo (R. D.)",
            "cf":"República Centroafricana","cg":"Congo","ch":"Suiza","ci":"Costa de Marfil","ck":"Islas Cook",
            "cl":"Chile","cm":"Camerún","cn":"China","co":"Colombia","cr":"Costa Rica","cu":"Cuba","cv":"Cabo Verde",
            "cw":"Curazao","cy":"Chipre","cz":"Chequia","de":"Alemania","dj":"Yibuti","dk":"Dinamarca","dm":"Dominica",
            "do":"República Dominicana","dz":"Argelia","ec":"Ecuador","ee":"Estonia","eg":"Egipto","er":"Eritrea",
            "es":"España","et":"Etiopía","fi":"Finlandia","fj":"Fiyi","fk":"Islas Malvinas","fm":"Micronesia",
            "fo":"Islas Feroe","fr":"Francia","ga":"Gabón","gb":"Reino Unido","gd":"Granada","ge":"Georgia",
            "gf":"Guayana Francesa","gg":"Guernsey","gh":"Ghana","gi":"Gibraltar","gl":"Groenlandia","gm":"Gambia",
            "gn":"Guinea","gp":"Guadalupe","gq":"Guinea Ecuatorial","gr":"Grecia","gt":"Guatemala","gu":"Guam",
            "gw":"Guinea-Bisáu","gy":"Guyana","hk":"Hong Kong","hn":"Honduras","hr":"Croacia","ht":"Haití",
            "hu":"Hungría","id":"Indonesia","ie":"Irlanda","il":"Israel","im":"Isla de Man","in":"India",
            "iq":"Irak","ir":"Irán","is":"Islandia","it":"Italia","je":"Jersey","jm":"Jamaica","jo":"Jordania",
            "jp":"Japón","ke":"Kenia","kg":"Kirguistán","kh":"Camboya","ki":"Kiribati","km":"Comoras",
            "kn":"San Cristóbal y Nieves","kp":"Corea del Norte","kr":"Corea del Sur","kw":"Kuwait","ky":"Islas Caimán",
            "kz":"Kazajistán","la":"Laos","lb":"Líbano","lc":"Santa Lucía","li":"Liechtenstein","lk":"Sri Lanka",
            "lr":"Liberia","ls":"Lesoto","lt":"Lituania","lu":"Luxemburgo","lv":"Letonia","ly":"Libia","ma":"Marruecos",
            "mc":"Mónaco","md":"Moldavia","me":"Montenegro","mg":"Madagascar","mh":"Islas Marshall","mk":"Macedonia del Norte",
            "ml":"Malí","mm":"Birmania","mn":"Mongolia","mo":"Macao","mp":"Islas Marianas del Norte","mq":"Martinica",
            "mr":"Mauritania","ms":"Montserrat","mt":"Malta","mu":"Mauricio","mv":"Maldivas","mw":"Malaui",
            "mx":"México","my":"Malasia","mz":"Mozambique","na":"Namibia","nc":"Nueva Caledonia","ne":"Níger",
            "nf":"Isla Norfolk","ng":"Nigeria","ni":"Nicaragua","nl":"Países Bajos","no":"Noruega","np":"Nepal",
            "nr":"Nauru","nz":"Nueva Zelanda","om":"Omán","pa":"Panamá","pe":"Perú","pf":"Polinesia Francesa",
            "pg":"Papúa Nueva Guinea","ph":"Filipinas","pk":"Pakistán","pl":"Polonia","pm":"San Pedro y Miquelón",
            "pr":"Puerto Rico","ps":"Palestina","pt":"Portugal","pw":"Palaos","py":"Paraguay","qa":"Catar",
            "re":"Reunión","ro":"Rumania","rs":"Serbia","ru":"Rusia","rw":"Ruanda","sa":"Arabia Saudita",
            "sb":"Islas Salomón","sc":"Seychelles","sd":"Sudán","se":"Suecia","sg":"Singapur","si":"Eslovenia",
            "sk":"Eslovaquia","sl":"Sierra Leona","sm":"San Marino","sn":"Senegal","so":"Somalia","sr":"Surinam",
            "ss":"Sudán del Sur","sv":"El Salvador","sx":"Sint Maarten","sy":"Siria","sz":"Esuatini",
            "tc":"Islas Turcas y Caicos","td":"Chad","tg":"Togo","th":"Tailandia","tj":"Tayikistán","tk":"Tokelau",
            "tl":"Timor Oriental","tm":"Turkmenistán","tn":"Túnez","to":"Tonga","tr":"Turquía","tt":"Trinidad y Tobago",
            "tv":"Tuvalu","tw":"Taiwán","tz":"Tanzania","ua":"Ucrania","ug":"Uganda","uk":"Reino Unido","us":"Estados Unidos",
            "uy":"Uruguay","uz":"Uzbekistán","va":"Ciudad del Vaticano","vc":"San Vicente y las Granadinas",
            "ve":"Venezuela","vg":"Islas Vírgenes Británicas","vi":"Islas Vírgenes de EE. UU.","vn":"Vietnam",
            "vu":"Vanuatu","wf":"Wallis y Futuna","ws":"Samoa","xk":"Kosovo","ye":"Yemen","yt":"Mayotte",
            "za":"Sudáfrica","zm":"Zambia","zw":"Zimbabue"
        }
        for grupo in sorted(grupos.keys()):
            gid = "g:" + grupo
            self._arbol_carp.insert("", "end", iid=gid, text=nombres_grupo.get(grupo, grupo.title()), open=(grupo == "top"))
            items = []
            for etiqueta, url in grupos[grupo]:
                nombre = etiqueta
                if grupo == "countries":
                    nombre = paises.get(etiqueta.lower(), etiqueta.upper())
                items.append((nombre, url))
            for etiqueta, url in sorted(items, key=lambda x: x[0].lower()):
                iid = "r:%d" % len(self._iid_carpeta)
                self._iid_carpeta[iid] = url
                self._arbol_carp.insert(gid, "end", iid=iid, text=etiqueta)
        # actualizar combo también
        self._combo_radios["values"] = fuentes
        if fuentes and not self._fuente_radio.get():
            self._fuente_radio.set(fuentes[0])
        elif self._fuente_radio.get() not in fuentes:
            self._fuente_radio.set(fuentes[0] if fuentes else "")
        if fuentes and not self._radios:
            # seleccionar primera en árbol
            hijos = self._arbol_carp.get_children()
            if hijos:
                nietos = self._arbol_carp.get_children(hijos[0])
                if nietos:
                    self._arbol_carp.selection_set(nietos[0])
            self._cargar_fuente_radio()

    def _actualizar_combo_radios(self):
        # compat: redirige al poblado nuevo
        self._poblar_fuentes_radios()

    def _agregar_fuente_radio(self):
        from tkinter import simpledialog
        url = simpledialog.askstring("Radio online", "URL de la lista M3U/M3U8/PLS:", parent=self)
        if not url:
            return
        url = url.strip()
        fuentes = list(self.ctx.config.obtener("radios_fuentes") or [])
        if url not in fuentes:
            fuentes.append(url)
            self.ctx.config.establecer("radios_fuentes", fuentes)
        self._fuente_radio.set(url)
        self._actualizar_combo_radios()
        self._cargar_fuente_radio()

    def _quitar_fuente_radio(self):
        url = self._fuente_radio.get().strip()
        if not url:
            return
        fuentes = [u for u in (self.ctx.config.obtener("radios_fuentes") or []) if u != url]
        self.ctx.config.establecer("radios_fuentes", fuentes)
        self._radios = []
        self._fuente_radio.set("")
        self._actualizar_combo_radios()
        self.refrescar()

    def _exportar_radios_m3u(self):
        if not self._radios:
            self._estado.set("No hay radios para exportar.")
            return
        ruta = filedialog.asksaveasfilename(
            title="Exportar radios (M3U)",
            defaultextension=".m3u",
            filetypes=[("Lista M3U", "*.m3u"), ("Todos", "*.*")],
            initialfile="radios.m3u",
            parent=self,
        )
        if not ruta:
            return
        try:
            lineas = ["#EXTM3U"]
            for p in self._radios:
                titulo = (p.get("titulo") or p.get("ruta") or "Radio").replace("\n", " ").strip()
                url = p.get("ruta") or ""
                if not url:
                    continue
                lineas.append(f"#EXTINF:-1,{titulo}")
                lineas.append(url)
            with open(ruta, "w", encoding="utf-8") as f:
                f.write("\n".join(lineas) + "\n")
            self._estado.set(f"Radios exportadas: {os.path.basename(ruta)}")
        except Exception:
            log.exception("No se pudo exportar radios")
            messagebox.showerror("Radios", "No se pudo exportar la lista M3U.", parent=self)

    def _cargar_fuente_radio(self):
        url = self._fuente_radio.get().strip()
        if not url:
            self._radios = []
            self.refrescar()
            return
        def trabajo():
            try:
                entradas, aviso = svc_listas.resolver_enlace(url)
                filas = []
                for e in entradas:
                    ruta = e.get("ruta", "")
                    titulo = e.get("titulo") or ruta
                    filas.append({"ruta": ruta, "titulo": titulo, "artista": "", "album": "Radio online", "genero": "", "duracion": e.get("duracion", 0) or 0, "pista": 0, "anio": 0, "bitrate": 0, "frecuencia": 0, "canales": 0, "tamano": 0})
                self._cola.put(("radios", filas, aviso))
            except Exception as err:
                self._cola.put(("radios_error", [], str(err)))
        self._estado.set("Cargando radios…")
        threading.Thread(target=trabajo, name="radios", daemon=True).start()

    def _mostrar_podcasts(self, mostrar):
        if mostrar:
            self._marco_podcasts.grid(row=1, column=0, sticky="ew", pady=(0, 3))
        else:
            self._marco_podcasts.grid_remove()

    def _lista_podcasts(self):
        entradas = []
        for item in (self.ctx.config.obtener("podcasts_fuentes") or []):
            if isinstance(item, str):
                url = item.strip()
                nombre = ""
            elif isinstance(item, dict):
                url = str(item.get("url") or "").strip()
                nombre = str(item.get("nombre") or "").strip()
            else:
                continue
            if not url:
                continue
            if not nombre:
                nombre = url.rstrip('/').split('/')[-1] or url
                nombre = nombre.replace('-', ' ').replace('_', ' ')
            entradas.append({"url": url, "nombre": nombre})
        return entradas

    def _guardar_podcasts(self, entradas):
        # normalizar y dedup por url
        vistas = set(); limpias = []
        for e in entradas:
            url = (e.get("url") or "").strip()
            if not url or url in vistas:
                continue
            vistas.add(url)
            limpias.append({"url": url, "nombre": (e.get("nombre") or url).strip()})
        self.ctx.config.establecer("podcasts_fuentes", limpias)
        return limpias

    def _poblar_fuentes_podcasts(self):
        fuentes = self._lista_podcasts()
        self._arbol_carp.delete(*self._arbol_carp.get_children())
        self._iid_carpeta = {}
        sel_iid = None
        actual = self._fuente_podcast.get().strip()
        urls = [f["url"] for f in fuentes]
        for f in fuentes:
            url = f["url"]
            etiqueta = f["nombre"] or url
            iid = "p:%d" % len(self._iid_carpeta)
            self._iid_carpeta[iid] = url
            self._arbol_carp.insert("", "end", iid=iid, text=etiqueta)
            if url == actual:
                sel_iid = iid
        self._combo_podcasts["values"] = urls
        if urls and not actual:
            self._fuente_podcast.set(urls[0])
            actual = urls[0]
            hijos = self._arbol_carp.get_children()
            if hijos:
                sel_iid = hijos[0]
        elif actual and actual not in urls:
            self._fuente_podcast.set(urls[0] if urls else "")
            sel_iid = self._arbol_carp.get_children()[0] if self._arbol_carp.get_children() else None
        if sel_iid:
            try:
                self._arbol_carp.selection_set(sel_iid)
                self._arbol_carp.see(sel_iid)
            except Exception:
                pass
        if urls and not self._podcasts:
            self._cargar_fuente_podcast()

    def _buscar_podcast(self):
        self._podcast_busq_res = None
        dlg = tk.Toplevel(self)
        dlg.title("Buscar podcast")
        dlg.transient(self.winfo_toplevel())
        dlg.geometry("700x420")
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(2, weight=1)

        frm = ttk.Frame(dlg, padding=8)
        frm.grid(row=0, column=0, sticky="ew")
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Buscar:").grid(row=0, column=0, padx=(0,6))
        var = tk.StringVar()
        ent = ttk.Entry(frm, textvariable=var)
        ent.grid(row=0, column=1, sticky="ew")
        btn = ttk.Button(frm, text="Buscar")
        btn.grid(row=0, column=2, padx=(6,0))

        estado = tk.StringVar(value="Escribe un término y pulsa Buscar.")
        ttk.Label(dlg, textvariable=estado).grid(row=1, column=0, sticky="w", padx=8)

        cols = ("nombre", "autor", "feed")
        arbol = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="browse")
        arbol.heading("nombre", text="Podcast")
        arbol.heading("autor", text="Autor")
        arbol.heading("feed", text="Feed RSS")
        arbol.column("nombre", width=260)
        arbol.column("autor", width=180)
        arbol.column("feed", width=240)
        arbol.grid(row=2, column=0, sticky="nsew", padx=8, pady=4)
        sb = ttk.Scrollbar(dlg, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=sb.set)
        sb.grid(row=2, column=1, sticky="ns", pady=4)

        pie = ttk.Frame(dlg, padding=8)
        pie.grid(row=3, column=0, sticky="ew")
        resultados = []

        def agregar_sel():
            sel = arbol.selection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(resultados):
                return
            feed = resultados[idx].get("feedUrl") or ""
            if not feed:
                messagebox.showinfo("Podcast", "Este resultado no tiene feed RSS.", parent=dlg)
                return
            nombre = (resultados[idx].get("collectionName") or feed).strip()
            entradas = self._lista_podcasts()
            if not any(e["url"] == feed for e in entradas):
                entradas.append({"url": feed, "nombre": nombre})
                self._guardar_podcasts(entradas)
            self._fuente_podcast.set(feed)
            self._poblar_fuentes_podcasts()
            self._cargar_fuente_podcast()
            estado.set("Podcast agregado: " + nombre)

        ttk.Button(pie, text="Agregar podcast seleccionado", command=agregar_sel).pack(side="left")
        ttk.Button(pie, text="Cerrar", command=dlg.destroy).pack(side="right")

        def hacer_busqueda(*_a):
            termino = var.get().strip()
            if not termino:
                return
            estado.set("Buscando…")
            btn.config(state="disabled")
            arbol.delete(*arbol.get_children())
            resultados.clear()

            def trabajo():
                try:
                    import json, urllib.request, urllib.parse
                    url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({
                        "term": termino, "media": "podcast", "limit": 25
                    })
                    req = urllib.request.Request(url, headers={"User-Agent": "Linamp-advance/1.0"})
                    with urllib.request.urlopen(req, timeout=15) as r:
                        data = json.loads(r.read().decode("utf-8", errors="replace"))
                    items = data.get("results") or []
                    self._cola.put(("podcast_busqueda", items, None))
                except Exception as err:
                    self._cola.put(("podcast_busqueda_error", [], str(err)))

            threading.Thread(target=trabajo, name="podcast-busqueda", daemon=True).start()

        def revisar():
            # drenar mensajes propios del diálogo
            try:
                # revisamos la cola general también desde aquí de forma simple
                pass
            except Exception:
                pass

        # integrar resultado en el bucle de cola existente mediante eventos de UI
        def on_resultado(items, err):
            btn.config(state="normal")
            if err:
                estado.set("Error al buscar: %s" % err)
                return
            resultados[:] = items
            arbol.delete(*arbol.get_children())
            for i, it in enumerate(items):
                arbol.insert("", "end", iid=str(i), values=(
                    it.get("collectionName") or "",
                    it.get("artistName") or "",
                    it.get("feedUrl") or "",
                ))
            estado.set("%d resultados" % len(items))

        # hook: escuchar cola periódicamente desde el diálogo
        def poll():
            try:
                # peek: usamos un atributo temporal en self
                msg = getattr(self, "_podcast_busq_res", None)
                if msg is not None:
                    self._podcast_busq_res = None
                    on_resultado(msg[0], msg[1])
            except Exception:
                pass
            if dlg.winfo_exists():
                dlg.after(200, poll)
        poll()

        btn.config(command=hacer_busqueda)
        ent.bind("<Return>", hacer_busqueda)
        ent.focus_set()

    def _agregar_fuente_podcast(self):
        from tkinter import simpledialog
        url = simpledialog.askstring("Podcast", "URL del feed RSS del podcast:", parent=self)
        if not url:
            return
        url = url.strip()
        entradas = self._lista_podcasts()
        if not any(e["url"] == url for e in entradas):
            entradas.append({"url": url, "nombre": url})
            self._guardar_podcasts(entradas)
        self._fuente_podcast.set(url)
        self._poblar_fuentes_podcasts()
        self._cargar_fuente_podcast()

    def _quitar_fuente_podcast(self):
        url = self._fuente_podcast.get().strip()
        if not url:
            return
        entradas = [e for e in self._lista_podcasts() if e["url"] != url]
        self._guardar_podcasts(entradas)
        self._podcasts = []
        self._fuente_podcast.set("")
        self._poblar_fuentes_podcasts()
        self.refrescar()

    def _cargar_fuente_podcast(self):
        url = self._fuente_podcast.get().strip()
        if not url:
            self._podcasts = []
            self.refrescar()
            return
        def trabajo():
            try:
                entradas, aviso = svc_listas.resolver_podcast(url)
                filas = []
                titulo_feed = ""
                for e in entradas:
                    ruta = e.get("ruta", "")
                    titulo = e.get("titulo") or ruta
                    if not titulo_feed:
                        titulo_feed = e.get("feed_titulo") or ""
                    filas.append({"ruta": ruta, "titulo": titulo, "artista": "", "album": "Podcast", "genero": "", "duracion": e.get("duracion", 0) or 0, "pista": 0, "anio": 0, "bitrate": 0, "frecuencia": 0, "canales": 0, "tamano": 0})
                self._cola.put(("podcasts", filas, aviso, url, titulo_feed))
            except Exception as err:
                self._cola.put(("podcasts_error", [], str(err)))
        self._estado.set("Cargando podcast…")
        threading.Thread(target=trabajo, name="podcasts", daemon=True).start()

    # --- paneles Artista / Álbum --------------------------------------------------------------------
    def _columna_izquierda(self):
        return "genero" if self._categoria == "genero" else "artista"

    def _poblar_paneles(self):
        """Rellena los paneles; las filas «Todos» no filtran."""
        if self._categoria not in ("todo", "genero"):
            return
        texto = self._texto.get().strip()
        columna = self._columna_izquierda()
        try:
            self._izq = self.ctx.db.resumen_artistas(columna, texto=texto)
            filtros = {columna: self._filtro_izq} if self._filtro_izq else {}
            self._albumes = self.ctx.db.resumen_albumes(filtros, texto=texto)
        except Exception:
            log.exception("No se pudieron leer los paneles de la biblioteca")
            self._izq, self._albumes = [], []
        plural = "géneros" if columna == "genero" else "artistas"
        self._llenar_panel(self._arbol_izq, "Todos (%d %s)" % (len(self._izq), plural),
                           (len(set(a for _v, a, _p in self._izq)), sum(p for _v, _a, p in self._izq)),
                           [(texto_dato(v), a, p) for v, a, p in self._izq], self._filtro_izq,
                           [v for v, _a, _p in self._izq])
        self._llenar_panel(self._arbol_alb, "Todos (%d álbumes)" % len(self._albumes),
                           ("", sum(p for _v, _a, p in self._albumes)),
                           [(texto_dato(v), anio or "", p) for v, anio, p in self._albumes], self._filtro_album,
                           [v for v, _a, _p in self._albumes])

    def _llenar_panel(self, arbol, todos, totales, filas, elegido, valores):
        self._poblando = True
        try:
            hijos = arbol.get_children()
            if hijos:
                arbol.delete(*hijos)
            arbol.insert("", "end", iid="todos", values=(todos,) + tuple(totales))
            # llenar por lotes para no congelar la UI con miles de filas
            limite = 4000
            for i, fila in enumerate(filas[:limite]):
                arbol.insert("", "end", iid=str(i), values=fila)
            if len(filas) > limite:
                arbol.insert("", "end", iid="mas", values=(f"... ({len(filas)-limite} más, usa búsqueda)", "", ""))
            destino = "todos"
            if elegido is not None and elegido in valores:
                idx = valores.index(elegido)
                if idx < limite:
                    destino = str(idx)
            arbol.selection_set(destino)
        finally:
            self._poblando = False

    def _al_elegir_izquierda(self, evento=None):
        if self._poblando:
            return
        seleccion = self._arbol_izq.selection()
        if not seleccion:
            return
        self._filtro_izq = None if seleccion[0] == "todos" else self._izq[int(seleccion[0])][0]
        self._filtro_album = None
        self.refrescar()

    def _al_elegir_album(self, evento=None):
        if self._poblando:
            return
        seleccion = self._arbol_alb.selection()
        if not seleccion:
            return
        self._filtro_album = None if seleccion[0] == "todos" else self._albumes[int(seleccion[0])][0]
        self._refrescar_pistas()

    # --- consulta y presentación ---------------------------------------------------------------------
    def _editar_etiquetas(self):
        pistas = [p for p in self._seleccionadas() if not es_url(p.get("ruta", ""))]
        if not pistas:
            return
        multiple = len(pistas) > 1
        pista = pistas[0]
        ruta = pista.get("ruta", "")
        from servicios import etiquetas as svc_etiquetas
        from servicios import metadatos as svc_metadatos

        dlg = tk.Toplevel(self)
        dlg.title("Editar etiquetas" + (f" ({len(pistas)} pistas)" if multiple else ""))
        dlg.geometry("820x600")
        dlg.transient(self.winfo_toplevel())

        frm = ttk.Frame(dlg, padding=10)
        frm.grid(row=0, column=0, sticky="nsew")
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(0, weight=1)
        frm.columnconfigure(1, weight=1)

        campos = [
            ("Título", "titulo"),
            ("Artista", "artista"),
            ("Álbum", "album"),
            ("Género", "genero"),
            ("Año", "anio"),
            ("Pista", "pista"),
        ]
        vars_ = {}
        aplicar_vars = {}
        # cargar valores
        def valor_comun(key):
            vals = []
            for p in pistas:
                v = str(p.get(key) or "").strip()
                vals.append(v)
            return vals[0] if vals and all(v == vals[0] for v in vals) else ""

        datos = {}
        if not multiple:
            try:
                datos = svc_etiquetas.leer(ruta) or {}
            except Exception:
                datos = {}

        for i, (lab, key) in enumerate(campos):
            fila = i
            if multiple:
                av = tk.BooleanVar(value=(key in ("artista","album","genero","anio")))
                aplicar_vars[key] = av
                ttk.Checkbutton(frm, text=lab + ":", variable=av).grid(row=fila, column=0, sticky="w", pady=2)
            else:
                ttk.Label(frm, text=lab + ":").grid(row=fila, column=0, sticky="w", pady=2)
            if multiple:
                inicial = valor_comun(key)
            else:
                inicial = str((datos.get(key) or pista.get(key) or "")).strip()
            v = tk.StringVar(value=inicial)
            vars_[key] = v
            ent = ttk.Entry(frm, textvariable=v, width=60)
            ent.grid(row=fila, column=1, sticky="ew", pady=2, padx=(6,0))
            if multiple and key in ("titulo", "pista") and valor_comun(key) == "":
                ent.configure()
        if multiple:
            ttk.Label(frm, text="(Marca los campos a aplicar a todas las pistas seleccionadas)", style="Suave.TLabel").grid(row=len(campos), column=0, columnspan=2, sticky="w", pady=(2,0))

        info_row = len(campos) + (1 if multiple else 0)
        ttk.Label(frm, text="Archivo:" if not multiple else "Pistas:").grid(row=info_row, column=0, sticky="w", pady=(8,2))
        ttk.Label(frm, text=ruta if not multiple else f"{len(pistas)} pistas seleccionadas", style="Suave.TLabel", wraplength=620).grid(row=info_row, column=1, sticky="w", pady=(8,2), padx=(6,0))

        # carátula
        cover_frame = ttk.Frame(frm)
        cover_frame.grid(row=0, column=3, rowspan=7, padx=(10,0), sticky="n")
        cover_lbl = tk.Label(cover_frame, text="Sin carátula", width=20, height=10, relief="solid")
        cover_lbl.pack()
        cover_state = {"img": None, "bytes": None, "mime": None}

        def mostrar_cover_bytes(b, mime=None):
            cover_state["bytes"] = b
            cover_state["mime"] = mime or "image/jpeg"
            img = None
            try:
                from PIL import Image, ImageTk
                import io
                src = Image.open(io.BytesIO(b))
                try:
                    resample = Image.Resampling.LANCZOS
                except Exception:
                    resample = Image.LANCZOS
                src.thumbnail((160, 160), resample)
                img = ImageTk.PhotoImage(src)
            except Exception:
                try:
                    img = tk.PhotoImage(data=b)
                except Exception:
                    img = None
            if img:
                cover_state["img"] = img
                cover_lbl.configure(image=img, text="", width=0, height=0)
            else:
                cover_lbl.configure(image="", text="Carátula cargada", width=20, height=10)

        def cargar_cover_actual():
            try:
                from servicios import caratula as svc_caratula
                _r, data, mime = svc_caratula.obtener(ruta)
                if data:
                    mostrar_cover_bytes(data, mime)
            except Exception:
                pass

        cargar_cover_actual()

        # resultados internet
        res_row = info_row + 1
        ttk.Label(frm, text="Resultados internet:").grid(row=res_row, column=0, sticky="nw", pady=(10,2))
        resultados = []
        lista = tk.Listbox(frm, height=7)
        lista.grid(row=res_row, column=1, sticky="nsew", pady=(10,2), padx=(6,0))
        frm.rowconfigure(res_row, weight=1)
        sb = ttk.Scrollbar(frm, orient="vertical", command=lista.yview)
        lista.configure(yscrollcommand=sb.set)
        sb.grid(row=res_row, column=2, sticky="ns", pady=(10,2))

        estado = tk.StringVar(value="")
        ttk.Label(frm, textvariable=estado).grid(row=res_row+1, column=0, columnspan=4, sticky="w", pady=(4,0))

        def buscar_internet():
            estado.set("Buscando en MusicBrainz…")
            dlg.update_idletasks()
            artista = vars_["artista"].get().strip()
            titulo = vars_["titulo"].get().strip() if not multiple else ""
            album = vars_["album"].get().strip()
            def trabajo():
                try:
                    # para álbum/lista, buscar por artista+album/título
                    q_titulo = titulo or album
                    res = svc_metadatos.buscar_musicbrainz(artista, q_titulo, limite=10)
                except Exception:
                    res = []
                dlg.after(0, lambda: mostrar_resultados(res))
            threading.Thread(target=trabajo, daemon=True).start()

        def mostrar_resultados(res):
            resultados[:] = res
            lista.delete(0, "end")
            for r in res:
                txt = f"{r.get('artista','')} — {r.get('titulo','')} | {r.get('album','')} | {r.get('anio','')} | pista {r.get('pista','')}"
                lista.insert("end", txt)
            estado.set(f"Resultados: {len(res)}" if res else "Sin resultados.")

        def aplicar_resultado(_e=None):
            sel = lista.curselection()
            if not sel:
                return
            r = resultados[int(sel[0])]
            for key in ("titulo","artista","album","genero","anio","pista"):
                val = str(r.get(key) or "").strip()
                if not val:
                    continue
                if multiple and key in ("titulo","pista"):
                    continue
                vars_[key].set(val)
                if key in aplicar_vars:
                    aplicar_vars[key].set(True)
            estado.set("Datos aplicados (revisa y guarda).")

        lista.bind("<Double-Button-1>", aplicar_resultado)

        def descargar_cover():
            estado.set("Descargando carátula…")
            dlg.update_idletasks()
            artista = vars_["artista"].get().strip()
            album = vars_["album"].get().strip()
            mbid = ""
            sel = lista.curselection()
            if sel and int(sel[0]) < len(resultados):
                mbid = resultados[int(sel[0])].get("mbid_release") or ""
            def trabajo():
                try:
                    data, mime = svc_metadatos.descargar_caratula(mbid, artista, album)
                except Exception:
                    data, mime = None, None
                def aplicar():
                    if data:
                        mostrar_cover_bytes(data, mime)
                        estado.set("Carátula descargada (guarda para aplicarla).")
                    else:
                        estado.set("No se encontró carátula.")
                dlg.after(0, aplicar)
            threading.Thread(target=trabajo, daemon=True).start()

        def guardar():
            campos_guardar = []
            for _lab, key in campos:
                if multiple and not aplicar_vars.get(key, tk.BooleanVar(value=False)).get():
                    continue
                campos_guardar.append(key)
            if not campos_guardar and not cover_state.get("bytes"):
                estado.set("No hay cambios para aplicar.")
                return
            errores = 0
            for p in pistas:
                ruta_p = p.get("ruta", "")
                if not ruta_p:
                    continue
                datos_nuevos = {k: vars_[k].get().strip() for k in campos_guardar}
                ok = True
                msg = ""
                if datos_nuevos:
                    ok, msg = svc_etiquetas.escribir(ruta_p, datos_nuevos)
                if not ok:
                    errores += 1
                    continue
                if cover_state.get("bytes"):
                    try:
                        svc_etiquetas.guardar_caratula(ruta_p, cover_state["bytes"], cover_state.get("mime") or "image/jpeg", tambien_archivo=True)
                    except Exception:
                        pass
                try:
                    leidos = svc_etiquetas.leer(ruta_p) or {}
                    db_datos = {k: leidos.get(k, datos_nuevos.get(k)) for k in ["titulo","artista","album","genero","anio","pista","duracion"]}
                    self.ctx.db.actualizar_pista(ruta_p, db_datos)
                except Exception:
                    pass
            self.refrescar()
            if errores:
                estado.set(f"Guardado con errores en {errores} pista(s).")
            else:
                estado.set(f"Guardado en {len(pistas)} pista(s).")

        btns = ttk.Frame(frm)
        btns.grid(row=res_row+2, column=0, columnspan=4, sticky="ew", pady=(10,0))
        ttk.Button(btns, text="Buscar en internet", command=buscar_internet).pack(side="left")
        ttk.Button(btns, text="Aplicar resultado", command=aplicar_resultado).pack(side="left", padx=(6,0))
        ttk.Button(btns, text="Descargar carátula", command=descargar_cover).pack(side="left", padx=(6,0))
        ttk.Button(btns, text="Guardar", command=guardar).pack(side="right")
        ttk.Button(btns, text="Cerrar", command=dlg.destroy).pack(side="right", padx=(0,6))

    def _mostrar_duplicados(self):
        dlg = tk.Toplevel(self)
        dlg.title("Duplicados en biblioteca")
        dlg.geometry("980x520")
        dlg.transient(self.winfo_toplevel())

        top = ttk.Frame(dlg, padding=8)
        top.grid(row=0, column=0, sticky="ew")
        estado = tk.StringVar(value="Buscando duplicados…")
        ttk.Label(top, textvariable=estado).pack(side="left")

        cols = ("grupo", "criterio", "titulo", "artista", "duracion", "ruta")
        arbol = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="extended")
        for c, t, w in [("grupo","Grupo",60),("criterio","Criterio",180),("titulo","Título",220),("artista","Artista",160),("duracion","Duración",70),("ruta","Ruta",420)]:
            arbol.heading(c, text=t)
            arbol.column(c, width=w, stretch=(c=="ruta"))
        arbol.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        sb = ttk.Scrollbar(dlg, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=sb.set)
        sb.grid(row=1, column=1, sticky="ns", pady=4)
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(1, weight=1)

        mapa = {}
        def cargar():
            arbol.delete(*arbol.get_children())
            mapa.clear()
            try:
                grupos = self.ctx.db.buscar_duplicados()
            except Exception:
                log.exception("No se pudieron buscar duplicados")
                grupos = []
            n = 0
            for gi, g in enumerate(grupos, start=1):
                for p in g.get("pistas", []):
                    iid = str(p.get("id")) + "-" + str(gi) + "-" + str(n)
                    n += 1
                    mapa[iid] = p
                    dur = p.get("duracion") or 0
                    try:
                        dur = int(float(dur))
                        dtxt = f"{dur//60}:{dur%60:02d}"
                    except Exception:
                        dtxt = ""
                    arbol.insert("", "end", iid=iid, values=(gi, g.get("criterio",""), p.get("titulo",""), p.get("artista",""), dtxt, p.get("ruta","")))
            estado.set(f"Grupos: {len(grupos)} | Entradas mostradas: {len(mapa)}")

        def seleccionados():
            res = []
            for iid in arbol.selection():
                p = mapa.get(iid)
                if p:
                    res.append(p)
            return res

        def quitar_de_biblioteca():
            pistas = seleccionados()
            if not pistas:
                return
            if not messagebox.askyesno("Duplicados", f"¿Quitar {len(pistas)} pista(s) de la biblioteca?\n(No se borran los archivos del disco.)", parent=dlg):
                return
            rutas = [p.get("ruta") for p in pistas if p.get("ruta")]
            try:
                if rutas:
                    self.ctx.db.eliminar(rutas)
            except Exception:
                log.exception("No se pudieron eliminar duplicados")
                messagebox.showerror("Duplicados", "No se pudo quitar de la biblioteca.", parent=dlg)
                return
            self.refrescar()
            cargar()

        def quitar_de_lista():
            pistas = seleccionados()
            if not pistas:
                return
            rutas = [p.get("ruta") for p in pistas if p.get("ruta")]
            if not rutas:
                return
            self.ctx.bus.emitir("quitar_rutas_lista", rutas)
            estado.set(f"Solicitud enviada para quitar {len(rutas)} ruta(s) de la lista.")

        btns = ttk.Frame(dlg, padding=8)
        btns.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(btns, text="Quitar de biblioteca", command=quitar_de_biblioteca).pack(side="left")
        ttk.Button(btns, text="Quitar de la lista", command=quitar_de_lista).pack(side="left", padx=(6,0))
        ttk.Button(btns, text="Cerrar", command=dlg.destroy).pack(side="right")
        ttk.Label(btns, text="(No borra archivos del disco)").pack(side="left", padx=(10,0))

        cargar()

    def refrescar(self):
        self._temporizador = None
        self._poblar_paneles()
        self._refrescar_pistas()

    def _refrescar_pistas(self):
        categoria = self._categoria
        filtros = {}
        carpeta = None
        inicio = time.perf_counter()
        if categoria == "radios":
            texto = self._texto.get().strip().lower()
            filas = list(self._radios)
            if texto:
                filas = [p for p in filas if texto in (p.get("titulo") or "").lower() or texto in (p.get("ruta") or "").lower()]
            self._filas = filas
            self._segundos = time.perf_counter() - inicio
        elif categoria == "podcasts":
            texto = self._texto.get().strip().lower()
            filas = list(self._podcasts)
            if texto:
                filas = [p for p in filas if texto in (p.get("titulo") or "").lower() or texto in (p.get("ruta") or "").lower()]
            if getattr(self, "_orden_podcast", None) and self._orden_podcast.get() == "Más viejos primero":
                filas = list(reversed(filas))
            self._podcasts_total = len(filas)
            limite = 5000
            filas = filas[:limite]
            self._filas = filas
            self._segundos = time.perf_counter() - inicio
        elif categoria == "favoritos":
            texto = self._texto.get().strip().lower()
            filas = list(self.ctx.config.obtener("favoritos") or [])
            # normalizar
            norm = []
            for p in filas:
                if not isinstance(p, dict) or not p.get("ruta"):
                    continue
                norm.append({
                    "ruta": p.get("ruta",""), "titulo": p.get("titulo") or p.get("ruta",""),
                    "artista": p.get("artista",""), "album": p.get("album",""),
                    "genero": p.get("genero",""), "duracion": p.get("duracion",0) or 0,
                    "pista": p.get("pista",0) or 0, "anio": p.get("anio",0) or 0,
                    "bitrate": p.get("bitrate",0) or 0, "frecuencia": p.get("frecuencia",0) or 0,
                    "canales": p.get("canales",0) or 0, "tamano": p.get("tamano",0) or 0,
                })
            filas = norm
            if texto:
                filas = [p for p in filas if texto in (p.get("titulo") or "").lower() or texto in (p.get("artista") or "").lower() or texto in (p.get("ruta") or "").lower()]
            self._filas = filas
            self._segundos = time.perf_counter() - inicio
        elif categoria == "dispositivos":
            carpeta = self._carpeta_sel
            texto = self._texto.get().strip()
            recursivo = self._subcarpetas.get()
            profundidad_max = None
            if carpeta in ("/", os.path.expanduser("~")) and recursivo:
                # Evitar recorrer todo el sistema/carpeta personal completa.
                profundidad_max = 2
            token = getattr(self, "_llenado_id", 0) + 1
            self._llenado_id = token
            self._filas = []
            hijos = self._arbol.get_children()
            if hijos:
                self._arbol.delete(*hijos)
            self._estado.set("Explorando dispositivo…")
            def trabajo():
                t0 = time.perf_counter()
                filas = _listar_carpeta_fs(carpeta, recursivo=recursivo, texto=texto, profundidad_max=profundidad_max)
                dt = time.perf_counter() - t0
                def aplicar():
                    if getattr(self, "_llenado_id", 0) != token or self._categoria != "dispositivos":
                        return
                    self._filas = filas
                    self._segundos = dt
                    hijos2 = self._arbol.get_children()
                    if hijos2:
                        self._arbol.delete(*hijos2)
                    self._llenar_pistas_por_lotes(0, token)
                try:
                    self.after(0, aplicar)
                except Exception:
                    pass
            threading.Thread(target=trabajo, name="explorar-dispositivo", daemon=True).start()
            return
        else:
            if categoria in ("todo", "genero"):
                filtros[self._columna_izquierda()] = self._filtro_izq
                filtros["album"] = self._filtro_album
            if categoria == "carpetas":
                carpeta = self._carpeta_sel or self.ctx.config.obtener("carpeta_musica") or None
            try:
                self._filas = self.ctx.db.consultar(
                    self._texto.get().strip(), "recientes" if categoria == "recientes" else "todo", None, LIMITE_FILAS,
                    orden=self._orden, ascendente=self._asc, carpeta=carpeta,
                    recursivo=self._subcarpetas.get(), filtros=filtros)
            except Exception:
                log.exception("No se pudo consultar la biblioteca")
                self._filas = []
            self._segundos = time.perf_counter() - inicio
        hijos = self._arbol.get_children()
        if hijos:
            self._arbol.delete(*hijos)
        self._llenado_id = getattr(self, "_llenado_id", 0) + 1
        self._llenar_pistas_por_lotes(0, self._llenado_id)

    def _llenar_pistas_por_lotes(self, inicio, llenado_id, lote=500):
        if llenado_id != getattr(self, "_llenado_id", 0):
            return
        filas = self._filas
        fin = min(inicio + lote, len(filas))
        for i in range(inicio, fin):
            p = filas[i]
            titulo = p["titulo"]
            dur = p["duracion"]
            if self._categoria == "podcasts":
                prog = svc_progreso.obtener(p.get("ruta", ""))
                if prog:
                    if prog.get("escuchado"):
                        titulo = "✓ " + titulo
                    elif (prog.get("pos_ms") or 0) > 15000:
                        titulo = "● " + titulo
                    # mostrar tiempo restante/pos si hay duración
                    d = int(prog.get("dur_ms") or dur or 0)
                    pos = int(prog.get("pos_ms") or 0)
                    if d > 0 and pos > 0 and not prog.get("escuchado"):
                        restante = max(0, (d - pos) // 1000)
                        dur = p["duracion"] or d // 1000
                if svc_descargas.ruta_local(p.get("ruta", "")):
                    titulo = "⬇ " + titulo
            self._arbol.insert("", "end", iid=str(i),
                               values=(p.get("artista",""), p.get("album",""), p.get("pista") or "", titulo, p.get("anio") or "",
                                       formato_segundos(dur)))
        if fin < len(filas):
            self.after(1, lambda: self._llenar_pistas_por_lotes(fin, llenado_id, lote))
        else:
            self._actualizar_estado()

    def _actualizar_estado(self):
        if self._categoria == "radios":
            self._estado.set("%d emisoras" % len(self._filas))
            return
        if self._categoria == "podcasts":
            total = getattr(self, "_podcasts_total", len(self._filas))
            if total > len(self._filas):
                self._estado.set("%d de %d episodios (usa Buscar para filtrar)" % (len(self._filas), total))
            else:
                self._estado.set("%d episodios" % len(self._filas))
            return
        if self._categoria == "favoritos":
            self._estado.set("%d favoritos" % len(self._filas))
            return
        if self._categoria == "dispositivos":
            if not self._carpeta_sel:
                self._estado.set("Selecciona un dispositivo o carpeta.")
            else:
                duracion = sum(p.get("duracion") or 0 for p in self._filas)
                octetos = sum(p.get("tamano") or 0 for p in self._filas)
                self._estado.set("%d elementos [%s] [%s] en %s s. (%s)" % (
                    len(self._filas), formato_segundos(duracion), tamano_texto(octetos),
                    ("%.3f" % self._segundos).replace(".", ","), self._carpeta_sel))
            return
        if not self.ctx.config.obtener("carpeta_musica"):
            self._estado.set("Elige tu carpeta de música en Archivo")
        elif not etiquetas.mutagen_disponible():
            self._estado.set("Falta python3-mutagen: no se leen las etiquetas")
        elif self._progreso:
            self._estado.set("Escaneando… %d/%d" % self._progreso)
        else:
            duracion = sum(p["duracion"] or 0 for p in self._filas)
            octetos = sum(p.get("tamano") or 0 for p in self._filas)
            self._estado.set("%d elementos [%s] [%s] en %s s." % (
                len(self._filas), formato_segundos(duracion), tamano_texto(octetos),
                ("%.3f" % self._segundos).replace(".", ",")))

    def _ordenar_por(self, clave):
        if self._orden == clave:
            self._asc = not self._asc
        else:
            self._orden, self._asc = clave, True
        self.ctx.config.establecer("orden_columna", self._orden)
        self.ctx.config.establecer("orden_ascendente", self._asc)
        self._actualizar_encabezados()
        self.refrescar()

    def _actualizar_encabezados(self):
        for clave, texto, _ancho, _ancla in COLUMNAS:
            marca = ""
            if clave == self._orden:
                marca = " ▲" if self._asc else " ▼"
            self._arbol.heading(clave, text=texto + marca)

    def _buscar_diferido(self, evento=None):
        if self._temporizador is not None:
            self.after_cancel(self._temporizador)
        self._temporizador = self.after(250, self.refrescar)

    def _poblar_dispositivos(self):
        """Muestra dispositivos montados (USB/discos externos) para explorarlos sin agregarlos a la biblioteca."""
        previa = self._carpeta_sel
        self._poblando = True
        try:
            hijos = self._arbol_carp.get_children()
            if hijos:
                self._arbol_carp.delete(*hijos)
            self._iid_carpeta = {}
            puntos = _puntos_montaje()
            for nombre, ruta in puntos:
                iid = self._arbol_carp.insert("", "end", text=nombre, open=False)
                self._iid_carpeta[iid] = ruta
                # marcador para carga perezosa de subcarpetas
                self._arbol_carp.insert(iid, "end", text="…", tags=("dummy",))
            self._carpeta_sel = previa if any(r == previa for _, r in puntos) else (puntos[0][1] if puntos else None)
            if self._carpeta_sel:
                for iid, ruta in self._iid_carpeta.items():
                    if ruta == self._carpeta_sel:
                        self._arbol_carp.selection_set(iid)
                        break
            if not puntos:
                self._estado.set("No se encontraron dispositivos montados en /media, /run/media o /mnt.")
        finally:
            self._poblando = False

    def _al_expandir_carpeta(self, evento=None):
        if self._categoria != "dispositivos":
            return
        # En <<TreeviewOpen>> el item enfocado es el que se abre.
        item = self._arbol_carp.focus()
        if not item:
            sel = self._arbol_carp.selection()
            item = sel[0] if sel else ""
        if not item:
            return
        hijos = self._arbol_carp.get_children(item)
        if not (len(hijos) == 1 and self._arbol_carp.item(hijos[0], "text") == "…"):
            return
        self._arbol_carp.delete(hijos[0])
        ruta = self._iid_carpeta.get(item)
        if not ruta or not os.path.isdir(ruta):
            return
        try:
            with os.scandir(ruta) as it:
                entradas = sorted([e for e in it if e.is_dir(follow_symlinks=False) and not e.name.startswith('.')], key=lambda e: e.name.lower())
        except OSError:
            entradas = []
        for e in entradas:
            sub = e.path
            iid = self._arbol_carp.insert(item, "end", text=e.name)
            self._iid_carpeta[iid] = sub
            try:
                tiene = any(x.is_dir(follow_symlinks=False) and not x.name.startswith('.') for x in os.scandir(sub))
            except OSError:
                tiene = False
            if tiene:
                self._arbol_carp.insert(iid, "end", text="…", tags=("dummy",))

    def _poblar_carpetas(self):
        """Reconstruye el árbol de carpetas a partir de las pistas de la biblioteca."""
        raiz = (self.ctx.config.obtener("carpeta_musica") or "").rstrip("/")
        previa = self._carpeta_sel
        self._poblando = True
        try:
            hijos = self._arbol_carp.get_children()
            if hijos:
                self._arbol_carp.delete(*hijos)
            self._iid_carpeta = {}
            if not raiz:
                self._carpeta_sel = None
                return
            try:
                carpetas = self.ctx.db.carpetas()
            except Exception:
                log.exception("No se pudieron leer las carpetas de la biblioteca")
                carpetas = []
            nodos = {}
            iid = self._arbol_carp.insert("", "end", text=os.path.basename(raiz) or raiz, open=True)
            self._iid_carpeta[iid] = raiz
            nodos[raiz] = iid
            for carpeta in carpetas:
                relativa = os.path.relpath(carpeta, raiz) if carpeta.startswith(raiz) else ".."
                if relativa.startswith(".."):
                    continue
                actual = raiz
                if relativa != ".":
                    for parte in relativa.split(os.sep):
                        siguiente = os.path.join(actual, parte)
                        if siguiente not in nodos:
                            iid = self._arbol_carp.insert(nodos[actual], "end", text=parte)
                            self._iid_carpeta[iid] = siguiente
                            nodos[siguiente] = iid
                        actual = siguiente
            destino = previa if previa in nodos else raiz
            self._carpeta_sel = destino
            self._arbol_carp.selection_set(nodos[destino])
            self._arbol_carp.see(nodos[destino])
        finally:
            self._poblando = False

    def _al_elegir_carpeta(self, evento=None):
        if self._poblando:
            return
        seleccion = self._arbol_carp.selection()
        if not seleccion:
            return
        if self._categoria == "radios":
            url = self._iid_carpeta.get(seleccion[0])
            if url:
                self._fuente_radio.set(url)
                self._cargar_fuente_radio()
            return
        if self._categoria == "podcasts":
            url = self._iid_carpeta.get(seleccion[0])
            if url:
                self._fuente_podcast.set(url)
                self._cargar_fuente_podcast()
            return
        self._carpeta_sel = self._iid_carpeta.get(seleccion[0])
        self._guardar_vista()
        self.refrescar()

    def _cambio_subcarpetas(self):
        self._guardar_vista()
        self.refrescar()

    def _seleccionadas(self):
        return [self._filas[int(i)] for i in self._arbol.selection()]

    def _enviar(self, reproducir):
        # Sin selección se envía todo lo que se ve (útil con carpetas y búsquedas).
        pistas = self._seleccionadas() or list(self._filas)
        if pistas:
            self.ctx.bus.emitir("agregar_pistas", pistas, reproducir)

    def _doble_clic(self, evento):
        fila = self._arbol.identify_row(evento.y)
        if fila:
            self.ctx.bus.emitir("agregar_pistas", [self._filas[int(fila)]], True)

    # --- seleccionar todo y menú del clic derecho ----------------------------------------------
    def _seleccionar_todo(self, evento=None):
        self._arbol.selection_set(self._arbol.get_children())
        return "break"

    def _menu_contextual(self, evento):
        fila = self._arbol.identify_row(evento.y) if hasattr(evento, "y") else ""
        if fila and fila not in self._arbol.selection():
            self._arbol.selection_set(fila)  # clic derecho sobre una canción sin seleccionar: la selecciona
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
        una = len(pistas) == 1
        locales = [p for p in pistas if not es_url(p.get("ruta", ""))]
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Reproducir", command=lambda: self._enviar(True))
        menu.add_command(label="Reproducir a continuación", command=self._reproducir_a_continuacion)
        menu.add_command(label="Agregar a la lista", command=lambda: self._enviar(False))
        menu.add_separator()
        menu.add_command(label="Propiedades…", command=self._propiedades)
        menu.add_command(label="Información…", command=self._mostrar_info_pista, state="normal" if una else "disabled")
        menu.add_command(label="Editar etiquetas…", command=self._editar_etiquetas,
                         state="normal" if locales else "disabled")
        menu.add_command(label="Abrir carpeta contenedora", command=self._abrir_carpeta_contenedora)
        menu.add_command(label="Mostrar en Carpetas", command=self._mostrar_en_carpetas,
                         state="normal" if una else "disabled")
        menu.add_command(label="Copiar la ruta" if una else "Copiar las rutas", command=self._copiar_rutas)
        menu.add_separator()
        menu.add_command(label="Descargar letras (segundo plano)", command=self._descargar_letras_sel,
                         state="normal" if locales else "disabled")
        if self._categoria == "favoritos":
            menu.add_command(label="Quitar de favoritos", command=self._quitar_favoritos)
        else:
            menu.add_command(label="Agregar a favoritos", command=self._agregar_favoritos)
        if self._categoria == "podcasts":
            menu.add_separator()
            menu.add_command(label="Descargar episodio(s)", command=self._podcast_descargar)
            menu.add_command(label="Gestionar descargas…", command=self._podcast_gestionar_descargas)
            menu.add_command(label="Limpiar descargas escuchadas", command=self._podcast_limpiar_escuchados)
            menu.add_separator()
            menu.add_command(label="Reproducir desde el inicio", command=self._podcast_desde_inicio)
            menu.add_command(label="Marcar como escuchado", command=self._podcast_marcar_escuchado)
            menu.add_command(label="Marcar como no escuchado", command=self._podcast_marcar_no_escuchado)
        menu.add_separator()
        menu.add_command(label="Seleccionar todo", command=self._seleccionar_todo)
        return menu

    def _reproducir_a_continuacion(self):
        pistas = self._seleccionadas()
        if pistas:
            self.ctx.bus.emitir("agregar_pistas_siguiente", pistas)

    def _mostrar_info_pista(self):
        pistas = self._seleccionadas()
        if not pistas:
            return
        from modulos.info_pista import VentanaInfoPista
        VentanaInfoPista(self.ctx.raiz, self.ctx, pistas[0])

    def _descargar_letras_sel(self):
        pistas = [p for p in self._seleccionadas() if not es_url(p.get("ruta", ""))]
        if not pistas:
            return
        self.ctx.bus.emitir("prefetch_letras_pistas", pistas)
        self._estado.set(f"Descarga de letras en segundo plano: {len(pistas)} pista(s)")

    def _podcast_marcar_escuchado(self):
        for p in self._seleccionadas():
            svc_progreso.marcar_escuchado(p.get("ruta", ""), int((p.get("duracion") or 0) * 1000))
        self.refrescar()

    def _podcast_marcar_no_escuchado(self):
        for p in self._seleccionadas():
            svc_progreso.limpiar(p.get("ruta", ""))
        self.refrescar()

    def _cargar_listas_inteligentes(self):
        items = self.ctx.config.obtener("listas_inteligentes") or []
        guardadas = [it.get("nombre","") for it in items if isinstance(it, dict) and it.get("nombre")]
        auto = [it["nombre"] for it in LISTAS_INTELIGENTES_AUTO]
        nombres = auto + guardadas
        self._combo_filtros["values"] = nombres
        if self._filtro_nombre.get() not in nombres:
            self._filtro_nombre.set("")

    def _aplicar_lista_inteligente(self):
        nombre = (self._filtro_nombre.get() or "").strip()
        if not nombre:
            return
        # presets automáticos
        auto = next((it for it in LISTAS_INTELIGENTES_AUTO if it.get("nombre") == nombre), None)
        pistas = []
        try:
            if auto:
                tipo = auto.get("tipo")
                if tipo == "auto_historial":
                    hist = list(self.ctx.config.obtener("historial_reproduccion") or [])
                    vistas = set()
                    for h in hist:
                        if not isinstance(h, dict):
                            continue
                        ruta = h.get("ruta") or ""
                        if not ruta or ruta in vistas:
                            continue
                        vistas.add(ruta)
                        pistas.append({
                            "ruta": ruta,
                            "titulo": h.get("titulo") or ruta,
                            "artista": h.get("artista") or "",
                            "album": h.get("album") or "",
                            "genero": "",
                            "duracion": h.get("duracion") or 0,
                            "pista": 0, "anio": 0, "bitrate": 0, "frecuencia": 0, "canales": 0, "tamano": 0,
                        })
                elif tipo in ("auto_semana", "auto_mes"):
                    dias = 7 if tipo == "auto_semana" else 30
                    limite_tiempo = time.time() - dias * 86400
                    filas = self.ctx.db.consultar(vista="recientes", limite=LIMITE_FILAS)
                    pistas = [p for p in filas if float(p.get("agregado") or 0) >= limite_tiempo]
                elif tipo == "auto_no_escuchadas":
                    hist = list(self.ctx.config.obtener("historial_reproduccion") or [])
                    escuchadas = {h.get("ruta") for h in hist if isinstance(h, dict) and h.get("ruta")}
                    filas = self.ctx.db.consultar(limite=LIMITE_FILAS)
                    pistas = [p for p in filas if p.get("ruta") not in escuchadas][:5000]
            else:
                items = self.ctx.config.obtener("listas_inteligentes") or []
                filtro = None
                for it in items:
                    if isinstance(it, dict) and it.get("nombre") == nombre:
                        filtro = it
                        break
                if not filtro:
                    return
                pistas = self.ctx.db.consultar_inteligente(filtro, limite=5000)
        except Exception:
            log.exception("No se pudo aplicar la lista inteligente '%s'", nombre)
            pistas = []

        self._filas = list(pistas)
        self._segundos = 0.0
        hijos = self._arbol.get_children()
        if hijos:
            self._arbol.delete(*hijos)
        self._llenado_id = getattr(self, "_llenado_id", 0) + 1
        self._llenar_pistas_por_lotes(0, self._llenado_id)
        self._estado.set(f"Lista inteligente '{nombre}': {len(self._filas)} pistas")

    def _guardar_lista_inteligente(self):
        dlg = tk.Toplevel(self)
        dlg.title("Guardar lista inteligente")
        dlg.transient(self.winfo_toplevel())
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=10)
        frm.grid(row=0, column=0, sticky="nsew")
        campos = [("Nombre", "nombre"), ("Texto", "texto"), ("Artista", "artista"), ("Álbum", "album"), ("Género", "genero"), ("Año", "anio")]
        vars_ = {}
        for i, (lab, key) in enumerate(campos):
            ttk.Label(frm, text=lab + ":").grid(row=i, column=0, sticky="w", pady=2)
            v = tk.StringVar()
            if key == "texto":
                v.set(self._texto.get())
            vars_[key] = v
            ttk.Entry(frm, textvariable=v, width=36).grid(row=i, column=1, sticky="ew", pady=2)
        frm.columnconfigure(1, weight=1)
        def guardar():
            nombre = vars_["nombre"].get().strip()
            if not nombre:
                return
            item = {k: vars_[k].get().strip() for _, k in campos}
            items = [it for it in (self.ctx.config.obtener("listas_inteligentes") or []) if not (isinstance(it, dict) and it.get("nombre") == nombre)]
            items.append(item)
            items = sorted(items, key=lambda x: (x.get("nombre") or "").lower())
            self.ctx.config.establecer("listas_inteligentes", items)
            self._cargar_listas_inteligentes()
            self._filtro_nombre.set(nombre)
            dlg.destroy()
        btns = ttk.Frame(frm)
        btns.grid(row=len(campos), column=0, columnspan=2, sticky="e", pady=(8,0))
        ttk.Button(btns, text="Guardar", command=guardar).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Cancelar", command=dlg.destroy).pack(side="left")

    def _borrar_lista_inteligente(self):
        nombre = (self._filtro_nombre.get() or "").strip()
        if not nombre:
            return
        if any(it.get("nombre") == nombre for it in LISTAS_INTELIGENTES_AUTO):
            self._estado.set("Las listas inteligentes automáticas no se pueden borrar.")
            return
        items = [it for it in (self.ctx.config.obtener("listas_inteligentes") or []) if not (isinstance(it, dict) and it.get("nombre") == nombre)]
        self.ctx.config.establecer("listas_inteligentes", items)
        self._cargar_listas_inteligentes()
        self._estado.set(f"Lista inteligente eliminada: {nombre}")

    def _importar_podcasts_opml(self):
        ruta = filedialog.askopenfilename(
            title="Importar podcasts (OPML)",
            filetypes=[("OPML", "*.opml *.xml"), ("Todos", "*.*")],
            parent=self,
        )
        if not ruta:
            return
        try:
            import xml.etree.ElementTree as ET
            tree = ET.parse(ruta)
            root = tree.getroot()
            entradas = []
            for node in root.iter("outline"):
                url = (node.attrib.get("xmlUrl") or node.attrib.get("xmlurl") or node.attrib.get("url") or "").strip()
                if not url:
                    continue
                nombre = (node.attrib.get("text") or node.attrib.get("title") or node.attrib.get("name") or url).strip()
                entradas.append({"nombre": nombre, "url": url})
            if not entradas:
                messagebox.showinfo("Podcasts", "No se encontraron suscripciones en el OPML.", parent=self)
                return
            actuales = list(self.ctx.config.obtener("podcasts_fuentes") or [])
            urls = {e.get("url") for e in actuales if isinstance(e, dict)}
            agregados = 0
            for e in entradas:
                if e["url"] in urls:
                    continue
                actuales.append(e)
                urls.add(e["url"])
                agregados += 1
            self.ctx.config.establecer("podcasts_fuentes", actuales)
            self._poblar_fuentes_podcasts()
            self._estado.set(f"Podcasts importados: {agregados} nuevos")
        except Exception:
            log.exception("No se pudo importar OPML")
            messagebox.showerror("Podcasts", "No se pudo importar el archivo OPML.", parent=self)

    def _exportar_podcasts_opml(self):
        fuentes = [e for e in (self.ctx.config.obtener("podcasts_fuentes") or []) if isinstance(e, dict) and e.get("url")]
        if not fuentes:
            self._estado.set("No hay podcasts para exportar.")
            return
        ruta = filedialog.asksaveasfilename(
            title="Exportar podcasts (OPML)",
            defaultextension=".opml",
            filetypes=[("OPML", "*.opml"), ("XML", "*.xml"), ("Todos", "*.*")],
            initialfile="podcasts.opml",
            parent=self,
        )
        if not ruta:
            return
        try:
            import xml.etree.ElementTree as ET
            opml = ET.Element("opml", version="2.0")
            head = ET.SubElement(opml, "head")
            ET.SubElement(head, "title").text = "Linamp advance - Podcasts"
            body = ET.SubElement(opml, "body")
            for e in fuentes:
                attrs = {
                    "type": "rss",
                    "text": e.get("nombre") or e.get("url") or "",
                    "title": e.get("nombre") or e.get("url") or "",
                    "xmlUrl": e.get("url") or "",
                }
                ET.SubElement(body, "outline", **attrs)
            tree = ET.ElementTree(opml)
            try:
                ET.indent(tree, space="  ", level=0)
            except Exception:
                pass
            tree.write(ruta, encoding="utf-8", xml_declaration=True)
            self._estado.set(f"Podcasts exportados: {os.path.basename(ruta)}")
        except Exception:
            log.exception("No se pudo exportar OPML")
            messagebox.showerror("Podcasts", "No se pudo exportar el OPML.", parent=self)

    def _cambiar_orden_podcast(self):
        val = "viejos" if self._orden_podcast.get() == "Más viejos primero" else "nuevos"
        self.ctx.config.establecer("podcast_orden", val)
        self.refrescar()

    def _podcast_gestionar_descargas(self):
        dlg = tk.Toplevel(self)
        dlg.title("Descargas de podcasts")
        dlg.geometry("760x420")
        dlg.transient(self.winfo_toplevel())
        cols = ("titulo", "ruta")
        arbol = ttk.Treeview(dlg, columns=cols, show="headings", selectmode="extended")
        arbol.heading("titulo", text="Título")
        arbol.heading("ruta", text="Archivo local")
        arbol.column("titulo", width=320)
        arbol.column("ruta", width=420)
        arbol.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        sb = ttk.Scrollbar(dlg, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns", pady=8)
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(0, weight=1)

        mapa = {}
        def refrescar():
            arbol.delete(*arbol.get_children())
            mapa.clear()
            for i, it in enumerate(svc_descargas.listar()):
                iid = str(i)
                mapa[iid] = it
                arbol.insert("", "end", iid=iid, values=(it.get("titulo",""), it.get("ruta","")))

        def abrir_carpeta():
            carpeta = svc_descargas.DIR_DESCARGAS
            os.makedirs(carpeta, exist_ok=True)
            try:
                if sys.platform.startswith("win"):
                    os.startfile(carpeta)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", carpeta])
                else:
                    subprocess.Popen(["xdg-open", carpeta])
            except Exception:
                pass

        def eliminar_sel():
            for iid in arbol.selection():
                it = mapa.get(iid)
                if it:
                    svc_descargas.eliminar(it.get("url",""))
            refrescar()

        def limpiar_escuchados():
            n = svc_descargas.limpiar_escuchados(lambda url: svc_progreso.obtener(url))
            self._estado.set("Descargas escuchadas eliminadas: %d" % n)
            refrescar()

        btns = ttk.Frame(dlg, padding=8)
        btns.grid(row=1, column=0, columnspan=2, sticky="ew")
        ttk.Button(btns, text="Abrir carpeta", command=abrir_carpeta).pack(side="left")
        ttk.Button(btns, text="Eliminar seleccionados", command=eliminar_sel).pack(side="left", padx=(6,0))
        ttk.Button(btns, text="Limpiar escuchados", command=limpiar_escuchados).pack(side="left", padx=(6,0))
        ttk.Button(btns, text="Cerrar", command=dlg.destroy).pack(side="right")
        refrescar()

    def _podcast_auto_descargar_nuevos(self):
        if not self.ctx.config.obtener("podcast_auto_descargar"):
            return
        if self._categoria != "podcasts":
            return
        try:
            maxn = max(1, int(float(self.ctx.config.obtener("podcast_max_descargas") or 20)))
        except Exception:
            maxn = 20
        cola = getattr(self, "_cola_descargas", None)
        if cola is None:
            cola = []
            self._cola_descargas = cola
        en_cola = {it.get("url") for it in cola}
        agregados = 0
        for p in self._podcasts:
            if agregados >= maxn:
                break
            url = p.get("ruta", "")
            if not url or not es_url(url) or url in en_cola:
                continue
            if svc_descargas.ruta_local(url):
                continue
            prog = svc_progreso.obtener(url) or {}
            if prog.get("escuchado"):
                continue
            cola.append({"url": url, "titulo": p.get("titulo") or url})
            en_cola.add(url)
            agregados += 1
        if agregados:
            self._estado.set("Auto-descarga: %d episodio(s) en cola" % len(cola))
            self._iniciar_siguiente_descarga()

    def _podcast_limpiar_escuchados(self):
        n = svc_descargas.limpiar_escuchados(lambda url: svc_progreso.obtener(url))
        self._estado.set("Descargas escuchadas eliminadas: %d" % n)
        self.refrescar()

    def _podcast_descargar(self):
        pistas = self._seleccionadas()
        if not pistas:
            return
        cola = getattr(self, "_cola_descargas", None)
        if cola is None:
            cola = []
            self._cola_descargas = cola
        for p in pistas:
            url = p.get("ruta", "")
            if not url or not es_url(url):
                continue
            if svc_descargas.ruta_local(url):
                continue
            cola.append({"url": url, "titulo": p.get("titulo") or url})
        self._estado.set("Cola de descargas: %d pendiente(s)" % len(cola))
        self._iniciar_siguiente_descarga()

    def _iniciar_siguiente_descarga(self):
        if getattr(self, "_descargando_podcast", False):
            return
        cola = getattr(self, "_cola_descargas", [])
        if not cola:
            self._estado.set("Descargas completadas.")
            self.refrescar()
            return
        item = cola.pop(0)
        self._descargando_podcast = True
        self._estado.set("Descargando: %s (%d en cola)" % (item["titulo"][:60], len(cola)))
        def ok(url, destino):
            self._cola.put(("podcast_descargado", item["titulo"], destino))
        def err(url, error):
            self._cola.put(("podcast_descarga_error", item["titulo"], error))
        svc_descargas.descargar(item["url"], item["titulo"], al_terminar=ok, al_error=err)

    def _podcast_desde_inicio(self):
        pistas = self._seleccionadas()
        if not pistas:
            return
        # quitar progreso para que no reanude, pero se volverá a guardar al reproducir
        for p in pistas:
            svc_progreso.limpiar(p.get("ruta", ""))
        self.ctx.bus.emitir("agregar_pistas", pistas, True)
        self.refrescar()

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
        self._estado.set("%d agregado(s) a favoritos" % len(pistas))

    def _quitar_favoritos(self):
        pistas = self._seleccionadas()
        rutas = {p.get("ruta") for p in pistas}
        favs = [p for p in (self.ctx.config.obtener("favoritos") or []) if not (isinstance(p, dict) and p.get("ruta") in rutas)]
        self.ctx.config.establecer("favoritos", favs)
        self.refrescar()

    def _propiedades(self):
        pistas = self._seleccionadas()
        if pistas:
            dialogos.mostrar_propiedades(self, pistas)

    def _abrir_carpeta_contenedora(self):
        pistas = self._seleccionadas()
        if pistas:
            self._abrir_carpeta(os.path.dirname(pistas[0]["ruta"]))

    def _abrir_carpeta(self, carpeta):
        try:
            subprocess.Popen(["xdg-open", carpeta], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except OSError:
            log.warning("No se pudo abrir la carpeta %s (¿está instalado xdg-open?)", carpeta)

    def _mostrar_en_carpetas(self):
        pistas = self._seleccionadas()
        if len(pistas) == 1:
            self._carpeta_sel = os.path.dirname(pistas[0]["ruta"])
            self._elegir_categoria("carpetas")

    def _copiar_rutas(self):
        self._copiar("\n".join(p["ruta"] for p in self._seleccionadas()))

    def _copiar(self, texto):
        self.clipboard_clear()
        self.clipboard_append(texto)

    def _pulsar(self, evento):
        self._arrastre = None
        fila = self._arbol.identify_row(evento.y)
        if not fila or evento.state & 0x0005:  # Mayús (0x1) o Ctrl (0x4): selección normal
            return None
        conservada = fila in self._arbol.selection()
        self._arrastre = {"fila": fila, "x": evento.x_root, "y": evento.y_root,
                          "activo": False, "conservada": conservada}
        if conservada:
            return "break"  # no se pierde la selección múltiple al empezar a arrastrar
        return None

    def _arrastrar(self, evento):
        a = self._arrastre
        if a is None:
            return None
        if not a["activo"] and (abs(evento.x_root - a["x"]) > 6 or abs(evento.y_root - a["y"]) > 6):
            a["activo"] = True
            self._arbol.configure(cursor="hand2")
        return "break" if a["activo"] else None  # arrastrando no se cambia la selección

    def _soltar(self, evento):
        a, self._arrastre = self._arrastre, None
        if a is None:
            return None
        self._arbol.configure(cursor="")
        if a["activo"]:
            pistas = self._seleccionadas()
            if pistas:
                self.ctx.bus.emitir("arrastre_soltado", pistas, evento.x_root, evento.y_root)
            return "break"
        if a["conservada"]:
            self._arbol.selection_set(a["fila"])  # un clic simple deja solo esa fila
        return None

    def releer_etiquetas(self):
        """Vuelve a leer las etiquetas de TODA la biblioteca."""
        try:
            self.ctx.db.marcar_para_relectura()
        except Exception:
            log.exception("No se pudo marcar la biblioteca para relectura")
        self.iniciar_escaneo()

    def iniciar_escaneo(self):
        carpeta = self.ctx.config.obtener("carpeta_musica")
        if not carpeta:
            self._actualizar_estado()
            return
        if self._hilo is not None and self._hilo.is_alive():
            self._pendiente = True
            return
        self._hilo = threading.Thread(target=self._trabajo, args=(carpeta,),
                                      name="escaneo", daemon=True)
        self._hilo.start()

    def _trabajo(self, carpeta):
        try:
            resumen = escaneo_biblioteca.escanear(
                carpeta, self.ctx.db,
                lambda hechos, total: self._cola.put(("progreso", hechos, total)))
            self._cola.put(("fin", resumen))
        except Exception:
            log.exception("Falló el escaneo de la biblioteca")
            self._cola.put(("error",))

    def _revisar_cola(self):
        try:
            while True:
                mensaje = self._cola.get_nowait()
                if mensaje[0] == "progreso":
                    self._progreso = (mensaje[1], mensaje[2])
                    self._actualizar_estado()
                elif mensaje[0] == "radios":
                    self._radios = mensaje[1]
                    if mensaje[2]:
                        self._estado.set(mensaje[2])
                    self.refrescar()
                    if not mensaje[2]:
                        self._actualizar_estado()
                elif mensaje[0] == "radios_error":
                    self._estado.set("No se pudieron cargar las radios: %s" % mensaje[2])
                elif mensaje[0] == "podcasts":
                    self._podcasts = mensaje[1]
                    if mensaje[2]:
                        self._estado.set(mensaje[2])
                    # actualizar nombre del feed si tenemos título
                    if len(mensaje) > 4:
                        url_feed = mensaje[3] or ""
                        titulo_feed = (mensaje[4] or "").strip()
                        if url_feed and titulo_feed:
                            entradas = self._lista_podcasts()
                            cambio = False
                            for e in entradas:
                                if e["url"] == url_feed and (not e.get("nombre") or e["nombre"] == url_feed or e["nombre"].endswith('.xml') or e["nombre"].endswith('.rss')):
                                    e["nombre"] = titulo_feed
                                    cambio = True
                            if cambio:
                                self._guardar_podcasts(entradas)
                                # refrescar árbol sin recargar episodios
                                actual = self._fuente_podcast.get()
                                self._poblar_fuentes_podcasts()
                                self._fuente_podcast.set(actual)
                    self.refrescar()
                    self._podcast_auto_descargar_nuevos()
                    if not mensaje[2]:
                        self._actualizar_estado()
                elif mensaje[0] == "podcasts_error":
                    self._estado.set("No se pudo cargar el podcast: %s" % mensaje[2])
                elif mensaje[0] == "podcast_busqueda":
                    self._podcast_busq_res = (mensaje[1], None)
                elif mensaje[0] == "podcast_busqueda_error":
                    self._podcast_busq_res = ([], mensaje[2])
                elif mensaje[0] == "podcast_descargado":
                    self._descargando_podcast = False
                    self._estado.set("Descargado: %s" % (mensaje[1] or "")[:60])
                    self._iniciar_siguiente_descarga()
                elif mensaje[0] == "podcast_descarga_error":
                    self._descargando_podcast = False
                    self._estado.set("Error al descargar: %s" % (mensaje[2] or "")[:80])
                    self._iniciar_siguiente_descarga()
                elif mensaje[0] == "meta_busqueda":
                    self._meta_busqueda_res = mensaje[1]
                elif mensaje[0] == "meta_caratula":
                    self._meta_caratula_res = (mensaje[1], mensaje[2], mensaje[3])
                else:
                    self._progreso = None
                    self._escaneo_terminado(mensaje[1] if mensaje[0] == "fin" else None)
        except queue.Empty:
            pass
        self.after(200, self._revisar_cola)

    def _escaneo_terminado(self, resumen):
        if resumen is not None:
            cambios = resumen["nuevos"] + resumen["actualizados"] + resumen["eliminados"]
            if cambios:
                if self._categoria == "carpetas":
                    self._poblar_carpetas()
                self.refrescar()
                self.ctx.bus.emitir("biblioteca_actualizada", resumen)
        self._actualizar_estado()
        if self._pendiente:
            self._pendiente = False
            self.iniciar_escaneo()

    def _vigilar(self):
        try:
            if self.ctx.config.obtener("vigilar_carpeta"):
                self.iniciar_escaneo()
        except Exception:
            log.exception("Error al vigilar la carpeta")
        try:
            intervalo = max(10, int(self.ctx.config.obtener("intervalo_vigilancia_s")))
        except (TypeError, ValueError):
            intervalo = 30
        self.after(intervalo * 1000, self._vigilar)
