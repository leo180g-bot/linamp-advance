"""Módulo 8 - Red local: explorar equipos y carpetas compartidas (Samba/SMB, SFTP...).

Ventana tipo administrador de archivos: busca equipos en la red, pide usuario y
contraseña cuando hace falta, deja entrar a las carpetas y agrega canciones o carpetas
enteras a la lista de reproducción SIN pasar por la biblioteca.
La conexión la hace gvfs (servicios/explorar_red.py).

Dos entradas en el menú Archivo: "Explorar red local…" (ver los equipos) y "Conectar a
recurso SMB…" (escribir la dirección). Si el equipo exige autenticación aparece el cuadro
"Se requiere autenticación SMB" (usuario o DOMINIO;usuario, contraseña y, si se quiere,
guardar la contraseña). El usuario y el dominio se recuerdan; la contraseña solo se guarda
si se marca la casilla, en un archivo privado (servicios/credenciales_red.py).
"""
import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from urllib.parse import unquote

from nucleo import registro_errores
from nucleo.utilidades import formato_bytes
from modulos.abrir import pista_de_archivo, pista_de_entrada
from servicios import credenciales_red, etiquetas, explorar_red, listas_reproduccion as listas

log = registro_errores.obtener("red")


def _es_audio(nombre):
    return os.path.splitext(nombre)[1].lower() in etiquetas.EXTENSIONES


def pedir_autenticacion(padre, equipo, usuario="", aviso=""):
    """Cuadro «Se requiere autenticación SMB».

    Devuelve (usuario, contraseña, guardar) o None si se cancela. El usuario puede escribirse
    con el dominio: DOMINIO;usuario.
    """
    ventana = tk.Toplevel(padre)
    ventana.title("Se requiere autenticación SMB")
    ventana.resizable(False, False)
    ventana.transient(padre)
    resultado = {"valor": None}
    marco = ttk.Frame(ventana, padding=14)
    marco.grid()
    if aviso:
        ttk.Label(marco, text=aviso, foreground="#e5534b").grid(row=0, column=0, columnspan=2, sticky="w")
    ttk.Label(marco, justify="left", wraplength=480, text=(
        "El equipo (%s) al que intentas conectarte requiere autenticación.\n"
        "Escribe un usuario (idealmente con el dominio, con el formato DOMINIO;usuario) y una "
        "contraseña." % equipo)).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 10))
    var_usuario, var_clave, var_guardar = tk.StringVar(value=usuario), tk.StringVar(), tk.BooleanVar(value=False)
    ttk.Label(marco, text="Usuario").grid(row=2, column=0, sticky="w", pady=3)
    campo_usuario = ttk.Entry(marco, textvariable=var_usuario, width=38)
    campo_usuario.grid(row=2, column=1, sticky="ew", padx=(10, 0))
    ttk.Label(marco, text="Contraseña").grid(row=3, column=0, sticky="w", pady=3)
    campo_clave = ttk.Entry(marco, textvariable=var_clave, show="•", width=38)
    campo_clave.grid(row=3, column=1, sticky="ew", padx=(10, 0))
    ttk.Checkbutton(marco, text="Guardar la contraseña (sin cifrar, solo legible por tu usuario)",
                    variable=var_guardar).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))

    def aceptar(evento=None):
        resultado["valor"] = (var_usuario.get().strip(), var_clave.get(), bool(var_guardar.get()))
        ventana.destroy()

    def cancelar(evento=None):
        ventana.destroy()

    botones = ttk.Frame(marco)
    botones.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
    ttk.Button(botones, text="Aceptar", command=aceptar).pack(side="left", padx=(0, 6))
    ttk.Button(botones, text="Cancelar", command=cancelar).pack(side="left")
    ventana.protocol("WM_DELETE_WINDOW", cancelar)
    ventana.bind("<Return>", aceptar)
    ventana.bind("<Escape>", cancelar)
    (campo_clave if usuario else campo_usuario).focus_set()
    ventana.grab_set()
    padre.wait_window(ventana)
    return resultado["valor"]


class ModuloRed:
    nombre = "red"

    def __init__(self, ctx, servicio=explorar_red):
        self.ctx = ctx
        self._srv = servicio
        self._ventana = None
        self._cola = queue.Queue()
        self._hilo = None
        self._entradas = []
        self._uri_actual = ""
        self._guardar_pendiente = {}  # equipo -> credenciales por guardar cuando la conexión salga bien
        ctx.bus.suscribir("explorar_red", self.mostrar)
        ctx.bus.suscribir("conectar_smb", self.conectar_smb)
        if ctx.raiz is not None:
            ctx.raiz.after(250, self._revisar_cola)

    # --- ventana ------------------------------------------------------------------------
    def mostrar(self, url=None):
        if self._ventana is None:
            self._construir()
            primera = True
        else:
            primera = False
            self._ventana.lift()
        if url:
            self._direccion.set(url)
            self.ir()
        elif primera:
            self._direccion.set(self.ctx.config.obtener("red_direccion") or self._srv.RED_RAIZ)
            self.ir()

    def conectar_smb(self):
        """Opción independiente del menú: escribir la dirección de un equipo o recurso SMB.
        Si necesita autenticación, aparece el cuadro de usuario y contraseña."""
        texto = self._pedir_direccion(self.ctx.config.obtener("red_direccion") or "")
        if texto and texto.strip():
            self.mostrar(texto.strip())

    def _pedir_direccion(self, inicial):
        from tkinter import simpledialog
        if inicial.startswith("network:"):
            inicial = ""
        return simpledialog.askstring(
            "Conectar a recurso SMB",
            "Dirección del equipo o del recurso compartido.\n"
            "Ejemplos: 192.168.68.120 · smb://servidor/musica · \\\\servidor\\musica",
            initialvalue=inicial, parent=self.ctx.raiz)

    def _pedir_credenciales(self, equipo, usuario, aviso):
        return pedir_autenticacion(self._ventana or self.ctx.raiz, equipo, usuario, aviso)

    def _confirmar(self, texto):
        return messagebox.askyesno("Red local", texto, parent=self._ventana)

    def _construir(self):
        cfg = self.ctx.config
        v = tk.Toplevel(self.ctx.raiz)
        v.title("Explorar red local")
        v.geometry("720x480")
        v.protocol("WM_DELETE_WINDOW", self._cerrar)
        self._ventana = v
        v.columnconfigure(0, weight=1)
        v.rowconfigure(2, weight=1)

        arriba = ttk.Frame(v)
        arriba.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 2))
        arriba.columnconfigure(1, weight=1)
        ttk.Label(arriba, text="Dirección:").grid(row=0, column=0, padx=(0, 4))
        self._direccion = tk.StringVar()
        entrada = ttk.Entry(arriba, textvariable=self._direccion)
        entrada.grid(row=0, column=1, sticky="ew")
        entrada.bind("<Return>", lambda e: self.ir())
        ttk.Button(arriba, text="Ir", command=self.ir).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(arriba, text="Subir", command=self.subir).grid(row=0, column=3, padx=(4, 0))
        ttk.Button(arriba, text="Buscar equipos", command=self.buscar_equipos).grid(
            row=0, column=4, padx=(4, 0))

        cred = ttk.Frame(v)
        cred.grid(row=1, column=0, sticky="ew", padx=8, pady=2)
        self._usuario = tk.StringVar(value=cfg.obtener("red_usuario") or "")
        self._dominio = tk.StringVar(value=cfg.obtener("red_dominio") or "")
        self._clave = tk.StringVar()
        for columna, (texto, variable, oculto, ancho) in enumerate((
                ("Usuario o DOMINIO;usuario:", self._usuario, False, 18), ("Contraseña:", self._clave, True, 16),
                ("Dominio:", self._dominio, False, 10))):
            ttk.Label(cred, text=texto).grid(row=0, column=2 * columna, padx=(0 if columna == 0 else 10, 4))
            campo = ttk.Entry(cred, textvariable=variable, width=ancho, show="•" if oculto else "")
            campo.grid(row=0, column=2 * columna + 1)
            campo.bind("<Return>", lambda e: self.ir())

        marco = ttk.Frame(v)
        marco.grid(row=2, column=0, sticky="nsew", padx=8, pady=4)
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        self._arbol = ttk.Treeview(marco, columns=("nombre", "tipo", "tamano"), show="headings",
                                   selectmode="extended")
        for clave, texto, ancho, ancla in (("nombre", "Nombre", 360, "w"), ("tipo", "Tipo", 90, "w"),
                                           ("tamano", "Tamaño", 90, "e")):
            self._arbol.heading(clave, text=texto)
            self._arbol.column(clave, width=ancho, anchor=ancla, stretch=clave == "nombre")
        barra = ttk.Scrollbar(marco, orient="vertical", command=self._arbol.yview)
        self._arbol.configure(yscrollcommand=barra.set)
        self._arbol.grid(row=0, column=0, sticky="nsew")
        barra.grid(row=0, column=1, sticky="ns")
        self._arbol.bind("<Double-1>", self._doble_clic)

        pie = ttk.Frame(v)
        pie.grid(row=3, column=0, sticky="ew", padx=8, pady=(2, 8))
        pie.columnconfigure(3, weight=1)
        ttk.Button(pie, text="Reproducir", command=lambda: self.agregar(True)).grid(row=0, column=0)
        ttk.Button(pie, text="Agregar a la lista", command=lambda: self.agregar(False)).grid(
            row=0, column=1, padx=6)
        ttk.Button(pie, text="Olvidar contraseñas", command=self._olvidar_guardadas).grid(
            row=0, column=2, padx=(0, 6))
        ttk.Button(pie, text="Cerrar", command=self._cerrar).grid(row=0, column=4)
        self._estado = tk.StringVar(value="")
        ttk.Label(pie, textvariable=self._estado, style="Suave.TLabel", anchor="e").grid(
            row=0, column=3, sticky="e", padx=(10, 0))

    def _cerrar(self):
        if self._ventana is not None:
            self._ventana.destroy()
        self._ventana = None

    # --- acciones -------------------------------------------------------------------------
    def _credenciales(self):
        dominio, usuario = self._srv.separar_usuario(self._usuario.get())  # acepta DOMINIO;usuario
        return self._srv.Credenciales(usuario, dominio or self._dominio.get().strip(), self._clave.get())

    def _usar_guardadas(self, equipo):
        """Si no se escribió usuario y hay una contraseña guardada para este equipo, se usa."""
        if not equipo or self._usuario.get().strip():
            return
        guardadas = credenciales_red.cargar(equipo)
        if guardadas:
            self._usuario.set(guardadas[0])
            self._dominio.set(guardadas[1])
            self._clave.set(guardadas[2])
            self._estado.set("Usando la contraseña guardada para %s…" % equipo)

    def _olvidar_guardadas(self):
        if self._confirmar("¿Olvidar todas las contraseñas de red guardadas?"):
            credenciales_red.olvidar_todo()
            self._guardar_pendiente.clear()
            self._estado.set("Se olvidaron las contraseñas guardadas.")

    def ir(self, uri=None):
        destino = self._srv.normalizar_direccion(uri if uri is not None else self._direccion.get())
        self._usar_guardadas(self._srv.host_de_uri(destino))
        cred = self._credenciales()
        self.ctx.config.establecer_varios({"red_usuario": cred.usuario, "red_dominio": cred.dominio})
        self._lanzar(self._tarea_listar, destino, cred)

    def subir(self):
        self.ir(self._srv.padre_uri(self._uri_actual or self._srv.RED_RAIZ))

    def buscar_equipos(self):
        self._lanzar(self._tarea_equipos)

    def _doble_clic(self, evento):
        fila = self._arbol.identify_row(evento.y)
        if not fila:
            return
        entrada = self._entradas[int(fila)]
        if entrada.es_carpeta:
            self.ir(entrada.uri)
        else:
            self._lanzar(self._tarea_agregar, [entrada], self._credenciales(), True)

    def agregar(self, reproducir):
        seleccion = [self._entradas[int(i)] for i in self._arbol.selection()]
        if not seleccion:  # sin selección: la música de la carpeta que se está viendo
            seleccion = [e for e in self._entradas if not e.es_carpeta and _es_audio(e.nombre)]
        if not seleccion:
            self._estado.set("No hay nada seleccionado.")
            return
        self._lanzar(self._tarea_agregar, seleccion, self._credenciales(), reproducir)

    # --- tareas en segundo plano --------------------------------------------------------------
    def _lanzar(self, tarea, *argumentos):
        if self._hilo is not None and self._hilo.is_alive():
            self._hilo.join(0.5)  # puede estar terminando justo ahora
            if self._hilo.is_alive():
                self._estado.set("Espera a que termine la operación en curso…")
                return
        self._estado.set("Trabajando…")

        def trabajo():
            try:
                self._cola.put(tarea(*argumentos))
            except Exception as error:
                if not isinstance(error, self._srv.ErrorRed):
                    log.exception("Error inesperado en la red local")
                self._cola.put(("error", str(error) or error.__class__.__name__))

        self._hilo = threading.Thread(target=trabajo, name="red", daemon=True)
        self._hilo.start()

    def _tarea_listar(self, uri, cred):
        uri_con_usuario = self._srv.aplicar_usuario(uri, cred)
        try:
            entradas = self._srv.listar(uri_con_usuario, cred)
        except self._srv.AutenticacionRequerida:
            return ("autenticacion", uri, "")
        except self._srv.CredencialesIncorrectas as error:
            return ("autenticacion", uri, str(error))
        return ("lista", uri_con_usuario, entradas)

    def _tarea_equipos(self):
        return ("lista", self._srv.RED_RAIZ, self._srv.descubrir_equipos())

    def _tarea_agregar(self, entradas, cred, reproducir):
        pistas, avisos, rutas_padre = [], [], {}
        for e in entradas:
            try:
                if e.es_carpeta:
                    local = self._srv.ruta_local(e.uri)
                    if not local:
                        avisos.append("%s: no se pudo obtener la ruta local (¿está instalado gvfs-fuse?)" % e.nombre)
                        continue
                    archivos = listas.explorar_carpeta(local)
                    if not archivos:
                        avisos.append("%s: sin archivos de audio" % e.nombre)
                    pistas.extend(pista_de_archivo(a) for a in archivos)
                    continue
                nombre = unquote(e.uri.rstrip("/").rsplit("/", 1)[-1])
                if not (_es_audio(nombre) or listas.es_lista(nombre)):
                    continue
                padre = self._srv.padre_uri(e.uri)
                if padre not in rutas_padre:
                    rutas_padre[padre] = self._srv.ruta_local(padre)
                if not rutas_padre[padre]:
                    avisos.append("%s: no se pudo obtener la ruta local (¿está instalado gvfs-fuse?)" % nombre)
                    continue
                ruta = os.path.join(rutas_padre[padre], nombre)
                if listas.es_lista(nombre):
                    pistas.extend(pista_de_entrada(x) for x in listas.leer_lista_archivo(ruta))
                else:
                    pistas.append(pista_de_archivo(ruta))
            except Exception as error:
                log.warning("No se pudo agregar %s: %s", e.nombre, error)
                avisos.append("%s: %s" % (e.nombre, error))
        return ("pistas", pistas, " · ".join(avisos), reproducir)

    # --- resultados en la ventana ---------------------------------------------------------------
    def _revisar_cola(self):
        try:
            while True:
                self._resultado(self._cola.get_nowait())
        except queue.Empty:
            pass
        if self.ctx.raiz is not None:
            self.ctx.raiz.after(200, self._revisar_cola)

    def _resultado(self, mensaje):
        tipo = mensaje[0]
        if tipo == "lista":
            self._mostrar_lista(mensaje[1], mensaje[2])
            self._guardar_si_se_pidio(mensaje[1])
        elif tipo == "autenticacion":
            self._autenticar(mensaje[1], mensaje[2])
        elif tipo == "pistas":
            _tipo, pistas, aviso, reproducir = mensaje
            if pistas:
                log.info("Red local: %d pistas agregadas", len(pistas))
                self._estado.set("%d pistas agregadas a la lista." % len(pistas))
                self.ctx.bus.emitir("agregar_pistas", pistas, reproducir)
            else:
                self._estado.set("No se encontró música en la selección.")
            if aviso:
                self._avisar(aviso)
        elif tipo == "error":
            log.warning("Red local: %s", mensaje[1])
            self._estado.set(mensaje[1])
            self._avisar(mensaje[1])

    def _autenticar(self, uri, aviso):
        """El equipo pidió autenticación: se muestra el cuadro y se vuelve a intentar."""
        equipo = self._srv.host_de_uri(uri) or uri
        usuario = self._usuario.get().strip()
        if usuario and self._dominio.get().strip():
            usuario = "%s;%s" % (self._dominio.get().strip(), usuario)
        datos = self._pedir_credenciales(equipo, usuario, aviso)
        if datos is None:
            self._estado.set("Conexión cancelada.")
            return
        texto_usuario, clave, guardar = datos
        dominio, usuario = self._srv.separar_usuario(texto_usuario)
        self._usuario.set(usuario)
        self._dominio.set(dominio)
        self._clave.set(clave)
        if guardar:
            self._guardar_pendiente[equipo] = (usuario, dominio, clave)  # se guarda si la conexión sale bien
        else:
            self._guardar_pendiente.pop(equipo, None)
        self.ir(uri)

    def _guardar_si_se_pidio(self, uri):
        equipo = self._srv.host_de_uri(uri)
        pendiente = self._guardar_pendiente.pop(equipo, None)
        if pendiente and credenciales_red.guardar(equipo, *pendiente):
            log.info("Contraseña de %s guardada", equipo)  # sin mostrar la contraseña
            self._estado.set("Conectado. Contraseña guardada para %s." % equipo)

    def _mostrar_lista(self, uri, entradas):
        self._uri_actual = uri
        self._entradas = entradas
        if self._ventana is None:
            return
        self._direccion.set(uri)
        self.ctx.config.establecer("red_direccion", uri)
        hijos = self._arbol.get_children()
        if hijos:
            self._arbol.delete(*hijos)
        for i, e in enumerate(entradas):
            self._arbol.insert("", "end", iid=str(i), values=(
                e.nombre, "Carpeta" if e.es_carpeta else "Archivo",
                "" if e.es_carpeta else formato_bytes(e.tamano)))
        self._estado.set("%d elementos" % len(entradas) if entradas else "Vacío")

    def _avisar(self, texto):
        messagebox.showwarning("Red local", texto, parent=self._ventana)
