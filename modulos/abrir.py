"""Módulo 7 - Abrir: reproducir sin pasar por la biblioteca.

Archivos sueltos, carpetas (disco, memoria USB o carpeta de red montada), enlaces
(radios en línea, smb://, ftp://...) y listas M3U / M3U8 / PLS. Nada de esto se agrega
a la biblioteca: va directo a la lista de reproducción y empieza a sonar.
La lectura de carpetas y la descarga de listas se hacen en segundo plano para que la
ventana no se congele.
"""
import os
import queue
import threading
from tkinter import filedialog, messagebox, simpledialog
from urllib.parse import unquote, urlsplit

from nucleo import registro_errores
from nucleo.utilidades import es_url
from servicios import etiquetas, listas_reproduccion as listas

log = registro_errores.obtener("abrir")

CAMPOS_PISTA = ("ruta", "titulo", "artista", "album", "genero", "duracion", "pista", "anio")


def _pista_de_archivo(ruta):
    """Etiquetas leídas del propio archivo (no se guarda nada en la biblioteca)."""
    datos = etiquetas.leer(ruta)
    datos["ruta"] = ruta  # leer() devuelve las etiquetas, no la ruta
    return {campo: datos.get(campo, "") for campo in CAMPOS_PISTA}


def _pista_de_entrada(entrada):
    """Entrada de una lista o de un enlace -> pista de la lista de reproducción."""
    ruta = entrada["ruta"]
    if not es_url(ruta) and os.path.isfile(ruta):
        return _pista_de_archivo(ruta)  # archivo local: se leen sus etiquetas
    return {"ruta": ruta, "titulo": entrada["titulo"], "artista": "", "album": "", "genero": "",
            "duracion": entrada.get("duracion", 0.0), "pista": 0, "anio": 0}


# nombres públicos para otros módulos (por ejemplo, el explorador de red)
pista_de_archivo = _pista_de_archivo
pista_de_entrada = _pista_de_entrada


class ModuloAbrir:
    nombre = "abrir"

    def __init__(self, ctx):
        self.ctx = ctx
        self._cola = queue.Queue()
        self._hilo = None
        if ctx.raiz is not None:
            ctx.raiz.after(250, self._revisar_cola)
        ctx.bus.suscribir("abrir_externo", self.despachar)

    def despachar(self, tipo):
        """Desde los botones de la lista y del reproductor (evento «abrir_externo»)."""
        {"archivos": self.abrir_archivos, "carpeta": self.abrir_carpeta, "url": self.abrir_enlace,
         "lista": self.abrir_lista, "guardar": self.guardar_lista}.get(tipo, lambda: None)()

    # --- opciones del menú ---------------------------------------------------------
    def abrir_archivos(self):
        patrones = " ".join("*" + e for e in etiquetas.EXTENSIONES + listas.EXTENSIONES_LISTA)
        rutas = filedialog.askopenfilenames(
            parent=self.ctx.raiz, title="Abrir archivos de audio o listas",
            filetypes=[("Audio y listas", patrones), ("Todos los archivos", "*")])
        if isinstance(rutas, str):  # algunas versiones de Tk devuelven un texto
            rutas = self.ctx.raiz.tk.splitlist(rutas)
        if rutas:
            self._lanzar(self._tarea_rutas, list(rutas))

    def abrir_carpeta(self):
        ruta = filedialog.askdirectory(
            parent=self.ctx.raiz, mustexist=True,
            title="Abrir carpeta (disco, memoria USB o carpeta de red)")
        if ruta:
            self._lanzar(self._tarea_carpeta, ruta)

    def abrir_enlace(self):
        url = simpledialog.askstring(
            "Abrir enlace",
            "Dirección de una radio, un archivo o una lista (.m3u, .m3u8, .pls).\n"
            "Ejemplos: http://… · https://… · smb://servidor/recurso/archivo.mp3",
            parent=self.ctx.raiz)
        if not url or not url.strip():
            return
        url = url.strip()
        extension = os.path.splitext(urlsplit(url).path)[1].lower()
        es_archivo = extension in etiquetas.EXTENSIONES + listas.EXTENSIONES_LISTA
        if url.lower().startswith("smb://") and not es_archivo:
            # una carpeta o un servidor Samba: se explora (pide usuario y contraseña si hace falta)
            self.ctx.bus.emitir("explorar_red", url)
            return
        self._lanzar(self._tarea_enlace, url)

    def abrir_lista(self):
        patrones = " ".join("*" + e for e in listas.EXTENSIONES_LISTA)
        ruta = filedialog.askopenfilename(
            parent=self.ctx.raiz, title="Abrir lista M3U / M3U8 / PLS / XSPF",
            filetypes=[("Listas de reproducción", patrones), ("Todos los archivos", "*")])
        if ruta:
            self._lanzar(self._tarea_rutas, [ruta])

    def abrir_argumentos(self, argumentos):
        """Archivos, carpetas, listas o enlaces recibidos al arrancar el programa
        (por ejemplo con «Abrir con…» desde el administrador de archivos)."""
        entradas = [a for a in argumentos if a and a.strip() and not a.startswith("-")]
        if entradas:
            self._lanzar(self._tarea_argumentos, entradas)

    def guardar_lista(self):
        ruta = filedialog.asksaveasfilename(
            parent=self.ctx.raiz, title="Guardar la lista de reproducción", defaultextension=".m3u8",
            filetypes=[("XSPF", "*.xspf"), ("M3U8 (UTF-8)", "*.m3u8"), ("M3U", "*.m3u")])
        if ruta:
            self.ctx.bus.emitir("exportar_lista", ruta)

    # --- tareas (corren en un hilo) -------------------------------------------------
    def _tarea_rutas(self, rutas):
        pistas = []
        for ruta in rutas:
            if listas.es_lista(ruta):
                pistas.extend(_pista_de_entrada(e) for e in listas.leer_lista_archivo(ruta))
            else:
                pistas.append(_pista_de_archivo(ruta))  # lo elegido a mano se intenta siempre
        return pistas, ""

    def _tarea_carpeta(self, carpeta):
        archivos = listas.explorar_carpeta(carpeta)
        if not archivos:
            raise ValueError("No se encontraron archivos de audio en esa carpeta.")
        log.info("Abriendo %d archivos de %s", len(archivos), carpeta)
        return [_pista_de_archivo(a) for a in archivos], ""

    def _tarea_argumentos(self, entradas):
        pistas, avisos = [], []
        for crudo in entradas:
            # el administrador de archivos puede pasar file:///ruta/con%20espacios
            entrada = unquote(urlsplit(crudo).path) if crudo.lower().startswith("file://") else crudo
            try:
                if es_url(entrada):
                    encontradas, aviso = listas.resolver_enlace(entrada)
                    pistas.extend(_pista_de_entrada(e) for e in encontradas)
                    if aviso:
                        avisos.append(aviso)
                elif os.path.isdir(entrada):
                    pistas.extend(_pista_de_archivo(a) for a in listas.explorar_carpeta(entrada))
                elif listas.es_lista(entrada):
                    pistas.extend(_pista_de_entrada(e) for e in listas.leer_lista_archivo(entrada))
                elif os.path.isfile(entrada):
                    pistas.append(_pista_de_archivo(entrada))
                else:
                    avisos.append("No existe: %s" % entrada)
            except Exception as error:
                log.exception("No se pudo abrir %s", crudo)
                avisos.append("%s: %s" % (crudo, error))
        return pistas, " · ".join(avisos)

    def _tarea_enlace(self, url):
        entradas, aviso = listas.resolver_enlace(url)
        return [_pista_de_entrada(e) for e in entradas], aviso

    # --- hilo y resultados ------------------------------------------------------------
    def _lanzar(self, tarea, argumento):
        if self._hilo is not None and self._hilo.is_alive():
            messagebox.showinfo("Linamp advance",
                                "Todavía se está abriendo lo anterior. Espera un momento.",
                                parent=self.ctx.raiz)
            return None

        def trabajo():
            try:
                pistas, aviso = tarea(argumento)
                self._cola.put(("listo", pistas, aviso))
            except Exception as error:
                log.exception("No se pudo abrir %s", argumento)
                self._cola.put(("error", str(error) or error.__class__.__name__))

        self._cursor("watch")
        self._hilo = threading.Thread(target=trabajo, name="abrir", daemon=True)
        self._hilo.start()
        return self._hilo

    def _cursor(self, forma):
        if self.ctx.raiz is not None:
            self.ctx.raiz.configure(cursor=forma)

    def _revisar_cola(self):
        try:
            while True:
                mensaje = self._cola.get_nowait()
                self._cursor("")
                if mensaje[0] == "listo":
                    _, pistas, aviso = mensaje
                    if aviso:
                        log.warning(aviso)
                    if pistas:
                        # al final de la lista; la primera de lo abierto empieza a sonar
                        self.ctx.bus.emitir("agregar_pistas", pistas, True)
                    else:
                        messagebox.showinfo("Linamp advance", "No había nada que abrir.",
                                            parent=self.ctx.raiz)
                else:
                    messagebox.showwarning("Linamp advance", "No se pudo abrir:\n\n%s" % mensaje[1],
                                           parent=self.ctx.raiz)
        except queue.Empty:
            pass
        if self.ctx.raiz is not None:
            self.ctx.raiz.after(200, self._revisar_cola)
