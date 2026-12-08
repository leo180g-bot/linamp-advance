"""Pruebas del núcleo y los servicios (no necesitan pantalla ni audio).

Ejecutar:  python3 pruebas/prueba_nucleo.py
"""
import os
import shutil
import sys
import tempfile
import time
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from nucleo.configuracion import Configuracion
from nucleo.eventos import BusEventos
from nucleo.utilidades import formato_segundos, formato_tiempo
from servicios import escaneo_biblioteca, etiquetas
from servicios.base_datos import BaseDatos


def crear_wav(ruta, segundos=1):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000 * segundos)


def main():
    temporal = tempfile.mkdtemp()
    try:
        # utilidades
        assert formato_segundos(65) == "1:05"
        assert formato_segundos(3725) == "1:02:05"
        assert formato_tiempo(-5) == "0:00"

        # configuración
        ruta_cfg = os.path.join(temporal, "cfg", "config.json")
        c = Configuracion(ruta_cfg)
        c.establecer("tema", "claro")
        c2 = Configuracion(ruta_cfg)
        c2.cargar()
        assert c2.obtener("tema") == "claro" and c2.obtener("volumen") == 70

        # bus de eventos (un suscriptor roto no debe romper a los demás)
        bus, recibidos = BusEventos(), []
        bus.suscribir("x", lambda v: 1 / 0)
        bus.suscribir("x", recibidos.append)
        bus.emitir("x", 7)
        assert recibidos == [7]

        # escaneo incremental
        musica = os.path.join(temporal, "musica")
        crear_wav(os.path.join(musica, "Artista A", "uno.wav"))
        crear_wav(os.path.join(musica, "Artista A", "dos.wav"))
        crear_wav(os.path.join(musica, "Artista B", "tres_100%.wav"))
        open(os.path.join(musica, "notas.txt"), "w").close()
        db = BaseDatos(os.path.join(temporal, "db", "biblioteca.db"))

        r = escaneo_biblioteca.escanear(musica, db)
        assert (r["nuevos"], r["total"]) == (3, 3), r
        assert db.contar() == 3
        r = escaneo_biblioteca.escanear(musica, db)
        assert (r["nuevos"], r["actualizados"], r["eliminados"]) == (0, 0, 0), r

        time.sleep(0.05)
        crear_wav(os.path.join(musica, "Artista B", "cuatro.wav"))
        r = escaneo_biblioteca.escanear(musica, db)
        assert r["nuevos"] == 1 and db.contar() == 4, r
        recientes = db.consultar(vista="recientes")
        assert recientes[0]["titulo"] == "cuatro", recientes[0]

        os.remove(os.path.join(musica, "Artista A", "uno.wav"))
        r = escaneo_biblioteca.escanear(musica, db)
        assert r["eliminados"] == 1 and db.contar() == 3, r

        # búsqueda (el % y _ se tratan como texto normal)
        assert len(db.consultar("dos")) == 1
        assert len(db.consultar("%")) == 1
        assert len(db.consultar("_")) == 1  # "tres_100%"
        assert len(db.consultar("no existe")) == 0

        # carpeta inexistente
        r = escaneo_biblioteca.escanear(os.path.join(temporal, "nada"), db)
        assert "error" in r and db.contar() == 3

        # Si las pistas quedaron "no leídas" (sin mutagen), al haber lector se releen solas.
        # Se fuerza el estado "no leídas" para que la prueba sea determinista en cualquier entorno.
        db.marcar_para_relectura()
        original_disp, original_leer = etiquetas.mutagen_disponible, etiquetas.leer
        try:
            etiquetas.mutagen_disponible = lambda: True

            def lector_falso(ruta):
                d = original_leer(ruta)
                d.update(titulo="Titulo leido", artista="Artista X", leidas=True)
                return d

            etiquetas.leer = lector_falso
            r = escaneo_biblioteca.escanear(musica, db)
            assert r["actualizados"] == 3, r
            assert len(db.consultar("Titulo leido")) == 3
            assert db.consultar("Artista X")[0]["artista"] == "Artista X"
            r = escaneo_biblioteca.escanear(musica, db)
            assert r["actualizados"] == 0, r          # ya leídas: no se repite
            db.marcar_para_relectura()
            r = escaneo_biblioteca.escanear(musica, db)
            assert r["actualizados"] == 3, r          # relectura forzada
        finally:
            etiquetas.mutagen_disponible, etiquetas.leer = original_disp, original_leer

        # --- pista, año, orden por columna y vista de carpetas ---
        from servicios import base_datos
        db2 = BaseDatos(os.path.join(temporal, "db2", "b.db"))

        def fila(ruta, titulo, artista, album, pista, anio, dur, agregado):
            return dict(ruta=ruta, titulo=titulo, artista=artista, album=album, genero="",
                        duracion=dur, mtime=1.0, agregado=agregado, leidas=True,
                        pista=pista, anio=anio)

        db2.guardar_pistas([
            fila("/m/Ana/Disco1/b.mp3", "Beta", "Ana", "Disco1", 2, 2001, 200, 5),
            fila("/m/Ana/Disco1/a.mp3", "alfa", "Ana", "Disco1", 1, 2001, 100, 4),
            fila("/m/Ana/Disco2/c.mp3", "Gamma", "Ana", "Disco2", 0, 0, 300, 3),
            fila("/m/Luis/d.mp3", "Delta", "Luis", "Solo", 7, 1999, 50, 2),
            fila("/m/suelta.mp3", "Zeta", "", "", 3, 2010, 10, 1),
        ])

        def titulos(**kw):
            return [p["titulo"] for p in db2.consultar(**kw)]

        assert titulos() == ["alfa", "Beta", "Gamma", "Delta", "Zeta"]               # orden natural
        assert titulos(orden="titulo") == ["alfa", "Beta", "Delta", "Gamma", "Zeta"]   # sin distinguir mayúsculas
        assert titulos(orden="titulo", ascendente=False)[0] == "Zeta"
        assert titulos(orden="pista") == ["alfa", "Beta", "Zeta", "Delta", "Gamma"]    # sin número, al final
        assert titulos(orden="pista", ascendente=False) == ["Delta", "Zeta", "Beta", "alfa", "Gamma"]
        assert titulos(orden="anio")[:3] == ["Delta", "alfa", "Beta"] and titulos(orden="anio")[-1] == "Gamma"
        assert titulos(orden="duracion") == ["Zeta", "Delta", "alfa", "Beta", "Gamma"]
        assert titulos(orden="artista")[-1] == "Zeta"                                  # artista vacío, al final
        assert titulos(orden="artista", ascendente=False)[-1] == "Zeta"                # también al invertir
        # recientes: las más recientes primero, y se pueden reordenar
        assert titulos(vista="recientes") == ["Beta", "alfa", "Gamma", "Delta", "Zeta"]
        assert titulos(vista="recientes", orden="titulo")[0] == "alfa"
        # carpetas
        assert db2.carpetas() == ["/m", "/m/Ana/Disco1", "/m/Ana/Disco2", "/m/Luis"]
        assert sorted(titulos(carpeta="/m/Ana")) == ["Beta", "Gamma", "alfa"]
        assert titulos(carpeta="/m/Ana", recursivo=False) == []
        assert sorted(titulos(carpeta="/m/Ana/Disco1", recursivo=False)) == ["Beta", "alfa"]
        assert titulos(carpeta="/m", recursivo=False) == ["Zeta"]
        assert len(titulos(carpeta="/m")) == 5
        assert titulos(carpeta="/m/Ana", orden="pista", texto="beta") == ["Beta"]
        assert titulos(carpeta="/no/existe") == []
        # el año y la pista se guardan y se devuelven
        r = [p for p in db2.consultar() if p["titulo"] == "Beta"][0]
        assert (r["pista"], r["anio"]) == (2, 2001), r

        # migración de una base anterior (sin pista/año): se añaden y se marca para releer
        import sqlite3
        ruta_vieja = os.path.join(temporal, "vieja2.db")
        con = sqlite3.connect(ruta_vieja)
        con.execute("CREATE TABLE pistas (ruta TEXT PRIMARY KEY, titulo TEXT, artista TEXT, album TEXT, "
                    "genero TEXT, duracion REAL, mtime REAL, agregado REAL, leidas INTEGER DEFAULT 1)")
        con.execute("INSERT INTO pistas VALUES ('/a.mp3','a','','','',0,5.0,1.0,1)")
        con.commit(); con.close()
        db3 = BaseDatos(ruta_vieja)
        assert db3.mtimes_conocidos() == {"/a.mp3": (5.0, False)}
        assert db3.consultar()[0]["anio"] == 0

        # extracción de pista y año de las etiquetas
        assert etiquetas._numero_pista("3/12") == 3 and etiquetas._numero_pista("07") == 7
        assert etiquetas._numero_pista("") == 0 and etiquetas._numero_pista("x") == 0
        assert etiquetas._anio("2019-05-01") == 2019 and etiquetas._anio("1999") == 1999
        assert etiquetas._anio("") == 0 and etiquetas._anio("abc") == 0

        # --- datos técnicos, filtros combinados y resúmenes para los paneles Artista / Álbum ---
        from servicios.base_datos import SIN_DATO
        db4 = BaseDatos(os.path.join(temporal, "db4", "b.db"))

        def fila4(ruta, titulo, artista, album, genero, anio, kbps=0, khz=0, canales=0, tamano=0):
            return dict(ruta=ruta, titulo=titulo, artista=artista, album=album, genero=genero, duracion=10.0,
                        mtime=1.0, agregado=1.0, leidas=True, pista=1, anio=anio, bitrate=kbps, frecuencia=khz,
                        canales=canales, tamano=tamano)

        db4.guardar_pistas([
            fila4("/a1", "t1", "Ana", "Disco1", "Rock", 2001, 128, 44, 2, 4000000),
            fila4("/a2", "t2", "Ana", "Disco1", "Rock", 2001),
            fila4("/a3", "t3", "Ana", "Disco2", "Pop", 0),
            fila4("/l1", "t4", "Luis", "Solo", "Pop", 1999),
            fila4("/s1", "t5", "", "", "", 0),
        ])
        r = [x for x in db4.consultar() if x["titulo"] == "t1"][0]
        assert (r["bitrate"], r["frecuencia"], r["canales"], r["tamano"]) == (128, 44, 2, 4000000)
        assert db4.resumen_artistas("artista") == [("Ana", 2, 3), ("Luis", 1, 1), (SIN_DATO, 1, 1)]
        assert db4.resumen_artistas("genero") == [("Pop", 2, 2), ("Rock", 1, 2), (SIN_DATO, 1, 1)]
        assert db4.resumen_artistas("artista", {"genero": "Pop"}) == [("Ana", 1, 1), ("Luis", 1, 1)]
        assert db4.resumen_artistas("artista", texto="solo") == [("Luis", 1, 1)]
        assert db4.resumen_albumes({"artista": "Ana"}) == [("Disco1", 2001, 2), ("Disco2", 0, 1)]
        assert db4.resumen_albumes() == [("Disco1", 2001, 2), ("Disco2", 0, 1), ("Solo", 1999, 1), (SIN_DATO, 0, 1)]
        assert db4.resumen_albumes({"genero": "Pop"}) == [("Disco2", 0, 1), ("Solo", 1999, 1)]
        t = lambda **kw: sorted(x["titulo"] for x in db4.consultar(**kw))
        assert t(filtros={"artista": "Ana", "album": "Disco1"}) == ["t1", "t2"]
        assert t(filtros={"artista": SIN_DATO}) == ["t5"] and t(filtros={"album": SIN_DATO}) == ["t5"]
        assert t(filtros={"artista": None, "album": ""}) == ["t1", "t2", "t3", "t4", "t5"]   # vacío = sin filtro
        assert t(filtros={"genero": "Pop"}, texto="t3") == ["t3"]
        assert t(vista="recientes", filtros={"artista": "Luis"}) == ["t4"]
        try:
            db4.resumen_artistas("titulo; DROP TABLE pistas")
            raise AssertionError("debía rechazar la columna")
        except ValueError:
            pass

        # una base de la versión anterior gana las columnas nuevas y se marca para releer
        ruta_v3 = os.path.join(temporal, "v3.db")
        con = sqlite3.connect(ruta_v3)
        con.execute("CREATE TABLE pistas (ruta TEXT PRIMARY KEY, titulo TEXT, artista TEXT, album TEXT, genero TEXT, "
                    "duracion REAL, mtime REAL, agregado REAL, leidas INTEGER DEFAULT 1, pista INTEGER DEFAULT 0, "
                    "anio INTEGER DEFAULT 0)")
        con.execute("INSERT INTO pistas VALUES ('/a.mp3','a','','','',0,5.0,1.0,1,0,0)")
        con.commit(); con.close()
        db5 = BaseDatos(ruta_v3)
        assert db5.mtimes_conocidos() == {"/a.mp3": (5.0, False)}
        assert db5.consultar()[0]["tamano"] == 0 and db5.consultar()[0]["bitrate"] == 0

        # el escaneo guarda el tamaño del archivo
        carpeta_t = os.path.join(temporal, "tam")
        os.makedirs(carpeta_t)
        crear_wav(os.path.join(carpeta_t, "x.wav"), segundos=2)
        db6 = BaseDatos(os.path.join(temporal, "db6.db"))
        escaneo_biblioteca.escanear(carpeta_t, db6)
        assert db6.consultar()[0]["tamano"] == os.path.getsize(os.path.join(carpeta_t, "x.wav")) > 1000

        print("Todas las pruebas pasaron.")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
