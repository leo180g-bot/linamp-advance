"""Pruebas de listas M3U/M3U8/PLS, enlaces de radio y carpetas (sin pantalla, con un
servidor web local de verdad).  Ejecutar:  python3 pruebas/prueba_listas.py"""
import os
import shutil
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from nucleo.utilidades import duracion_texto, es_url, titulo_desde_ruta  # noqa: E402
from servicios import listas_reproduccion as L  # noqa: E402

PETICIONES = []
RADIO_M3U = ("#EXTM3U\n#EXTINF:-1 tvg-id=\"x\" group-title=\"Rock\",Radio Uno\nhttp://radio1.example/stream\n"
             "#EXTINF:-1,Radio Dos - Jazz\nhttps://radio2.example:8000/live.mp3\n")
PAGINAS = {
    "/radio.m3u": ("audio/x-mpegurl", RADIO_M3U.encode("utf-8")),
    "/lista.m3u8": ("application/vnd.apple.mpegurl", "#EXTM3U\n#EXTINF:215,Tema\nhttp://x.example/tema.mp3\n".encode()),
    "/hls.m3u8": ("application/vnd.apple.mpegurl",
                  b"#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nseg1.ts\n"),
    "/radio.pls": ("audio/x-scpls", b"[playlist]\nNumberOfEntries=2\nFile1=http://a.example/1\nTitle1=Primera\n"
                                    b"Length1=-1\nFile2=http://a.example/2\nTitle2=Segunda\n"),
    "/vacia.m3u": ("audio/x-mpegurl", b"#EXTM3U\n"),
    "/rel.m3u": ("audio/x-mpegurl", b"#EXTM3U\n#EXTINF:30,Relativa\nmusica/a.mp3\n/abs/b.mp3\n"),
    "/grande.m3u": ("audio/x-mpegurl", b"#" + b"x" * (L.LIMITE_DESCARGA + 10)),
    "/stream": ("audio/mpeg", b"no se debe descargar"),
}


class Manejador(BaseHTTPRequestHandler):
    def do_GET(self):
        PETICIONES.append(self.path)
        ruta = self.path.split("?")[0]
        if ruta in PAGINAS:
            tipo, cuerpo = PAGINAS[ruta]
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)
        else:
            self.send_error(404)

    def log_message(self, *a):
        pass


def main():
    temporal = tempfile.mkdtemp()
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % servidor.server_address[1]
    try:
        # ---- enlaces y títulos
        assert es_url("http://a/b") and es_url("smb://srv/x") and es_url("rtsp://a")
        assert not es_url("/home/a/b.mp3") and not es_url("C:/x") and not es_url("")
        assert titulo_desde_ruta("http://radio.example:8000/live.mp3?x=1") == "radio.example:8000/live.mp3"
        assert titulo_desde_ruta("smb://user:clave@nas/musica/Disco%201/") == "nas/Disco 1"   # sin la clave
        assert titulo_desde_ruta("http://radio.example/") == "radio.example"
        assert titulo_desde_ruta("/m/Ana/01 Tema.mp3") == "01 Tema"
        assert duracion_texto({"ruta": "/a.mp3", "duracion": 125}) == "2:05"
        assert duracion_texto({"ruta": "/a.mp3", "duracion": 0}) == ""
        assert duracion_texto({"ruta": "http://r/x", "duracion": 0}) == "en vivo"
        assert L.es_lista("http://r/a.m3u8?token=1") and L.es_lista("/x/Lista.M3U") and L.es_lista("a.pls")
        assert not L.es_lista("http://r/stream") and not L.es_lista("/x/a.mp3")

        # ---- leer M3U
        e = L.leer_m3u(RADIO_M3U)
        assert [(x["titulo"], x["ruta"], x["duracion"]) for x in e] == [
            ("Radio Uno", "http://radio1.example/stream", 0.0),
            ("Radio Dos - Jazz", "https://radio2.example:8000/live.mp3", 0.0)], e
        e = L.leer_m3u("#EXTM3U\n#EXTINF:215,Artista - Tema\n../otra/Tema.mp3\nsuelta.mp3\n\n#comentario\n", base="/m/listas")
        assert e[0] == {"ruta": "/m/otra/Tema.mp3", "titulo": "Artista - Tema", "duracion": 215.0}, e
        assert e[1]["ruta"] == "/m/listas/suelta.mp3" and e[1]["titulo"] == "suelta"      # el título no se arrastra a la siguiente
        e = L.leer_m3u("C:\\Musica\\a.mp3\n..\\b\\c.mp3\n/abs/x.mp3\nfile:///home/u/M%C3%BAsica/z.mp3\nsmb://nas/m/y.mp3\n", base="/m/listas")
        assert [x["ruta"] for x in e] == ["C:/Musica/a.mp3", "/m/b/c.mp3", "/abs/x.mp3", "/home/u/Música/z.mp3", "smb://nas/m/y.mp3"], e
        assert L.leer_m3u("") == [] and L.leer_m3u("#EXTM3U\n") == []

        # ---- leer PLS
        e = L.leer_pls(PAGINAS["/radio.pls"][1].decode())
        assert [(x["titulo"], x["ruta"]) for x in e] == [("Primera", "http://a.example/1"), ("Segunda", "http://a.example/2")]

        # ---- archivos de lista en disco: codificaciones y rutas relativas
        carpeta = os.path.join(temporal, "listas")
        os.makedirs(os.path.join(carpeta, "sub"))
        ruta_utf8 = os.path.join(carpeta, "u.m3u8")
        open(ruta_utf8, "wb").write("\ufeff#EXTM3U\n#EXTINF:10,Canción ñandú\nsub/a.mp3\n".encode("utf-8"))   # con BOM
        e = L.leer_lista_archivo(ruta_utf8)
        assert e == [{"ruta": os.path.join(carpeta, "sub", "a.mp3"), "titulo": "Canción ñandú", "duracion": 10.0}], e
        ruta_viejo = os.path.join(carpeta, "v.m3u")
        open(ruta_viejo, "wb").write("#EXTM3U\n#EXTINF:5,Canción\nsub\\b.mp3\n".encode("cp1252"))              # Windows-1252
        e = L.leer_lista_archivo(ruta_viejo)
        assert e[0]["titulo"] == "Canción" and e[0]["ruta"] == os.path.join(carpeta, "sub", "b.mp3"), e
        ruta_pls = os.path.join(carpeta, "r.pls")
        open(ruta_pls, "w").write("[playlist]\nFile1=sub/c.mp3\nTitle1=Tres\n")
        assert L.leer_lista_archivo(ruta_pls)[0]["ruta"] == os.path.join(carpeta, "sub", "c.mp3")

        # ---- enlaces (servidor local)
        PETICIONES.clear()
        e, aviso = L.resolver_enlace(base + "/stream")
        assert len(e) == 1 and e[0]["ruta"] == base + "/stream" and aviso == "" and PETICIONES == []   # no se descarga

        e, aviso = L.resolver_enlace(base + "/radio.m3u")
        assert [x["titulo"] for x in e] == ["Radio Uno", "Radio Dos - Jazz"] and aviso == ""
        e, aviso = L.resolver_enlace(base + "/lista.m3u8")
        assert e == [{"ruta": "http://x.example/tema.mp3", "titulo": "Tema", "duracion": 215.0}], e
        e, aviso = L.resolver_enlace(base + "/hls.m3u8")                        # HLS: se reproduce tal cual
        assert len(e) == 1 and e[0]["ruta"] == base + "/hls.m3u8" and aviso == ""
        e, aviso = L.resolver_enlace(base + "/radio.pls?clave=1")
        assert [x["titulo"] for x in e] == ["Primera", "Segunda"]
        e, aviso = L.resolver_enlace(base + "/rel.m3u")                         # relativas al enlace
        assert e[0]["ruta"] == base + "/musica/a.mp3" and e[1]["ruta"] == base + "/abs/b.mp3", e
        e, aviso = L.resolver_enlace(base + "/vacia.m3u")
        assert len(e) == 1 and "no tiene entradas" in aviso
        e, aviso = L.resolver_enlace(base + "/no_existe.m3u")                   # 404: se prueba el enlace tal cual
        assert len(e) == 1 and e[0]["ruta"].endswith("/no_existe.m3u") and "No se pudo descargar" in aviso, aviso
        e, aviso = L.resolver_enlace(base + "/grande.m3u")
        assert len(e) == 1 and "demasiado grande" in aviso
        e, aviso = L.resolver_enlace("http://127.0.0.1:1/x.m3u")                # nadie escucha
        assert len(e) == 1 and "No se pudo descargar" in aviso
        e, aviso = L.resolver_enlace("smb://nas/musica/a.mp3")
        assert e[0]["ruta"] == "smb://nas/musica/a.mp3" and aviso == ""
        e, aviso = L.resolver_enlace("  rtsp://cam/audio  ")
        assert e[0]["ruta"] == "rtsp://cam/audio"
        for malo in ("", "radio.example/live", "/home/a/b.mp3", "hola"):
            try:
                L.resolver_enlace(malo)
                raise AssertionError("debía rechazar %r" % malo)
            except ValueError:
                pass

        # ---- carpetas fuera de la biblioteca
        raiz = os.path.join(temporal, "usb")
        for rel in ("Disco/pista2.mp3", "Disco/pista10.mp3", "Disco/pista1.MP3", "Disco/portada.jpg",
                    "Disco/.oculta.mp3", ".cache/x.mp3", "Otro/a.flac", "Otro/Sub/b.ogg", "notas.txt", "z.wav"):
            os.makedirs(os.path.dirname(os.path.join(raiz, rel)), exist_ok=True)
            open(os.path.join(raiz, rel), "wb").close()
        nombres = [os.path.relpath(r, raiz) for r in L.explorar_carpeta(raiz)]
        assert nombres == ["Disco/pista1.MP3", "Disco/pista2.mp3", "Disco/pista10.mp3",
                           "Otro/a.flac", "Otro/Sub/b.ogg", "z.wav"], nombres
        assert L.explorar_carpeta(os.path.join(temporal, "no_existe")) == []

        # ---- exportar y volver a leer
        pistas = [{"ruta": "/m/Ana/a.mp3", "titulo": "Tema", "artista": "Ana", "duracion": 200.4},
                  {"ruta": "http://radio.example/live", "titulo": "Radio", "artista": "", "duracion": 0}]
        destino = os.path.join(temporal, "salida.m3u8")
        L.escribir_m3u8(destino, pistas)
        texto = open(destino, encoding="utf-8").read()
        assert texto.startswith("#EXTM3U\n") and "#EXTINF:200,Ana - Tema" in texto and "#EXTINF:-1,Radio" in texto
        e = L.leer_lista_archivo(destino)
        assert [x["ruta"] for x in e] == ["/m/Ana/a.mp3", "http://radio.example/live"]
        assert e[0]["titulo"] == "Ana - Tema" and e[0]["duracion"] == 200.0 and e[1]["duracion"] == 0.0

        print("Listas y enlaces: todo correcto.")
    finally:
        servidor.shutdown()
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
