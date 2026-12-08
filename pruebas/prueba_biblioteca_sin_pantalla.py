"""Prueba la lógica de la ventana Biblioteca SIN pantalla: sustituye tkinter por piezas falsas
y usa una base de datos real. No sustituye una prueba con la ventana real.

Ejecutar:  python3 pruebas/prueba_biblioteca_sin_pantalla.py
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso  # noqa: E402

tk_falso.instalar()

from modulos.biblioteca import ModuloBiblioteca  # noqa: E402
from nucleo.configuracion import Configuracion  # noqa: E402
from nucleo.contexto import Contexto  # noqa: E402
from nucleo.eventos import BusEventos  # noqa: E402
from servicios import etiquetas  # noqa: E402
from servicios.base_datos import SIN_DATO, BaseDatos  # noqa: E402

etiquetas.mutagen_disponible = lambda: True  # aquí no está instalado; no importa para esta prueba

MB = 1048576


def main():
    temporal = tempfile.mkdtemp()
    try:
        config = Configuracion(os.path.join(temporal, "c.json"))
        config.establecer("carpeta_musica", "/m")
        db = BaseDatos(os.path.join(temporal, "b.db"))

        def fila(ruta, titulo, artista, album, genero, pista, anio, dur, agregado):
            return dict(ruta=ruta, titulo=titulo, artista=artista, album=album, genero=genero, duracion=dur,
                        mtime=1.0, agregado=agregado, leidas=True, pista=pista, anio=anio, bitrate=128,
                        frecuencia=44, canales=2, tamano=MB)

        db.guardar_pistas([
            fila("/m/Ana/Disco1/b.mp3", "Beta", "Ana", "Disco1", "Rock", 2, 2001, 200, 5),
            fila("/m/Ana/Disco1/a.mp3", "alfa", "Ana", "Disco1", "Rock", 1, 2001, 100, 4),
            fila("/m/Ana/Disco2/c.mp3", "Gamma", "Ana", "Disco2", "Rock", 0, 0, 300, 3),
            fila("/m/Luis/d.mp3", "Delta", "Luis", "Solo", "Pop", 7, 1999, 50, 2),
            fila("/m/suelta.mp3", "Zeta", "", "", "", 3, 2010, 10, 1),
        ])
        bus = BusEventos()
        recibidos = []
        bus.suscribir("agregar_pistas", lambda pistas, ya: recibidos.append((len(pistas), ya)))
        ctx = Contexto(None, config, bus, None, db)
        mb = ModuloBiblioteca(None, ctx)

        def titulos():
            return [mb._arbol.items[i]["values"][3] for i in mb._arbol.get_children()]

        def valores(arbol):
            return [arbol.items[i]["values"] for i in arbol.get_children()]

        # ---- columnas en el orden de Winamp: Artista, Álbum, Nº, Título, Año, Duración
        primera = mb._arbol.items[mb._arbol.get_children()[0]]["values"]
        assert primera == ("Ana", "Disco1", 1, "alfa", 2001, "1:40"), primera
        gamma = [v for v in valores(mb._arbol) if v[3] == "Gamma"][0]
        assert (gamma[2], gamma[4]) == ("", ""), gamma                     # 0 se muestra en blanco
        assert titulos() == ["alfa", "Beta", "Gamma", "Delta", "Zeta"]
        assert mb._estado.get().startswith("5 elementos [11:00] [5,00 MB] en "), mb._estado.get()

        # ---- paneles Artista y Álbum
        assert mb._izq == [("Ana", 2, 3), ("Luis", 1, 1), (SIN_DATO, 1, 1)], mb._izq
        izq = valores(mb._arbol_izq)
        assert izq[0][0] == "Todos (3 artistas)" and izq[0][2] == 5 and izq[1] == ("Ana", 2, 3)
        assert izq[3][0] == "(sin datos)"
        assert mb._albumes == [("Disco1", 2001, 2), ("Disco2", 0, 1), ("Solo", 1999, 1), (SIN_DATO, 2010, 1)], mb._albumes
        assert valores(mb._arbol_alb)[0][0] == "Todos (4 álbumes)"

        mb._arbol_izq._sel = ("0",)                                         # primera fila de datos: Ana
        mb._al_elegir_izquierda()
        assert sorted(titulos()) == ["Beta", "Gamma", "alfa"], titulos()
        assert [a[0] for a in mb._albumes] == ["Disco1", "Disco2"]          # los álbumes se limitan al artista
        mb._arbol_alb._sel = ("1",)
        mb._al_elegir_album()
        assert titulos() == ["Gamma"]
        mb._arbol_alb._sel = ("todos",)
        mb._al_elegir_album()
        assert len(titulos()) == 3
        mb._arbol_izq._sel = ("2",)                                         # sin artista
        mb._al_elegir_izquierda()
        assert titulos() == ["Zeta"]
        mb._arbol_izq._sel = ("todos",)
        mb._al_elegir_izquierda()
        assert len(titulos()) == 5

        # ---- búsqueda (también filtra los paneles) y «Limpiar búsqueda»
        mb._texto.set("delt")
        mb.refrescar()
        assert titulos() == ["Delta"] and [a[0] for a in mb._izq] == ["Luis"]
        assert mb._estado.get().startswith("1 elementos [0:50] [1,00 MB]")
        mb._limpiar_busqueda()
        assert len(titulos()) == 5 and mb._texto.get() == ""

        # ---- orden por columna: 1.er clic ascendente, 2.º descendente, otra columna vuelve a ascendente
        mb._ordenar_por("anio")
        assert titulos()[0] == "Delta" and titulos()[-1] == "Gamma", titulos()
        mb._ordenar_por("anio")
        assert mb._asc is False and titulos()[0] == "Zeta" and titulos()[-1] == "Gamma", titulos()
        mb._ordenar_por("titulo")
        assert mb._asc is True and titulos() == ["alfa", "Beta", "Delta", "Gamma", "Zeta"], titulos()
        mb._ordenar_por("duracion")
        assert titulos()[0] == "Zeta" and config.obtener("orden_columna") == "duracion"
        assert ModuloBiblioteca(None, ctx)._orden == "duracion"            # se recuerda al abrir de nuevo
        mb._ordenar_por("artista")
        mb._ordenar_por("artista")                                          # descendente: sin artista, al final
        assert titulos()[-1] == "Zeta"

        # ---- categorías
        mb._orden = None                                                    # orden natural (por fecha en «recientes»)
        mb._elegir_categoria("recientes")
        assert titulos()[0] == "Beta" and len(titulos()) == 5 and mb._categoria == "recientes"
        mb._elegir_categoria("genero")
        assert [g[0] for g in mb._izq] == ["Pop", "Rock", SIN_DATO]
        mb._arbol_izq._sel = ("1",)                                         # Rock
        mb._al_elegir_izquierda()
        assert sorted(titulos()) == ["Beta", "Gamma", "alfa"] and [a[0] for a in mb._albumes] == ["Disco1", "Disco2"]
        mb._elegir_categoria("todo")
        assert len(titulos()) == 5 and mb._filtro_izq is None            # al cambiar de categoría no queda filtro

        # ---- carpetas
        mb._ordenar_por("pista")
        mb._elegir_categoria("carpetas")
        arbol = mb._arbol_carp

        def nombres(padre=""):
            return [arbol.items[i]["text"] for i in arbol.get_children(padre)]

        raiz = arbol.get_children()[0]
        assert nombres() == ["m"] and nombres(raiz) == ["Ana", "Luis"], (nombres(), nombres(raiz))
        ana = [i for i in arbol.get_children(raiz) if arbol.items[i]["text"] == "Ana"][0]
        assert nombres(ana) == ["Disco1", "Disco2"]
        assert mb._carpeta_sel == "/m" and len(titulos()) == 5

        def elegir(ruta):
            iid = [i for i, r in mb._iid_carpeta.items() if r == ruta][0]
            arbol._sel = (iid,)
            mb._al_elegir_carpeta()

        elegir("/m/Ana")
        assert sorted(titulos()) == ["Beta", "Gamma", "alfa"], titulos()
        mb._subcarpetas.set(False)
        mb._cambio_subcarpetas()
        assert titulos() == []                                               # Ana solo tiene subcarpetas
        elegir("/m/Ana/Disco1")
        assert sorted(titulos()) == ["Beta", "alfa"]
        elegir("/m")
        assert titulos() == ["Zeta"]                                         # solo lo suelto en la raíz
        mb._subcarpetas.set(True)
        mb._cambio_subcarpetas()
        elegir("/m/Luis")
        assert titulos() == ["Delta"]
        mb._texto.set("zzz")
        mb.refrescar()
        assert titulos() == []
        mb._texto.set("")

        # ---- se recuerda la categoría, la carpeta y las subcarpetas
        elegir("/m/Ana")
        mb._subcarpetas.set(False)
        mb._cambio_subcarpetas()
        config2 = Configuracion(os.path.join(temporal, "c.json"))
        config2.cargar()
        assert (config2.obtener("biblioteca_vista"), config2.obtener("biblioteca_carpeta"),
                config2.obtener("biblioteca_subcarpetas")) == ("carpetas", "/m/Ana", False)
        mb2 = ModuloBiblioteca(None, Contexto(None, config2, BusEventos(), None, db))
        assert mb2._categoria == "carpetas" and mb2._carpeta_sel == "/m/Ana" and mb2._subcarpetas.get() is False

        # ---- enviar a la lista: sin selección, todo lo visible; con selección, solo eso
        mb._subcarpetas.set(True)
        mb._cambio_subcarpetas()
        mb._enviar(False)
        assert recibidos[-1] == (3, False), recibidos
        mb._arbol._sel = ("0",)
        mb._enviar(True)
        assert recibidos[-1] == (1, True), recibidos
        mb._arbol._sel = ()

        # ---- se reconstruye el árbol de carpetas conservando la elegida; una carpeta que ya no existe vuelve a la raíz
        mb._poblar_carpetas()
        assert mb._carpeta_sel == "/m/Ana"
        mb._carpeta_sel = "/m/Borrada"
        mb._elegir_categoria("carpetas")
        assert mb._carpeta_sel == "/m"

        print("Biblioteca (sin pantalla): todo correcto.")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
