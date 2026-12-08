"""Pruebas de regresión de la base de datos (sin pantalla ni audio).

Cubre:
- actualizar_pista persiste los cambios (commit).
- buscar_duplicados funciona con el esquema real (sin columna 'id') y detecta duplicados.

Ejecutar:  python3 pruebas/prueba_db_regresion.py
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from servicios.base_datos import BaseDatos


def main():
    temporal = tempfile.mkdtemp()
    try:
        db = BaseDatos(os.path.join(temporal, "b.db"))

        pista = dict(
            ruta="/musica/Artista/Tema.mp3",
            titulo="Tema",
            artista="Artista",
            album="Album",
            genero="Rock",
            duracion=200.0,
            mtime=1.0,
            agregado=1.0,
            leidas=True,
            pista=1,
            anio=2000,
            bitrate=128,
            frecuencia=44,
            canales=2,
            tamano=1234,
        )
        db.guardar_pistas([pista])

        # --- actualizar_pista debe persistir ---
        db.actualizar_pista("/musica/Artista/Tema.mp3", {
            "titulo": "Tema editado",
            "artista": "Otro artista",
            "anio": 2024,
        })
        filas = db.consultar()
        assert len(filas) == 1, filas
        r = filas[0]
        assert r["titulo"] == "Tema editado", r
        assert r["artista"] == "Otro artista", r
        assert r["anio"] == 2024, r
        # campos no tocados se conservan
        assert r["album"] == "Album", r
        assert r["genero"] == "Rock", r
        assert r["pista"] == 1, r

        # --- buscar_duplicados no debe fallar y debe detectar duplicados ---
        db2 = BaseDatos(os.path.join(temporal, "b2.db"))
        db2.guardar_pistas([
            dict(ruta="/a/1.mp3", titulo="Cancion", artista="Banda", album="A1", genero="", duracion=180.0,
                 mtime=1.0, agregado=1.0, leidas=True, pista=1, anio=2001, bitrate=0, frecuencia=0, canales=0, tamano=0),
            dict(ruta="/b/1.mp3", titulo="Cancion", artista="Banda", album="A2", genero="", duracion=181.0,
                 mtime=1.0, agregado=2.0, leidas=True, pista=2, anio=2002, bitrate=0, frecuencia=0, canales=0, tamano=0),
            dict(ruta="/c/otra.mp3", titulo="Otra", artista="Banda", album="A1", genero="", duracion=180.0,
                 mtime=1.0, agregado=3.0, leidas=True, pista=3, anio=2001, bitrate=0, frecuencia=0, canales=0, tamano=0),
        ])
        grupos = db2.buscar_duplicados()
        assert isinstance(grupos, list)
        assert len(grupos) == 1, grupos
        g = grupos[0]
        assert g["criterio"] == "Mismo artista/título/duración", g
        rutas = sorted(p["ruta"] for p in g["pistas"])
        assert rutas == ["/a/1.mp3", "/b/1.mp3"], g

        # sin duplicados
        db3 = BaseDatos(os.path.join(temporal, "b3.db"))
        db3.guardar_pistas([
            dict(ruta="/x/1.mp3", titulo="Uno", artista="A", album="X", genero="", duracion=100.0,
                 mtime=1.0, agregado=1.0, leidas=True, pista=1, anio=2001, bitrate=0, frecuencia=0, canales=0, tamano=0),
            dict(ruta="/x/2.mp3", titulo="Dos", artista="A", album="X", genero="", duracion=100.0,
                 mtime=1.0, agregado=2.0, leidas=True, pista=2, anio=2001, bitrate=0, frecuencia=0, canales=0, tamano=0),
        ])
        assert db3.buscar_duplicados() == []

        print("DB regresión: todo correcto.")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
