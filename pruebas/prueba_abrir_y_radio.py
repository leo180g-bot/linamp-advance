"""Pruebas sin pantalla: abrir fuera de la biblioteca (archivos, carpetas, enlaces, listas,
argumentos de la línea de comandos), guardar la lista, reproductor con radios en vivo y
motor con enlaces.  Ejecutar:  python3 pruebas/prueba_abrir_y_radio.py"""
import os
import shutil
import sys
import tempfile
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso  # noqa: E402

tk_falso.instalar()

from modulos import abrir as abrir_mod  # noqa: E402
from modulos.abrir import ModuloAbrir  # noqa: E402
from modulos.lista_reproduccion import ModuloLista  # noqa: E402
from modulos.reproductor import ModuloReproductor  # noqa: E402
from nucleo import rutas  # noqa: E402
from nucleo.configuracion import Configuracion  # noqa: E402
from nucleo.contexto import Contexto  # noqa: E402
from nucleo.eventos import BusEventos  # noqa: E402
from servicios import listas_reproduccion as L  # noqa: E402


class Servidor(BaseHTTPRequestHandler):
    PAGINAS = {
        "/radios.m3u": b"#EXTM3U\n#EXTINF:-1 tvg-id=\"x\",Radio Uno\nhttp://radio1.example/live\n"
                       b"http://radio2.example/stream.mp3\n",
        "/en_vivo.m3u8": b"#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\nseg1.ts\n",
    }

    def do_GET(self):
        cuerpo = self.PAGINAS.get(self.path.split("?")[0])
        self.send_response(200 if cuerpo else 404)
        self.end_headers()
        self.wfile.write(cuerpo or b"")

    def log_message(self, *a):
        pass


class MotorFalso:
    def __init__(self):
        self.tiempo, self.duracion, self.anuncio = 0, 0, ""
        self.buscados, self.abiertos = [], []

    def con_error(self): return False
    def estado(self): return "reproduciendo"
    def termino(self): return False
    def tiempo_ms(self): return self.tiempo
    def duracion_ms(self): return self.duracion
    def ahora_suena(self): return self.anuncio
    def volumen(self, v): pass
    def buscar(self, f): self.buscados.append(f)
    def detener(self): pass
    def alternar_pausa(self): pass
    def cargar_y_reproducir(self, ruta): self.abiertos.append(ruta)


def esperar(modulo, bus, recibidos, n=1):
    modulo._hilo.join(10)
    modulo._revisar_cola()
    assert len(recibidos) >= n, recibidos


def main():
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % servidor.server_address[1]
    temporal = tempfile.mkdtemp()
    try:
        rutas.RUTA_LISTA = os.path.join(temporal, "lista.json")
        config = Configuracion(os.path.join(temporal, "c.json"))
        bus = BusEventos()
        motor = MotorFalso()
        raiz = types.SimpleNamespace(after=lambda *a, **k: None, configure=lambda **k: None,
                                     tk=types.SimpleNamespace(splitlist=lambda s: s.split()))
        ctx = Contexto(raiz, config, bus, motor, None)
        recibidos = []
        bus.suscribir("agregar_pistas", lambda pistas, ya: recibidos.append((pistas, ya)))
        avisos = []
        abrir_mod.messagebox.showinfo = lambda *a, **k: avisos.append(("info", a[1]))
        abrir_mod.messagebox.showwarning = lambda *a, **k: avisos.append(("aviso", a[1]))
        modulo = ModuloAbrir(ctx)

        # archivos de ejemplo (una «memoria USB» fuera de la biblioteca)
        usb = os.path.join(temporal, "usb")
        for rel in ("Disco/pista2.mp3", "Disco/pista10.mp3", "Disco/pista1.mp3", "suelta.flac", "notas.txt"):
            os.makedirs(os.path.dirname(os.path.join(usb, rel)), exist_ok=True)
            open(os.path.join(usb, rel), "wb").close()
        lista_local = os.path.join(temporal, "mia.m3u8")
        open(lista_local, "w", encoding="utf-8").write(
            "#EXTM3U\n#EXTINF:30,Radio local\nhttp://radio3.example/live\nusb/suelta.flac\n")

        # ---- carpeta (se ordena de forma natural y sin tocar ninguna biblioteca)
        modulo._lanzar(modulo._tarea_carpeta, usb)
        esperar(modulo, bus, recibidos)
        pistas, ya = recibidos[-1]
        assert ya is True and [os.path.basename(p["ruta"]) for p in pistas] == \
            ["pista1.mp3", "pista2.mp3", "pista10.mp3", "suelta.flac"], [p["ruta"] for p in pistas]
        assert all(set(p) >= {"ruta", "titulo", "artista", "album", "duracion", "pista", "anio"} for p in pistas)

        # ---- carpeta sin audio: aviso, no error
        vacia = os.path.join(temporal, "vacia")
        os.makedirs(vacia)
        modulo._lanzar(modulo._tarea_carpeta, vacia)
        modulo._hilo.join(10)
        modulo._revisar_cola()
        assert avisos[-1][0] == "aviso" and "No se encontraron" in avisos[-1][1], avisos

        # ---- archivos sueltos y lista guardada en disco
        modulo._lanzar(modulo._tarea_rutas, [os.path.join(usb, "suelta.flac"), lista_local])
        esperar(modulo, bus, recibidos, 2)
        rutas_abiertas = [p["ruta"] for p in recibidos[-1][0]]
        assert rutas_abiertas == [os.path.join(usb, "suelta.flac"), "http://radio3.example/live",
                                  os.path.join(temporal, "usb", "suelta.flac")], rutas_abiertas
        assert recibidos[-1][0][1]["titulo"] == "Radio local"

        # ---- enlaces: radio directa, lista de radios descargada y transmisión HLS
        modulo._lanzar(modulo._tarea_enlace, base + "/radios.m3u")
        esperar(modulo, bus, recibidos, 3)
        assert [p["titulo"] for p in recibidos[-1][0]] == ["Radio Uno", "radio2.example/stream.mp3"], \
            [p["titulo"] for p in recibidos[-1][0]]
        modulo._lanzar(modulo._tarea_enlace, base + "/en_vivo.m3u8")
        esperar(modulo, bus, recibidos, 4)
        assert [p["ruta"] for p in recibidos[-1][0]] == [base + "/en_vivo.m3u8"]
        modulo._lanzar(modulo._tarea_enlace, "smb://nas/musica/Ana/tema.mp3")
        esperar(modulo, bus, recibidos, 5)
        assert recibidos[-1][0][0]["ruta"] == "smb://nas/musica/Ana/tema.mp3"
        antes = len(avisos)
        modulo._lanzar(modulo._tarea_enlace, "esto no es un enlace")
        modulo._hilo.join(10)
        modulo._revisar_cola()
        assert len(avisos) == antes + 1 and avisos[-1][0] == "aviso"

        # ---- argumentos de la línea de comandos / «Abrir con…»
        con_espacios = os.path.join(temporal, "mi musica", "tema uno.mp3")
        os.makedirs(os.path.dirname(con_espacios))
        open(con_espacios, "wb").close()
        n = len(recibidos)
        modulo.abrir_argumentos(["--opcion", "", "file://" + con_espacios.replace(" ", "%20"),
                                 usb, lista_local, "http://radio9.example/live", "/no/existe.mp3"])
        esperar(modulo, bus, recibidos, n + 1)
        r = [p["ruta"] for p in recibidos[-1][0]]
        assert r[0] == con_espacios, r                                   # file:// -> ruta con espacios
        assert r[1:5] == [os.path.join(usb, "Disco", f) for f in ("pista1.mp3", "pista2.mp3", "pista10.mp3")] \
            + [os.path.join(usb, "suelta.flac")]
        assert "http://radio3.example/live" in r and r[-1] == "http://radio9.example/live"
        assert "/no/existe.mp3" not in r
        n = len(recibidos)
        modulo.abrir_argumentos(["--solo-opciones", "-x"])               # nada que abrir: no hace nada
        assert modulo._hilo is None or not modulo._hilo.is_alive() and len(recibidos) == n

        # ---- guardar la lista y volver a abrirla
        lista = ModuloLista(None, ctx)
        bus.emitir("agregar_pistas", recibidos[-1][0][:2] + [{"ruta": "http://radio.example/live",
                   "titulo": "Radio", "artista": "", "album": "", "genero": "", "duracion": 0, "pista": 0, "anio": 0}], False)
        destino = os.path.join(temporal, "copia.m3u8")
        bus.emitir("exportar_lista", destino)
        e = L.leer_lista_archivo(destino)
        assert [x["ruta"] for x in e][-1] == "http://radio.example/live" and len(e) == 3
        bus.emitir("exportar_lista", os.path.join(temporal, "no_existe", "x.m3u8"))   # error: se registra, no revienta

        # ---- reproducir una radio: se salta la comprobación de archivo existente
        lista._reproducir(2, manual=True)
        assert motor.abiertos[-1] == "http://radio.example/live"

        # ---- reproductor: radio en vivo
        rep = ModuloReproductor(None, ctx)
        rep._pista_iniciada({"ruta": "http://radio.example/live", "titulo": "Radio", "artista": "", "album": ""})
        assert rep._detalle.get() == "Transmisión en línea"
        motor.tiempo, motor.duracion, motor.anuncio = 65000, 0, "Artista - Tema"
        rep._actualizar()
        assert rep._tiempo.get() == "1:05 · en vivo" and rep._detalle.get() == "Artista - Tema"
        motor.anuncio = "Otro - Tema"
        for _ in range(5):
            rep._actualizar()
        assert rep._detalle.get() == "Artista - Tema"                    # lo consulta cada ~5 s, no en cada tic
        for _ in range(20):
            rep._actualizar()
        assert rep._detalle.get() == "Otro - Tema"
        rep._soltar_barra(types.SimpleNamespace())
        assert motor.buscados == []                                       # en una radio no se salta
        rep._pista_iniciada({"ruta": "/m/a.mp3", "titulo": "Archivo", "artista": "Ana", "album": "Disco"})
        motor.tiempo, motor.duracion = 30000, 120000
        rep._actualizar()
        assert rep._tiempo.get() == "0:30 / 2:00" and rep._detalle.get() == "Ana - Disco"
        rep._soltar_barra(types.SimpleNamespace())
        assert motor.buscados                                              # en un archivo sí

        probar_motor_con_enlaces()
        print("Abrir, radio y motor (sin pantalla): todo correcto.")
    finally:
        servidor.shutdown()
        shutil.rmtree(temporal, ignore_errors=True)


def probar_motor_con_enlaces():
    """El motor real contra un 'vlc' falso: enlaces con media_new, archivos con media_new_path."""
    class Medio:
        def __init__(self, texto): self.texto = texto
        def get_meta(self, clave): return "  Cantante - Canción  " if clave == 12 else None

    class Reproductor:
        medio = None
        def set_media(self, m): self.medio = m
        def get_media(self): return self.medio
        def play(self): pass
        def audio_set_volume(self, v): pass

    reproductor = Reproductor()
    llamadas = []

    def nuevo(nombre):
        def f(texto):
            llamadas.append((nombre, texto))
            return Medio(texto)
        return f

    vlc = types.ModuleType("vlc")
    vlc.Instance = lambda *a: types.SimpleNamespace(
        media_player_new=lambda: reproductor, media_new=nuevo("url"), media_new_path=nuevo("ruta"))
    vlc.Meta = types.SimpleNamespace(NowPlaying=12)
    vlc.State = types.SimpleNamespace(Playing=1, Paused=2, Ended=3, Error=4)
    sys.modules["vlc"] = vlc
    from servicios.motor_audio import MotorAudio
    motor = MotorAudio(50)
    motor.cargar_y_reproducir("/home/a/tema.mp3")
    motor.cargar_y_reproducir("http://radio.example/live")
    motor.cargar_y_reproducir("smb://nas/musica/a.mp3")
    assert llamadas == [("ruta", "/home/a/tema.mp3"), ("url", "http://radio.example/live"),
                        ("url", "smb://nas/musica/a.mp3")], llamadas
    assert motor.ahora_suena() == "Cantante - Canción"
    reproductor.medio = None
    assert motor.ahora_suena() == ""
    del sys.modules["vlc"]


if __name__ == "__main__":
    main()
