"""Pruebas sin pantalla de Ctrl+A y del menú del clic derecho (biblioteca y lista de reproducción),
y de los datos de la ventana «Propiedades».  Ejecutar:  python3 pruebas/prueba_menus_contextuales.py"""
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso  # noqa: E402

tk_falso.instalar()

from interfaz import dialogos  # noqa: E402
from modulos.biblioteca import ModuloBiblioteca  # noqa: E402
from modulos.lista_reproduccion import ModuloLista  # noqa: E402
from nucleo import rutas  # noqa: E402
from nucleo.configuracion import Configuracion  # noqa: E402
from nucleo.contexto import Contexto  # noqa: E402
from nucleo.eventos import BusEventos  # noqa: E402
from servicios import etiquetas  # noqa: E402
from servicios.base_datos import BaseDatos  # noqa: E402

etiquetas.mutagen_disponible = lambda: True


class MotorFalso:
    def __init__(self):
        self.abiertos = []

    def cargar_y_reproducir(self, ruta): self.abiertos.append(ruta)
    def detener(self): pass
    def tiempo_ms(self): return 0
    def buscar(self, f): pass


def clic_derecho(y, x_root=300, y_root=400):
    return types.SimpleNamespace(x=10, y=y, x_root=x_root, y_root=y_root)


def main():
    temporal = tempfile.mkdtemp()
    try:
        rutas.RUTA_LISTA = os.path.join(temporal, "lista.json")
        rutas.RUTA_REDES = os.path.join(temporal, "redes.json")

        # ---------------- datos de «Propiedades» ----------------
        real = os.path.join(temporal, "tema.mp3")
        open(real, "wb").write(b"x" * 2048)
        uno = {"ruta": real, "titulo": "Canción", "artista": "Ana", "album": "Disco", "genero": "Rock", "anio": 2001,
               "pista": 3, "duracion": 207.0, "bitrate": 320, "frecuencia": 48, "canales": 2}
        d = dict(dialogos.datos_propiedades([uno]))
        assert d["Título"] == "Canción" and d["Año"] == "2001" and d["Nº de pista"] == "3" and d["Duración"] == "3:27"
        assert d["Calidad"] == "320 kbps · 48 kHz · estéreo" and d["Tamaño"] == "2,0 KB"       # el tamaño sale del archivo
        assert d["Formato"] == "MP3" and d["Carpeta"] == temporal and d["Archivo"] == "tema.mp3"
        vacia = dict(dialogos.datos_propiedades([{"ruta": "/no/existe/x", "titulo": "", "duracion": 0}]))
        assert vacia["Artista"] == "—" and vacia["Duración"] == "—" and vacia["Tamaño"] == "—" and "Calidad" not in vacia
        radio = dict(dialogos.datos_propiedades([{"ruta": "http://r.example/live", "titulo": "Radio"}]))
        assert radio["Dirección"] == "http://r.example/live" and "Carpeta" not in radio
        varias = dict(dialogos.datos_propiedades([uno, dict(uno, titulo="Otra", artista="Luis", tamano=1048576, duracion=60.0)]))
        assert varias["Canciones seleccionadas"] == "2" and varias["Duración total"] == "4:27"
        assert varias["Artistas"] == "2" and varias["Álbumes"] == "1" and varias["Carpeta"] == temporal
        assert varias["Tamaño total"] == "1,0 MB" and dialogos.datos_propiedades([]) == []
        assert dialogos.mostrar_propiedades(tk_falso.Widget(), [uno]) is not None               # la ventana se construye
        assert dialogos.mostrar_propiedades(tk_falso.Widget(), []) is None

        # ---------------- biblioteca ----------------
        config = Configuracion(os.path.join(temporal, "c.json"))
        config.establecer("carpeta_musica", "/m")
        db = BaseDatos(os.path.join(temporal, "b.db"))
        db.guardar_pistas([dict(ruta="/m/%s/%d.mp3" % (c, i), titulo="T%d" % i, artista="A", album="Al", genero="G",
                                duracion=10.0, mtime=1.0, agregado=float(i), leidas=True, pista=i, anio=2000,
                                bitrate=0, frecuencia=0, canales=0, tamano=0)
                           for i, c in enumerate(("X", "X", "Y", "Y"), 1)])
        bus = BusEventos()
        vistos = []
        bus.suscribir("agregar_pistas", lambda p, ya: vistos.append(("agregar", [x["titulo"] for x in p], ya)))
        bus.suscribir("agregar_pistas_siguiente", lambda p: vistos.append(("siguiente", [x["titulo"] for x in p])))
        motor = MotorFalso()
        mb = ModuloBiblioteca(None, Contexto(None, config, bus, motor, db))
        mostradas, copiadas, carpetas = [], [], []
        dialogos.mostrar_propiedades = lambda padre, pistas: mostradas.append([p["titulo"] for p in pistas])
        mb._copiar = copiadas.append
        mb._abrir_carpeta = carpetas.append
        arbol = mb._arbol
        assert len(arbol.get_children()) == 4

        # Ctrl+A selecciona todas las canciones
        assert mb._seleccionar_todo() == "break" and arbol.selection() == ("0", "1", "2", "3")
        arbol._sel = ()

        # clic derecho sobre una canción sin seleccionar: la selecciona y aparece el menú
        assert mb._menu_contextual(clic_derecho(y=45)) == "break"                                # fila 2 (20 px por fila)
        assert arbol.selection() == ("2",)
        menu = mb._crear_menu_contextual()
        assert menu.etiquetas() == ["Reproducir", "Reproducir a continuación", "Agregar a la lista", "Propiedades…",
                                    "Abrir carpeta contenedora", "Mostrar en Carpetas", "Copiar la ruta", "Seleccionar todo"]
        assert [e[1] for e in menu.entradas if e[0] == "separador"] == ["", ""]
        # con varias seleccionadas, un clic derecho sobre una de ellas respeta la selección
        arbol._sel = ("0", "1", "2")
        mb._menu_contextual(clic_derecho(y=25))
        assert arbol.selection() == ("0", "1", "2")
        menu = mb._crear_menu_contextual()
        assert "Copiar las rutas" in menu.etiquetas() and [e for e in menu.entradas if e[1] == "Mostrar en Carpetas"][0][3] == "disabled"
        menu.invocar("Reproducir")
        menu.invocar("Reproducir a continuación")
        menu.invocar("Agregar a la lista")
        assert vistos[-3:] == [("agregar", ["T1", "T2", "T3"], True), ("siguiente", ["T1", "T2", "T3"]),
                               ("agregar", ["T1", "T2", "T3"], False)]
        menu.invocar("Propiedades…")
        assert mostradas == [["T1", "T2", "T3"]]
        menu.invocar("Abrir carpeta contenedora")
        assert carpetas == ["/m/X"]                                                               # la de la primera seleccionada
        menu.invocar("Copiar las rutas")
        assert copiadas == ["/m/X/1.mp3\n/m/X/2.mp3\n/m/Y/3.mp3"]
        menu.invocar("Seleccionar todo")
        assert len(arbol.selection()) == 4
        # una sola: «Mostrar en Carpetas» lleva a su carpeta
        arbol._sel = ("2",)
        mb._crear_menu_contextual().invocar("Mostrar en Carpetas")
        assert mb._categoria == "carpetas" and mb._carpeta_sel == "/m/Y"
        assert sorted(mb._arbol.items[i]["values"][3] for i in mb._arbol.get_children()) == ["T3", "T4"]
        # en una zona vacía no hay menú; con la tecla de menú (sin coordenadas del ratón en la lista) también funciona
        mb._arbol._sel = ()
        assert mb._menu_contextual(clic_derecho(y=9999)) == "break"
        arbol._sel = ("0",)
        assert mb._menu_contextual(types.SimpleNamespace(x_root=5, y_root=6)) == "break"

        # ---------------- lista de reproducción ----------------
        cfg_l = Configuracion(os.path.join(temporal, "l.json"))
        bus_l = BusEventos()
        motor_l = MotorFalso()
        lista = ModuloLista(None, Contexto(None, cfg_l, bus_l, motor_l, None))
        archivos = []
        for i in range(4):
            ruta = os.path.join(temporal, "p%d.mp3" % i)
            open(ruta, "wb").close()
            archivos.append({"ruta": ruta, "titulo": "L%d" % i, "artista": "Ana", "album": "", "genero": "", "duracion": 60.0,
                             "pista": 0, "anio": 0})
        radio = {"ruta": "http://r.example/live", "titulo": "Radio", "artista": "", "album": "", "genero": "", "duracion": 0,
                 "pista": 0, "anio": 0}
        bus_l.emitir("agregar_pistas", archivos + [radio], False)
        copiadas_l, carpetas_l = [], []
        mostradas.clear()
        lista._copiar = copiadas_l.append
        lista._abrir_carpeta = carpetas_l.append
        arbol = lista._arbol
        assert lista._seleccionar_todo() == "break" and len(arbol.selection()) == 5           # Ctrl+A

        arbol._sel = ()
        assert lista._menu_contextual(clic_derecho(y=45)) == "break" and arbol.selection() == ("2",)
        menu = lista._crear_menu_contextual()
        assert menu.etiquetas() == ["Reproducir", "Quitar de la lista", "Propiedades…", "Abrir carpeta contenedora",
                                    "Copiar la ruta", "Seleccionar todo"]
        menu.invocar("Reproducir")
        assert motor_l.abiertos[-1] == archivos[2]["ruta"] and lista._indice == 2
        menu.invocar("Propiedades…")
        assert mostradas[-1] == ["L2"]
        menu.invocar("Abrir carpeta contenedora")
        assert carpetas_l == [temporal]
        menu.invocar("Copiar la ruta")
        assert copiadas_l == [archivos[2]["ruta"]]
        # con una radio sola, «Abrir carpeta» no se puede
        arbol._sel = ("4",)
        menu = lista._crear_menu_contextual()
        assert [e for e in menu.entradas if e[1] == "Abrir carpeta contenedora"][0][3] == "disabled"
        lista._abrir_carpeta_contenedora()
        assert carpetas_l == [temporal]
        # quitar desde el menú (la canción que suena sigue marcada)
        arbol._sel = ("0", "4")
        menu = lista._crear_menu_contextual()
        menu.invocar("Quitar de la lista")
        assert [p["titulo"] for p in lista._pistas] == ["L1", "L2", "L3"] and lista._pistas[lista._indice]["titulo"] == "L2"
        # «Reproducir a continuación» desde la biblioteca: justo después de la que suena
        bus_l.emitir("agregar_pistas_siguiente", [dict(archivos[0], titulo="NUEVA")])
        assert [p["titulo"] for p in lista._pistas] == ["L1", "L2", "NUEVA", "L3"] and lista._indice == 1
        lista._indice = -1                                                                        # si no suena nada: al final
        bus_l.emitir("agregar_pistas_siguiente", [dict(archivos[0], titulo="FINAL")])
        assert lista._pistas[-1]["titulo"] == "FINAL"
        arbol._sel = ()
        assert lista._menu_contextual(clic_derecho(y=9999)) == "break"                             # zona vacía: sin menú

        print("Menús contextuales y Ctrl+A (sin pantalla): todo correcto.")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
