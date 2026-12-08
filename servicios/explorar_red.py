"""Explorar la red local (Samba/SMB, SFTP, FTP...) con «gio» y gvfs, igual que un
administrador de archivos.

Por qué así: VLC no explora la red por sí solo, y gvfs ya sabe conectarse a Samba,
pedir usuario y contraseña y exponer la carpeta como una ruta normal
(/run/user/ID/gvfs/smb-share:...). Con esa ruta, el resto del programa lee etiquetas y
reproduce como con cualquier carpeta local.

Necesita: la herramienta «gio» (paquete libglib2.0-bin), gvfs-backends (Samba) y
gvfs-fuse (para tener la ruta local). La contraseña no se escribe en la línea de
comandos y no aparece en los mensajes de error; solo se guarda en disco si el usuario
marca «Guardar la contraseña» (ver credenciales_red.py).
"""
import glob
import os
import pty
import re
import select
import shutil
import socket
import subprocess
import termios
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from nucleo import registro_errores

log = registro_errores.obtener("red")

GIO = "gio"  # nombre o ruta del programa (las pruebas lo sustituyen)
RED_RAIZ = "network:///"
TIEMPO_LISTAR = 25
TIEMPO_MONTAR = 45
MAX_INTENTOS_CLAVE = 2
ESQUEMAS_CON_USUARIO = ("smb", "sftp", "ftp", "ftps", "dav", "davs")
ESQUEMAS_MONTABLES = ("smb", "sftp", "ssh", "ftp", "ftps", "dav", "davs", "nfs", "afp")

Entrada = namedtuple("Entrada", "nombre uri es_carpeta tamano")


class ErrorRed(Exception):
    pass


class FaltaGio(ErrorRed):
    pass


class CredencialesIncorrectas(ErrorRed):
    pass


class AutenticacionRequerida(ErrorRed):
    """El equipo pide usuario y contraseña y no se dieron."""


class Credenciales:
    def __init__(self, usuario="", dominio="", contrasena=""):
        self.usuario = usuario
        self.dominio = dominio
        self.contrasena = contrasena

    def __repr__(self):  # nunca muestra la contraseña
        return "Credenciales(usuario=%r, dominio=%r, contrasena=***)" % (self.usuario, self.dominio)


# --------------------------------------------------------------------- direcciones --

def normalizar_direccion(texto):
    """'\\\\servidor\\recurso' y 'servidor/recurso' -> 'smb://servidor/recurso'."""
    t = (texto or "").strip()
    if not t:
        return RED_RAIZ
    if t.startswith("\\\\"):
        return "smb://" + t.replace("\\", "/").lstrip("/")
    if t.startswith("//"):
        return "smb:" + t
    if "://" not in t:
        return "smb://" + t
    return t


def separar_usuario(texto):
    """'CASA;ana' o 'CASA\\ana' -> ('CASA', 'ana');  'ana' -> ('', 'ana')."""
    texto = (texto or "").strip()
    for separador in (";", "\\"):
        if separador in texto:
            dominio, usuario = texto.split(separador, 1)
            return dominio.strip(), usuario.strip()
    return "", texto


def host_de_uri(uri):
    return (urlsplit(uri).hostname or "").lower()


def padre_uri(uri):
    partes = urlsplit(uri)
    segmentos = [s for s in partes.path.split("/") if s]
    if not partes.netloc or not segmentos:
        return RED_RAIZ
    resto = segmentos[:-1]
    ruta = ("/" + "/".join(resto) + "/") if resto else "/"
    return urlunsplit((partes.scheme, partes.netloc, ruta, "", ""))


def aplicar_usuario(uri, credenciales):
    """Pone el usuario (y dominio) en la dirección: smb://dominio;usuario@servidor/..."""
    if not credenciales or not credenciales.usuario:
        return uri
    partes = urlsplit(uri)
    if partes.scheme not in ESQUEMAS_CON_USUARIO or not partes.netloc or "@" in partes.netloc:
        return uri
    usuario = quote(credenciales.usuario, safe="")
    if credenciales.dominio and partes.scheme == "smb":
        usuario = quote(credenciales.dominio, safe="") + ";" + usuario
    return urlunsplit((partes.scheme, "%s@%s" % (usuario, partes.netloc),
                       partes.path, partes.query, partes.fragment))


def _raiz_montaje(uri):
    """Lo que hay que montar para acceder a 'uri' (en Samba, el recurso compartido)."""
    partes = urlsplit(uri)
    segmentos = [s for s in partes.path.split("/") if s]
    ruta = ("/" + segmentos[0]) if (partes.scheme == "smb" and segmentos) else "/"
    return urlunsplit((partes.scheme, partes.netloc, ruta, "", ""))


# ------------------------------------------------------------------------- gio ------

def _localizar_gio():
    ruta = shutil.which(GIO)
    if not ruta and os.path.isabs(GIO) and os.access(GIO, os.X_OK):
        ruta = GIO
    if not ruta:
        raise FaltaGio("No se encontró la herramienta «gio». Instala el paquete libglib2.0-bin "
                       "(y gvfs-backends para Samba).")
    return ruta


def _entorno():
    # Mensajes en inglés (fáciles de reconocer) pero en UTF-8: con LC_ALL=C las tildes y
    # eñes de los nombres saldrían como «?».
    return dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="C")


def _ejecutar(args, tiempo):
    try:
        r = subprocess.run([_localizar_gio()] + args, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=tiempo,
                           env=_entorno(), encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        raise ErrorRed("Tiempo agotado: el equipo no respondió en %d segundos." % tiempo)
    return r.returncode, r.stdout, r.stderr


def _limpiar_error(texto, credenciales=None):
    if credenciales is not None and credenciales.contrasena:
        texto = texto.replace(credenciales.contrasena, "***")
    lineas = [re.sub(r"^gio:\s*", "", l.strip()) for l in texto.replace("\r", "").splitlines() if l.strip()]
    return " ".join(lineas[-3:]) or "Error desconocido"


def _analizar_listado(salida):
    """Salida de «gio list -l -u -a standard::display-name»: URI<TAB>tamaño<TAB>(tipo)<TAB>atributos."""
    entradas = []
    for linea in salida.splitlines():
        partes = linea.split("\t")
        if len(partes) < 3:
            continue
        uri, tamano, tipo = partes[0], partes[1], partes[2].strip("() ")
        atributos = "\t".join(partes[3:])
        m_nombre = re.search(r"standard::display-name=(.*?)(?=\s+standard::[\w-]+=|$)", atributos)
        m_destino = re.search(r"standard::target-uri=(\S+)", atributos)
        nombre = m_nombre.group(1).strip() if m_nombre else None
        if m_destino and tipo in ("shortcut", "mountable"):
            uri = m_destino.group(1)  # los equipos de network:/// apuntan a su dirección smb://
        if not nombre:
            nombre = unquote(uri.rstrip("/").rsplit("/", 1)[-1])
        try:
            tamano = int(tamano)
        except ValueError:
            tamano = 0
        # «shortcut» y «mountable» son los equipos y recursos de network:///
        entradas.append(Entrada(nombre, uri, tipo in ("directory", "mountable", "shortcut"), tamano))
    entradas.sort(key=lambda e: (not e.es_carpeta, e.nombre.lower()))
    return entradas


def _normalizar_montaje(uri):
    """smb://ana@Servidor/Musica/ -> smb://servidor/musica (para comparar montajes)."""
    partes = urlsplit(uri.strip())
    netloc = partes.netloc.rsplit("@", 1)[-1].lower()
    return "%s://%s%s" % (partes.scheme.lower(), netloc, unquote(partes.path).rstrip("/").lower())


def montajes_activos():
    """Direcciones de lo que ya está conectado (salida de «gio mount -l», sin depender del idioma)."""
    try:
        codigo, salida, _error = _ejecutar(["mount", "-l"], TIEMPO_LISTAR)
    except ErrorRed:
        return set()
    if codigo != 0:
        return set()
    return {_normalizar_montaje(m.group(1)) for m in re.finditer(r"->\s*(\S+)\s*$", salida, re.M)}


def esta_montado(uri):
    return _normalizar_montaje(_raiz_montaje(uri)) in montajes_activos()


def _gvfsd_instalado(esquema):
    nombre = {"smb": "gvfsd-smb", "sftp": "gvfsd-sftp", "ssh": "gvfsd-sftp", "ftp": "gvfsd-ftp",
              "dav": "gvfsd-dav", "davs": "gvfsd-dav", "nfs": "gvfsd-nfs"}.get(esquema)
    if not nombre:
        return True
    return bool(glob.glob("/usr/lib*/**/" + nombre, recursive=True) or glob.glob("/usr/libexec/" + nombre))


def _pista_instalacion(esquema):
    if _gvfsd_instalado(esquema):
        return ""
    return " (Falta el soporte de %s: instala gvfs-backends)" % esquema.upper()


def listar(uri, credenciales=None, permitir_montar=True):
    """Contenido de una carpeta o equipo de la red. Si hace falta, se conecta (monta) antes.

    Si hay que conectar NO se decide leyendo el mensaje de error: ese texto lo escribe el
    servicio gvfs de la sesión y llega en el idioma del usuario. Se mira, en cambio, qué hay
    ya conectado (gio mount -l).
    """
    esquema = urlsplit(uri).scheme.lower()
    error_montaje = None
    if permitir_montar and esquema in ESQUEMAS_MONTABLES and not esta_montado(uri):
        try:
            montar(_raiz_montaje(uri), credenciales)
        except (AutenticacionRequerida, CredencialesIncorrectas):
            raise
        except ErrorRed as error:
            error_montaje = error  # quizá ya estaba conectado por otro nombre: se comprueba al listar
    args = ["list", "-l", "-u", "-a", "standard::display-name,standard::target-uri", uri]
    codigo, salida, error = _ejecutar(args, TIEMPO_LISTAR)
    if codigo != 0:
        if error_montaje is not None:
            raise ErrorRed(str(error_montaje) + _pista_instalacion(esquema))
        raise ErrorRed(_limpiar_error(error, credenciales) + _pista_instalacion(esquema))
    return _analizar_listado(salida)


def ruta_local(uri):
    """Ruta normal (gvfs-fuse) de una carpeta o archivo ya conectado, o None."""
    try:
        codigo, salida, _error = _ejecutar(["info", "-a", "standard::name", uri], TIEMPO_LISTAR)
    except ErrorRed:
        return None
    if codigo != 0:
        return None
    for linea in salida.splitlines():
        if linea.startswith("local path:"):
            return linea.split(":", 1)[1].strip() or None
    for linea in salida.splitlines():  # etiqueta traducida: se busca la ruta de gvfs-fuse
        valor = linea.split(":", 1)[1].strip() if ":" in linea else ""
        if valor.startswith("/") and ("/gvfs/" in valor or "/.gvfs/" in valor):
            return valor
    return None


def _respuesta_a_prompt(pendiente, credenciales, intentos):
    """Qué contestar si el texto sin leer termina en una pregunta de gio (o None)."""
    ultima = pendiente.rsplit("\n", 1)[-1].strip()
    if ultima[-1:] not in (":", "]", ")", "?"):  # las preguntas de gio no terminan en salto de línea
        return None
    minuscula = ultima.lower()
    es_usuario = re.match(r"^(user|usu[aá]rio|usuario|utilisateur|benutzer|utente)\b", minuscula)
    es_dominio = re.match(r"^(domain|dom[ií]nio|dominio|domaine|dom[aä]ne)\b", minuscula)
    es_clave = re.match(r"^(password|senha|contrase[nñ]a|mot de passe|passwort|parola)\b", minuscula)
    if (es_usuario or es_dominio or es_clave) and not credenciales.usuario and not credenciales.contrasena:
        raise AutenticacionRequerida("El equipo requiere usuario y contraseña.")
    if es_usuario:
        return credenciales.usuario
    if es_dominio:
        return credenciales.dominio  # vacío = el predeterminado
    if es_clave:
        intentos["clave"] += 1
        if intentos["clave"] > MAX_INTENTOS_CLAVE:
            raise CredencialesIncorrectas("Usuario o contraseña incorrectos.")
        return credenciales.contrasena
    if re.match(r"^(anonymous|an[oô]nimo|anonyme|anonym)\b", minuscula):
        return "y" if not credenciales.usuario and not credenciales.contrasena else "n"
    return None


def montar(uri, credenciales=None, tiempo=TIEMPO_MONTAR):
    """Conecta con el recurso compartido, respondiendo a las preguntas de gio (usuario,
    dominio, contraseña) mediante un pseudoterminal. No deja la contraseña en ningún sitio."""
    credenciales = credenciales or Credenciales()
    exe = _localizar_gio()
    maestro, esclavo = pty.openpty()
    atributos = termios.tcgetattr(esclavo)
    atributos[3] &= ~termios.ECHO  # lo que escribimos no vuelve a aparecer en la salida
    termios.tcsetattr(esclavo, termios.TCSANOW, atributos)
    proceso = subprocess.Popen([exe, "mount", uri], stdin=esclavo, stdout=esclavo, stderr=esclavo,
                               env=_entorno(), close_fds=True, start_new_session=True)
    os.close(esclavo)
    salida, leido = "", 0
    intentos = {"clave": 0}
    limite = time.monotonic() + tiempo
    try:
        while True:
            restante = limite - time.monotonic()
            if restante <= 0:
                raise ErrorRed("Tiempo agotado al conectar con el equipo (%d s)." % tiempo)
            listos, _, _ = select.select([maestro], [], [], min(0.2, restante))
            if listos:
                try:
                    datos = os.read(maestro, 4096)
                except OSError:  # EIO: el proceso cerró su extremo
                    datos = b""
                if not datos:
                    break
                salida += datos.decode("utf-8", "replace")
                respuesta = _respuesta_a_prompt(salida[leido:], credenciales, intentos)
                if respuesta is not None:
                    os.write(maestro, (respuesta + "\n").encode("utf-8"))
                    leido = len(salida)
            elif proceso.poll() is not None:
                break
        codigo = proceso.wait(timeout=5)
    finally:
        os.close(maestro)
        if proceso.poll() is None:
            proceso.kill()
            proceso.wait()
    if codigo != 0 and "already mounted" not in salida.lower():
        raise ErrorRed(_limpiar_error(salida, credenciales))


# --------------------------------------------------------------------- descubrir ----

def direccion_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no envía nada: solo averigua la interfaz de salida
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def hosts_de_subred(ip):
    base = ip.rsplit(".", 1)[0]
    return ["%s.%d" % (base, i) for i in range(1, 255) if "%s.%d" % (base, i) != ip]


def sondear(hosts, puerto=445, tiempo=0.5, hilos=64):
    """Direcciones de la lista que aceptan conexiones en el puerto (445 = Samba)."""
    def probar(host):
        try:
            with socket.create_connection((host, puerto), timeout=tiempo):
                return host
        except OSError:
            return None
    with ThreadPoolExecutor(max_workers=hilos) as pool:
        abiertos = [h for h in pool.map(probar, hosts) if h]
    return sorted(abiertos, key=lambda ip: tuple(int(p) for p in ip.split(".")))


def _nombres(ips, espera=4):
    pool = ThreadPoolExecutor(max_workers=8)
    futuros = {pool.submit(socket.gethostbyaddr, ip): ip for ip in ips}
    hechos, _ = wait(futuros, timeout=espera)
    nombres = {}
    for futuro in hechos:
        try:
            nombres[futuros[futuro]] = futuro.result()[0]
        except Exception:
            pass
    pool.shutdown(wait=False)
    return nombres


def descubrir_equipos(escanear=True):
    """Equipos que ve gvfs (network:///) más los que responden en el puerto 445 de tu subred."""
    encontrados, vistos = [], set()
    try:
        for e in listar(RED_RAIZ, permitir_montar=False):
            encontrados.append(e)
            vistos.add(e.uri)
    except ErrorRed as error:
        log.info("gvfs no lista network:///: %s", error)
    if escanear:
        ip = direccion_local()
        if ip:
            ips = sondear(hosts_de_subred(ip))
            nombres = _nombres(ips) if ips else {}
            for host in ips:
                uri = "smb://%s/" % host
                if uri not in vistos:
                    nombre = "%s (%s)" % (nombres[host], host) if host in nombres else host
                    encontrados.append(Entrada(nombre, uri, True, 0))
    return encontrados
