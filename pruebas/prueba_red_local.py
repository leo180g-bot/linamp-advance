"""Pruebas del explorador de red local:
 - funciones de direcciones y de análisis (puras);
 - «gio» real sobre carpetas locales (formato de salida real);
 - conexión con usuario y contraseña contra un «gio» FALSO que imita las preguntas de gio mount;
 - búsqueda de equipos con un puerto local;
 - la ventana (tkinter falso) con un servicio de red falso.
Ejecutar:  python3 pruebas/prueba_red_local.py
No prueba una red Samba real."""
import os
import shutil
import socket
import stat
import sys
import tempfile
import time
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso  # noqa: E402

tk_falso.instalar()

from modulos import red_local  # noqa: E402
from modulos.red_local import ModuloRed  # noqa: E402
from nucleo.configuracion import Configuracion  # noqa: E402
from nucleo.contexto import Contexto  # noqa: E402
from nucleo.eventos import BusEventos  # noqa: E402
from nucleo import rutas  # noqa: E402
from servicios import credenciales_red, explorar_red as R  # noqa: E402

GIO_FALSO = r'''#!/usr/bin/env python3
import os, sys, time
marca = os.environ["GIO_FALSO_MARCA"]
usuario_ok, clave_ok = "ana", "s3creta"
a = sys.argv[1:]

def pregunta(texto):
    sys.stdout.write(texto); sys.stdout.flush()
    return sys.stdin.readline().rstrip("\n")

if a[0] == "mount" and a[1:2] == ["-l"]:
    if os.path.exists(marca) and not os.environ.get("GIO_FALSO_MOUNTL_VACIO"):
        print("Mount(0): musica en servidor -> smb://servidor/musica/")
    sys.exit(0)
if a[0] == "mount":
    open(os.environ.get("GIO_FALSO_LOG", os.devnull), "a").write("mount\n")
    if os.environ.get("GIO_FALSO_MONTAJE_FALLA"):
        print("Error mounting location: Failed to mount Windows share: Connection refused")
        sys.exit(2)
    if os.environ.get("GIO_FALSO_MOUNTL_VACIO") and os.path.exists(marca):
        print("Erro ao montar a localiza\u00e7\u00e3o: j\u00e1 montado")
        sys.exit(2)
    if os.environ.get("GIO_FALSO_LENTO"):
        time.sleep(30)
    print("Authentication Required")
    print("Enter user and password for share \u201cmusica\u201d on \u201cservidor\u201d:")
    if os.environ.get("GIO_FALSO_ANONIMO"):
        if pregunta("Anonymous? (y/n) ").strip() == "y":
            open(marca, "w").write("anonimo")
            sys.exit(0)
    while True:
        usuario = pregunta("User [pepe]: ") or "pepe"
        dominio = pregunta("Domain [WORKGROUP]: ") or "WORKGROUP"
        clave = pregunta("Password: ")
        print()
        if usuario == usuario_ok and clave == clave_ok:
            open(marca, "w").write("%s;%s" % (dominio, usuario))
            sys.exit(0)
        if os.environ.get("GIO_FALSO_SIN_REINTENTO"):
            print("Error mounting location: Failed to mount Windows share")
            sys.exit(2)
elif a[0] == "list":
    uri = a[-1]
    if not os.path.exists(marca):
        sys.stderr.write("gio: %s: A localiza\u00e7\u00e3o especificada n\u00e3o est\u00e1 montada\n" % uri); sys.exit(2)
    print("smb://servidor/musica/Album%20A\t0\t(directory)\tstandard::display-name=Album A")
    print("smb://servidor/musica/tema.mp3\t2048\t(regular)\tstandard::display-name=tema.mp3")
    print("smb://servidor/musica/foto.jpg\t100\t(regular)\tstandard::display-name=foto.jpg")
elif a[0] == "info":
    print("uri: " + a[-1])
    print("local path: " + os.environ["GIO_FALSO_LOCAL"])
'''


def main():
    temporal = tempfile.mkdtemp()
    original_gio = R.GIO
    try:
        rutas.RUTA_REDES = os.path.join(temporal, "redes.json")

        # ---------------- usuario con dominio y equipo ----------------
        assert R.separar_usuario("CASA;ana") == ("CASA", "ana")
        assert R.separar_usuario("CASA\\ana") == ("CASA", "ana")
        assert R.separar_usuario("  ana ") == ("", "ana") and R.separar_usuario("") == ("", "")
        assert R.separar_usuario(" CASA ; ana ") == ("CASA", "ana")
        assert R.host_de_uri("smb://ana@192.168.68.120/musica") == "192.168.68.120"
        assert R.host_de_uri("smb://CASA;ana@NAS/m") == "nas" and R.host_de_uri("network:///") == ""

        # ---------------- contraseñas guardadas (archivo privado) ----------------
        assert credenciales_red.cargar("nas") is None and credenciales_red.equipos_guardados() == []
        assert credenciales_red.guardar("NAS", "ana", "CASA", "clave ñ ✓")
        assert stat.S_IMODE(os.stat(rutas.RUTA_REDES).st_mode) == 0o600           # solo tu usuario puede leerlo
        assert credenciales_red.cargar("nas") == ("ana", "CASA", "clave ñ ✓")     # no distingue mayúsculas, admite Unicode
        credenciales_red.guardar("otro", "luis", "", "x")
        credenciales_red.guardar("nas", "ana", "", "nueva")                       # se reemplaza
        assert credenciales_red.cargar("NAS") == ("ana", "", "nueva")
        assert credenciales_red.equipos_guardados() == ["nas", "otro"]
        credenciales_red.olvidar("nas")
        assert credenciales_red.cargar("nas") is None and credenciales_red.cargar("otro") is not None
        assert not os.path.exists(rutas.RUTA_REDES + ".tmp")
        open(rutas.RUTA_REDES, "w").write("{{{ roto")
        assert credenciales_red.cargar("otro") is None                              # archivo dañado: se ignora
        assert credenciales_red.guardar("a", "u", "", "p")                          # y se puede volver a escribir
        assert not credenciales_red.guardar("", "u", "", "p")
        credenciales_red.olvidar_todo()
        credenciales_red.olvidar_todo()                                             # no falla si no existe
        assert not os.path.exists(rutas.RUTA_REDES)

        # ---------------- direcciones ----------------
        assert R.normalizar_direccion("") == "network:///"
        assert R.normalizar_direccion("  ") == "network:///"
        assert R.normalizar_direccion("\\\\nas\\musica\\Rock") == "smb://nas/musica/Rock"
        assert R.normalizar_direccion("//nas/musica") == "smb://nas/musica"
        assert R.normalizar_direccion("nas/musica") == "smb://nas/musica"
        assert R.normalizar_direccion("sftp://u@host/x") == "sftp://u@host/x"
        assert R.padre_uri("smb://nas/musica/Rock/Disco") == "smb://nas/musica/Rock/"
        assert R.padre_uri("smb://nas/musica/Rock/") == "smb://nas/musica/"
        assert R.padre_uri("smb://nas/musica") == "smb://nas/"
        assert R.padre_uri("smb://nas/") == "network:///" and R.padre_uri("network:///") == "network:///"
        c = R.Credenciales("ana", "CASA", "s3creta")
        assert "s3creta" not in repr(c)
        assert R.aplicar_usuario("smb://nas/musica", c) == "smb://CASA;ana@nas/musica"
        assert R.aplicar_usuario("smb://nas/musica", R.Credenciales("ana")) == "smb://ana@nas/musica"
        assert R.aplicar_usuario("smb://nas", R.Credenciales("ana")) == "smb://ana@nas"
        assert R.aplicar_usuario("smb://x@nas/musica", c) == "smb://x@nas/musica"      # ya tiene usuario
        assert R.aplicar_usuario("network:///", c) == "network:///"                     # no aplica
        assert R.aplicar_usuario("smb://nas/m", R.Credenciales("a b@c")) == "smb://a%20b%40c@nas/m"
        assert R.aplicar_usuario("smb://nas/m", None) == "smb://nas/m"
        assert R._raiz_montaje("smb://nas/musica/Rock/Disco") == "smb://nas/musica"
        assert R._raiz_montaje("smb://nas/") == "smb://nas/"
        assert R._raiz_montaje("sftp://u@host/a/b") == "sftp://u@host/"

        # ---------------- análisis de la salida de gio ----------------
        salida = ("smb://nas/m/b.mp3\t2048\t(regular)\tstandard::display-name=b.mp3\n"
                  "smb://nas/m/Zeta\t0\t(directory)\tstandard::display-name=Zeta\n"
                  "smb://nas/m/alfa%20uno\t0\t(directory)\n"
                  "network:///srv\t0\t(shortcut)\tstandard::display-name=Servidor\n"
                  "linea rara\n")
        e = R._analizar_listado(salida)
        assert [(x.nombre, x.es_carpeta) for x in e] == [
            ("alfa uno", True), ("Servidor", True), ("Zeta", True), ("b.mp3", False)], e
        assert e[-1].tamano == 2048
        # equipos de network:/// : el destino real (smb://...) y nombres con espacios
        e2 = R._analizar_listado("network:///srv\t0\t(shortcut)\tstandard::display-name=Servidor de Casa standard::target-uri=smb://srv/\n"
                                 "network:///otro\t0\t(mountable)\tstandard::display-name=Otro standard::target-uri=\n"
                                 "smb://nas/m/Mi%20Disco\t0\t(directory)\tstandard::display-name=Mi Disco\n")
        assert [(x.nombre, x.uri) for x in e2] == [("Mi Disco", "smb://nas/m/Mi%20Disco"), ("Otro", "network:///otro"),
                                                   ("Servidor de Casa", "smb://srv/")], e2
        assert R._limpiar_error("gio: x: Failed\ngio: clave s3creta mala\n", c) == "x: Failed clave *** mala"
        assert R._limpiar_error("") == "Error desconocido"

        # ---------------- gio REAL sobre carpetas locales ----------------
        if shutil.which("gio"):
            R.GIO = "gio"
            base = os.path.join(temporal, "red")
            os.makedirs(os.path.join(base, "Álbum uno"))
            for n in ("tema 1.mp3", "notas.txt"):
                open(os.path.join(base, n), "wb").close()
            uri = "file://" + base
            ent = R.listar(uri)
            assert [(x.nombre, x.es_carpeta) for x in ent] == [("Álbum uno", True), ("notas.txt", False), ("tema 1.mp3", False)], ent
            assert R.ruta_local(ent[0].uri) == os.path.join(base, "Álbum uno")
            assert R.ruta_local(uri + "/no_existe") is None
            try:
                R.listar(uri + "/no_existe")
                raise AssertionError("debía fallar")
            except R.ErrorRed as error:
                assert "No such file" in str(error), error

        # ---------------- gio sin instalar ----------------
        R.GIO = "gio_que_no_existe"
        try:
            R.listar("smb://nas/")
            raise AssertionError("debía fallar")
        except R.FaltaGio as error:
            assert "libglib2.0-bin" in str(error)

        # ---------------- conexión con usuario y contraseña (gio falso) ----------------
        falso = os.path.join(temporal, "gio")
        open(falso, "w", encoding="utf-8").write(GIO_FALSO)
        os.chmod(falso, os.stat(falso).st_mode | stat.S_IEXEC)
        marca = os.path.join(temporal, "montado")
        os.environ["GIO_FALSO_MARCA"] = marca
        os.environ["GIO_FALSO_LOCAL"] = "/run/user/1000/gvfs/smb-share:server=servidor,share=musica"
        R.GIO = falso

        # sin conectar todavía: listar monta solo, contesta usuario/dominio/contraseña y vuelve a listar
        assert not os.path.exists(marca)
        ent = R.listar("smb://ana@servidor/musica", R.Credenciales("ana", "", "s3creta"))
        assert os.path.exists(marca) and open(marca).read() == "WORKGROUP;ana"   # dominio vacío = el predeterminado
        assert [x.nombre for x in ent] == ["Album A", "foto.jpg", "tema.mp3"]
        assert R.ruta_local("smb://servidor/musica/") == os.environ["GIO_FALSO_LOCAL"]

        # con dominio
        os.remove(marca)
        R.listar("smb://servidor/musica", R.Credenciales("ana", "CASA", "s3creta"))
        assert open(marca).read() == "CASA;ana"

        # el servicio gvfs devuelve el aviso en el idioma del usuario (portugués aquí): aun así se conecta
        os.remove(marca)
        registro = os.path.join(temporal, "montajes.log")
        os.environ["GIO_FALSO_LOG"] = registro
        R.listar("smb://ana@servidor/musica", R.Credenciales("ana", "", "s3creta"))
        assert open(registro).read().count("mount") == 1
        # ya conectado (gio mount -l lo muestra): no se vuelve a montar
        R.listar("smb://ana@servidor/musica/Album%20A", R.Credenciales("ana", "", "s3creta"))
        R.listar("smb://servidor/musica", None)
        assert open(registro).read().count("mount") == 1
        assert R.montajes_activos() == {"smb://servidor/musica"}
        assert R.esta_montado("smb://ana@SERVIDOR/Musica/") and not R.esta_montado("smb://servidor/otro")
        # gio mount -l no lo muestra pero ya estaba montado: el error de «ya montado» (en cualquier idioma) se ignora
        os.environ["GIO_FALSO_MOUNTL_VACIO"] = "1"
        assert len(R.listar("smb://servidor/musica", R.Credenciales("ana", "", "s3creta"))) == 3
        del os.environ["GIO_FALSO_MOUNTL_VACIO"]
        # no se puede conectar (equipo apagado): se muestra el motivo del montaje, no el aviso de «no montado»
        os.remove(marca)
        os.environ["GIO_FALSO_MONTAJE_FALLA"] = "1"
        try:
            R.listar("smb://servidor/musica", R.Credenciales("ana", "", "s3creta"))
            raise AssertionError("debía fallar")
        except R.ErrorRed as error:
            assert "Connection refused" in str(error) and "montada" not in str(error), error
        del os.environ["GIO_FALSO_MONTAJE_FALLA"]
        # la pista de instalación solo sale si falta el soporte de Samba
        assert "gvfs-backends" in R._pista_instalacion("smb") or R._gvfsd_instalado("smb")
        assert R._pista_instalacion("file") == ""

        # preguntas de gio traducidas (portugués, español, francés, alemán)
        sin = R.Credenciales()
        for texto in ("Usuário [adolfo]: ", "Usuario: ", "Utilisateur: ", "Benutzer: ", "Senha: ", "Contraseña: ", "Passwort: "):
            try:
                R._respuesta_a_prompt(texto, sin, {"clave": 0})
                raise AssertionError(texto)
            except R.AutenticacionRequerida:
                pass
        con = R.Credenciales("ana", "CASA", "pw")
        assert R._respuesta_a_prompt("Usuário [adolfo]: ", con, {"clave": 0}) == "ana"
        assert R._respuesta_a_prompt("Domínio [WORKGROUP]: ", con, {"clave": 0}) == "CASA"
        assert R._respuesta_a_prompt("Senha: ", con, {"clave": 0}) == "pw"
        assert R._respuesta_a_prompt("Anônimo? (s/n) ", sin, {"clave": 0}) == "y"
        assert R._respuesta_a_prompt("Authentication Required\nEnter user:\n", sin, {"clave": 0}) is None   # ya terminó en salto de línea
        del os.environ["GIO_FALSO_LOG"]
        R.listar("smb://servidor/musica", R.Credenciales("ana", "", "s3creta"))

        # sin usuario ni contraseña: gio pregunta, así que hay que pedirlos al usuario (no se queda colgado)
        os.remove(marca)
        t0 = time.monotonic()
        try:
            R.listar("smb://192.168.68.120", R.Credenciales())
            raise AssertionError("debía fallar")
        except R.AutenticacionRequerida:
            pass
        assert time.monotonic() - t0 < 5 and not os.path.exists(marca)

        # el recurso admite invitados: se contesta «y» a la pregunta de acceso anónimo
        os.environ["GIO_FALSO_ANONIMO"] = "1"
        ent = R.listar("smb://servidor/musica", R.Credenciales())
        assert open(marca).read() == "anonimo" and len(ent) == 3
        os.remove(marca)
        R.listar("smb://servidor/musica", R.Credenciales("ana", "", "s3creta"))   # con usuario: «n» y luego los datos
        assert open(marca).read() == "WORKGROUP;ana"
        del os.environ["GIO_FALSO_ANONIMO"]
        os.remove(marca)
        R.listar("smb://servidor/musica", R.Credenciales("ana", "", "s3creta"))

        # ya conectado: no vuelve a preguntar
        antes = os.path.getmtime(marca)
        time.sleep(0.05)
        R.listar("smb://servidor/musica", R.Credenciales("otro", "", "mala"))
        assert os.path.getmtime(marca) == antes

        # contraseña incorrecta: se rinde tras 2 intentos, sin colgarse ni mostrar la contraseña
        os.remove(marca)
        t0 = time.monotonic()
        try:
            R.listar("smb://servidor/musica", R.Credenciales("ana", "", "equivocada"))
            raise AssertionError("debía fallar")
        except R.CredencialesIncorrectas as error:
            assert "equivocada" not in str(error)
        assert time.monotonic() - t0 < 10 and not os.path.exists(marca)

        # error de gio al conectar (sin reintento): mensaje legible
        os.environ["GIO_FALSO_SIN_REINTENTO"] = "1"
        try:
            R.montar("smb://servidor/musica", R.Credenciales("ana", "", "equivocada"))
            raise AssertionError("debía fallar")
        except R.ErrorRed as error:
            assert "Failed to mount" in str(error) and "equivocada" not in str(error)
        del os.environ["GIO_FALSO_SIN_REINTENTO"]

        # el equipo no responde: tiempo agotado y el proceso se termina
        os.environ["GIO_FALSO_LENTO"] = "1"
        t0 = time.monotonic()
        try:
            R.montar("smb://servidor/musica", R.Credenciales("ana", "", "s3creta"), tiempo=1.5)
            raise AssertionError("debía fallar")
        except R.ErrorRed as error:
            assert "Tiempo agotado" in str(error)
        assert time.monotonic() - t0 < 6
        del os.environ["GIO_FALSO_LENTO"]
        R.GIO = original_gio

        # ---------------- buscar equipos ----------------
        assert R.hosts_de_subred("192.168.1.37")[0] == "192.168.1.1" and len(R.hosts_de_subred("192.168.1.37")) == 253
        assert "192.168.1.37" not in R.hosts_de_subred("192.168.1.37")
        escucha = socket.socket()
        escucha.bind(("127.0.0.1", 0))
        escucha.listen(5)
        puerto = escucha.getsockname()[1]
        assert R.sondear(["127.0.0.1", "127.0.0.2", "127.0.0.3"], puerto=puerto, tiempo=0.5) == ["127.0.0.1"]
        escucha.close()

        # ---------------- la ventana (tkinter falso + servicio falso) ----------------
        class Servicio:
            RED_RAIZ = R.RED_RAIZ
            ErrorRed = R.ErrorRed
            AutenticacionRequerida = R.AutenticacionRequerida
            CredencialesIncorrectas = R.CredencialesIncorrectas
            Credenciales = R.Credenciales
            separar_usuario = staticmethod(R.separar_usuario)
            host_de_uri = staticmethod(R.host_de_uri)
            normalizar_direccion = staticmethod(R.normalizar_direccion)
            padre_uri = staticmethod(R.padre_uri)
            aplicar_usuario = staticmethod(R.aplicar_usuario)

            def __init__(self):
                self.listados, self.credenciales_vistas = [], []
                musica = os.path.join(temporal, "montaje", "musica")
                os.makedirs(os.path.join(musica, "Disco"), exist_ok=True)
                for n in ("Disco/b2.mp3", "Disco/b10.mp3", "Disco/b1.mp3", "suelta.flac", "foto.jpg"):
                    open(os.path.join(musica, n), "wb").close()
                self.musica = musica

            def listar(self, uri, cred=None):
                self.listados.append(uri)
                self.credenciales_vistas.append(cred)
                if "falla" in uri:
                    raise R.ErrorRed("Usuario o contraseña incorrectos.")
                if uri == "smb://ana@srv/musica":
                    return [R.Entrada("Disco", "smb://ana@srv/musica/Disco", True, 0),
                            R.Entrada("suelta.flac", "smb://ana@srv/musica/suelta.flac", False, 3000),
                            R.Entrada("foto.jpg", "smb://ana@srv/musica/foto.jpg", False, 10)]
                return []

            def ruta_local(self, uri):
                if uri.rstrip("/").endswith("musica"):
                    return self.musica
                return os.path.join(self.musica, "Disco") if uri.endswith("Disco") else None

            def descubrir_equipos(self):
                return [R.Entrada("srv (192.168.1.5)", "smb://192.168.1.5/", True, 0)]

        config = Configuracion(os.path.join(temporal, "c.json"))
        bus = BusEventos()
        recibidos, avisos = [], []
        bus.suscribir("agregar_pistas", lambda pistas, ya: recibidos.append((pistas, ya)))
        raiz = types.SimpleNamespace(after=lambda *a, **k: None)
        red_local.messagebox.showwarning = lambda *a, **k: avisos.append(a[1])
        srv = Servicio()
        modulo = ModuloRed(Contexto(raiz, config, bus, None, None), servicio=srv)

        def esperar():
            modulo._hilo.join(10)
            modulo._revisar_cola()

        bus.emitir("explorar_red", "\\\\srv\\musica")          # la dirección se escribe como en Windows
        modulo._usuario.set("ana")
        modulo._clave.set("s3creta")
        modulo.ir()
        esperar()
        assert srv.listados[-1] == "smb://ana@srv/musica", srv.listados
        assert srv.credenciales_vistas[-1].contrasena == "s3creta"
        assert [e.nombre for e in modulo._entradas] == ["Disco", "suelta.flac", "foto.jpg"]
        assert [modulo._arbol.items[i]["values"][1:] for i in modulo._arbol.get_children()][0] == ("Carpeta", "")
        assert modulo._arbol.items["1"]["values"] == ("suelta.flac", "Archivo", "2,9 KB")
        assert config.obtener("red_usuario") == "ana"
        assert "s3creta" not in open(os.path.join(temporal, "c.json")).read()      # la contraseña no se guarda

        # un doble clic en un archivo de audio lo agrega y lo reproduce
        modulo._doble_clic(types.SimpleNamespace(y=25))
        esperar()
        pistas, ya = recibidos[-1]
        assert ya is True and [p["ruta"] for p in pistas] == [os.path.join(srv.musica, "suelta.flac")]

        # carpeta seleccionada: todas sus pistas, en orden natural
        modulo._arbol._sel = ("0",)
        modulo.agregar(False)
        esperar()
        pistas, ya = recibidos[-1]
        assert ya is False and [os.path.basename(p["ruta"]) for p in pistas] == ["b1.mp3", "b2.mp3", "b10.mp3"]

        # sin selección: la música de la carpeta que se ve (no las fotos)
        modulo._arbol._sel = ()
        modulo.agregar(True)
        esperar()
        assert [os.path.basename(p["ruta"]) for p in recibidos[-1][0]] == ["suelta.flac"]

        # la foto no se agrega y se avisa si no hay música
        modulo._arbol._sel = ("2",)
        n = len(recibidos)
        modulo.agregar(True)
        esperar()
        assert len(recibidos) == n and "No se encontró música" in modulo._estado.get()

        # subir, error de conexión, buscar equipos
        modulo.subir()
        esperar()
        assert srv.listados[-1] == "smb://ana@srv/"
        modulo.ir("smb://falla/x")
        esperar()
        assert avisos[-1] == "Usuario o contraseña incorrectos." and modulo._estado.get() == avisos[-1]
        modulo.buscar_equipos()
        esperar()
        assert modulo._entradas[0].nombre == "srv (192.168.1.5)" and modulo._uri_actual == "network:///"

        # una carpeta sin ruta local (falta gvfs-fuse) avisa en vez de fallar
        modulo._entradas = [R.Entrada("Otra", "smb://ana@srv/musica/Otra", True, 0)]
        modulo._arbol._sel = ("0",)
        modulo.agregar(True)
        esperar()
        assert "gvfs-fuse" in avisos[-1]

        # ---------------- opción independiente «Conectar a recurso SMB» ----------------
        class ServicioAuth(Servicio):
            def listar(self, uri, cred=None):
                self.listados.append(uri)
                if not cred.usuario and not cred.contrasena:
                    raise R.AutenticacionRequerida("pide usuario")
                if cred.contrasena != "s3creta":
                    raise R.CredencialesIncorrectas("Usuario o contraseña incorrectos.")
                return [R.Entrada("Disco", uri.rstrip("/") + "/Disco", True, 0)]

        def esperar_todo(m):
            for _ in range(8):  # un resultado puede lanzar otra tarea (volver a intentar)
                if m._hilo is not None:
                    m._hilo.join(10)
                m._revisar_cola()
                if m._hilo is None or not m._hilo.is_alive() and m._cola.empty():
                    break

        def nuevo_modulo(servicio):
            cfg = Configuracion(os.path.join(temporal, "c2.json"))
            m = ModuloRed(Contexto(types.SimpleNamespace(after=lambda *a, **k: None), cfg, BusEventos(), None, None),
                          servicio=servicio)
            m.cuadros = []
            return m

        # el equipo exige autenticación: aparece el cuadro, se conecta y se guarda la contraseña
        srv2 = ServicioAuth()
        m = nuevo_modulo(srv2)
        m._pedir_direccion = lambda inicial: "192.168.68.120"
        m._pedir_credenciales = lambda equipo, usuario, aviso: (m.cuadros.append((equipo, usuario, aviso)) or
                                                                ("CASA;ana", "s3creta", True))
        m.ctx.bus.emitir("conectar_smb")
        esperar_todo(m)
        assert m.cuadros == [("192.168.68.120", "", "")], m.cuadros                  # una sola vez, sin aviso
        assert srv2.listados == ["smb://192.168.68.120", "smb://CASA;ana@192.168.68.120"], srv2.listados
        assert (m._usuario.get(), m._dominio.get()) == ("ana", "CASA")
        assert [e.nombre for e in m._entradas] == ["Disco"]
        assert credenciales_red.cargar("192.168.68.120") == ("ana", "CASA", "s3creta")
        assert stat.S_IMODE(os.stat(rutas.RUTA_REDES).st_mode) == 0o600
        assert "Contraseña guardada" in m._estado.get()

        # otra sesión: usa la contraseña guardada, sin volver a preguntar
        srv3 = ServicioAuth()
        m2 = nuevo_modulo(srv3)
        m2._pedir_credenciales = lambda *a: m2.cuadros.append(a)
        m2.mostrar("smb://192.168.68.120/musica")
        esperar_todo(m2)
        assert m2.cuadros == [] and srv3.listados == ["smb://CASA;ana@192.168.68.120/musica"], (m2.cuadros, srv3.listados)

        # contraseña incorrecta: el cuadro vuelve a salir con el aviso; si se cancela, no se guarda nada
        credenciales_red.olvidar_todo()
        srv4 = ServicioAuth()
        m3 = nuevo_modulo(srv4)
        respuestas = [("ana", "mala", True), None]
        m3._pedir_credenciales = lambda equipo, usuario, aviso: (m3.cuadros.append((equipo, usuario, aviso)) or
                                                                 respuestas.pop(0))
        m3.mostrar("smb://nas/musica")
        esperar_todo(m3)
        assert m3.cuadros == [("nas", "", ""), ("nas", "ana", "Usuario o contraseña incorrectos.")], m3.cuadros
        assert m3._estado.get() == "Conexión cancelada." and not os.path.exists(rutas.RUTA_REDES)

        # sin marcar «Guardar la contraseña», no se guarda
        srv5 = ServicioAuth()
        m4 = nuevo_modulo(srv5)
        m4._pedir_credenciales = lambda *a: ("ana", "s3creta", False)
        m4.mostrar("smb://nas/musica")
        esperar_todo(m4)
        assert [e.nombre for e in m4._entradas] == ["Disco"] and not os.path.exists(rutas.RUTA_REDES)

        # cancelar de inmediato; cuadro de dirección cancelado; olvidar contraseñas guardadas
        m5 = nuevo_modulo(ServicioAuth())
        m5._pedir_credenciales = lambda *a: None
        m5.mostrar("smb://nas/")
        esperar_todo(m5)
        assert m5._estado.get() == "Conexión cancelada."
        m5._pedir_direccion = lambda inicial: "   "
        m5.conectar_smb()                                                           # no hace nada
        credenciales_red.guardar("nas", "ana", "", "s3creta")
        m5._confirmar = lambda texto: False
        m5._olvidar_guardadas()
        assert credenciales_red.cargar("nas") is not None
        m5._confirmar = lambda texto: True
        m5._olvidar_guardadas()
        assert credenciales_red.cargar("nas") is None

        # el cuadro de autenticación se construye sin errores (con tkinter falso no se pulsa nada: devuelve None)
        assert red_local.pedir_autenticacion(tk_falso.Widget(), "192.168.68.120", "CASA;ana",
                                             "Usuario o contraseña incorrectos.") is None

        print("Red local (sin red real): todo correcto.")
    finally:
        R.GIO = original_gio
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
