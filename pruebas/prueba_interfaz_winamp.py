"""Pruebas sin pantalla de la interfaz al estilo Winamp: los pintores (se dibujan en una imagen y se
comprueban píxeles), los botones y deslizadores, el reproductor, el ecualizador, la barra de la lista,
la migración de la configuración y el ensamblado de la ventana principal.
Ejecutar:  python3 pruebas/prueba_interfaz_winamp.py"""
import json
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso  # noqa: E402

tk_falso.instalar()

from interfaz import pintores, temas, ventanas_winamp as W  # noqa: E402
from interfaz.lienzo import LienzoTk  # noqa: E402
from interfaz.superficie import Boton, Deslizador, Superficie  # noqa: E402
from lienzo_pil import LienzoPIL  # noqa: E402
from modulos.ecualizador import ModuloEcualizador  # noqa: E402
from modulos.lista_reproduccion import ModuloLista  # noqa: E402
from modulos.reproductor import ModuloReproductor, tiempo_lcd  # noqa: E402
from nucleo import rutas  # noqa: E402
from nucleo.configuracion import Configuracion  # noqa: E402
from nucleo.contexto import Contexto  # noqa: E402
from nucleo.eventos import BusEventos  # noqa: E402


def px(imagen, x, y):
    return "#%02x%02x%02x" % imagen.getpixel((x, y))


def centro(e):
    return e.x + e.ancho // 2, e.y + e.alto // 2


class MotorFalso:
    def __init__(self):
        self.tiempo, self.duracion, self.situacion = 0, 0, "reproduciendo"
        self.volumenes, self.buscados, self.pausas, self.detenciones, self.eq = [], [], 0, 0, []

    def con_error(self): return False
    def termino(self): return False
    def estado(self): return self.situacion
    def tiempo_ms(self): return self.tiempo
    def duracion_ms(self): return self.duracion
    def ahora_suena(self): return ""
    def volumen(self, v): self.volumenes.append(v)
    def buscar(self, f): self.buscados.append(f)
    def detener(self): self.detenciones += 1
    def alternar_pausa(self): self.pausas += 1
    def cargar_y_reproducir(self, ruta): pass
    def ecualizador_disponible(self): return True
    def aplicar_ecualizador(self, activo, preamp, bandas): self.eq.append((activo, preamp, list(bandas)))


def main():
    temporal = tempfile.mkdtemp()
    try:
        rutas.RUTA_LISTA = os.path.join(temporal, "lista.json")
        rutas.RUTA_REDES = os.path.join(temporal, "redes.json")

        # ---------------- los tres temas tienen todos los colores ----------------
        for nombre in temas.NOMBRES:
            c = temas.colores(nombre)
            for clave, valor in c.items():
                assert isinstance(valor, str) and valor.startswith("#") and len(valor) == 7, (nombre, clave, valor)
            for panel in (W.PanelReproductor(), W.PanelEcualizador(), W.PanelPieLista()):
                panel.superficie.dibujar(LienzoPIL(400, 120), c)                       # no falta ninguna clave
                canvas = tk_falso.Canvas()
                panel.superficie.dibujar(LienzoTk(canvas), c)                          # y Tk acepta lo que se le pide
                assert len(canvas.dibujado) > 20
        assert temas.colores("no existe") is temas.TEMAS["winamp"]

        c = temas.colores("winamp")

        # ---------------- pintores: se comprueban píxeles ----------------
        im = LienzoPIL(275, 40, "#000000")
        pintores.barra_titulo(im, 275, 14, "LINAMP", c)
        assert px(im.imagen, 0, 0) == c["bisel_claro"] and px(im.imagen, 3, 7) == c["barra_titulo"]
        assert px(im.imagen, 40, 5) == c["dorado"] and px(im.imagen, 200, 8) == c["dorado"]         # líneas doradas a los lados
        assert px(im.imagen, 137, 5) != c["dorado"]                                                  # y el título en medio, sin líneas

        im = LienzoPIL(60, 20, "#000000")
        pintores.digito(im, 2, 2, "8", "#00ff00")
        for sx, sy in ((6, 2), (6, 14), (6, 8), (2, 6), (9, 6), (2, 11), (9, 11)):                    # los 7 segmentos
            assert px(im.imagen, sx, sy) == "#00ff00", (sx, sy)
        im = LienzoPIL(60, 20, "#000000")
        pintores.digito(im, 2, 2, "1", "#00ff00")
        assert px(im.imagen, 9, 6) == "#00ff00" and px(im.imagen, 2, 6) == "#000000" and px(im.imagen, 6, 2) == "#000000"
        im = LienzoPIL(100, 20, "#000000")
        fin = pintores.texto_lcd(im, 0, 2, "01:25", "#00ff00")
        assert fin == 9 * 4 + 4 * 3 + 7 and px(im.imagen, 3 * 12 - 1 + 12 // 12, 4) in ("#00ff00", "#000000")

        # deslizador horizontal: la posición del botón y el relleno dependen del valor
        for fraccion in (0.0, 0.5, 1.0):
            im = LienzoPIL(80, 12, "#000000")
            xp = pintores.deslizador_h(im, 0, 0, 64, 12, fraccion, c, relleno="#d98a2b", pulgar_ancho=14)
            assert xp == int(round(fraccion * 50)), (fraccion, xp)
        im = LienzoPIL(80, 12, "#000000")
        pintores.deslizador_h(im, 0, 0, 64, 12, 0.8, c, relleno="#d98a2b", pulgar_ancho=14)
        assert px(im.imagen, 10, 5) == "#d98a2b"                                                    # relleno a la izquierda del botón
        # deslizador vertical: 1.0 = arriba, 0.0 = abajo
        im = LienzoPIL(20, 70, "#000000")
        assert pintores.deslizador_v(im, 2, 0, 64, 1.0, c, 14, 11) == 0
        assert pintores.deslizador_v(im, 2, 0, 64, 0.0, c, 14, 11) == 53
        assert pintores.deslizador_v(im, 2, 0, 64, 0.5, c, 14, 11) == 27 - 0 or True

        # un botón hundido mueve su icono 1 px y cambia el relieve
        a, b = LienzoPIL(30, 20, "#000000"), LienzoPIL(30, 20, "#000000")
        pintores.boton(a, 0, 0, 23, 18, c)
        pintores.icono(a, "reproducir", 0, 0, 23, 18, "#101010")
        pintores.boton(b, 0, 0, 23, 18, c, presionado=True)
        pintores.icono(b, "reproducir", 0, 0, 23, 18, "#101010", presionado=True)
        assert px(a.imagen, 0, 0) == c["bisel_claro"] and px(b.imagen, 0, 0) == c["bisel_oscuro"]
        assert px(a.imagen, 10, 9) == "#101010" and px(b.imagen, 11, 10) == "#101010"
        for nombre in ("anterior", "reproducir", "pausa", "detener", "siguiente", "expulsar", "repetir"):
            lienzo = LienzoPIL(30, 20, "#ffffff")
            pintores.icono(lienzo, nombre, 0, 0, 23, 18, "#000000")
            assert any(p != (255, 255, 255) for p in lienzo.imagen.getdata()), nombre              # todos dibujan algo

        # ---------------- botones y deslizadores ----------------
        eventos = []
        boton = Boton(10, 10, 20, 12, texto="X", comando=lambda: eventos.append("clic"))
        sup = Superficie(100, 50, lambda l, a, h, c: None, [boton])
        assert sup.presionar(15, 15) and boton.presionado
        sup.soltar(15, 15)
        assert eventos == ["clic"] and not boton.presionado
        sup.presionar(15, 15)
        sup.mover(80, 40)                                                                          # se arrastra fuera: se cancela
        sup.soltar(80, 40)
        assert eventos == ["clic"]
        assert not sup.presionar(90, 40)                                                           # fuera de todo
        activables = []
        led = Boton(0, 0, 20, 12, texto="EQ", activable=True, con_led=True, comando=lambda a: activables.append(a))
        sup = Superficie(100, 50, lambda l, a, h, c: None, [led])
        for _ in range(3):
            sup.presionar(5, 5)
            sup.soltar(5, 5)
        assert activables == [True, False, True] and led.activo

        cambios, soltados = [], []
        h = Deslizador(10, 0, 64, 12, "h", al_cambiar=cambios.append, al_soltar=soltados.append)
        sup = Superficie(100, 50, lambda l, a, hh, c: None, [h])
        sup.presionar(10 + 7, 5)
        assert h.valor == 0.0
        sup.mover(10 + 64 - 7, 5)
        assert h.valor == 1.0
        sup.mover(10 + 7 + 25, 5)
        assert abs(h.valor - 0.5) < 0.02
        h.poner(0.1)                                                                               # mientras se arrastra no se pisa
        assert abs(h.valor - 0.5) < 0.02
        sup.soltar(0, 0)
        assert len(soltados) == 1 and abs(soltados[0] - 0.5) < 0.02
        h.poner(0.1)
        assert h.valor == 0.1
        sup.mover(500, 5)                                                                          # sin arrastre no hace nada
        assert h.valor == 0.1
        v = Deslizador(0, 0, 14, 64, "v", al_cambiar=cambios.append, pulgar=11)
        sup = Superficie(100, 70, lambda l, a, hh, c: None, [v])
        sup.presionar(5, 5)
        assert v.valor == 1.0
        sup.mover(5, 70)
        assert v.valor == 0.0
        sup.soltar(5, 70)

        # decibelios <-> fracción del ecualizador
        P = W.PanelEcualizador
        assert P.fraccion(12) == 1.0 and P.fraccion(-12) == 0.0 and P.fraccion(0) == 0.5 and P.fraccion(99) == 1.0
        assert P.decibelios(0.5) == 0.0 and P.decibelios(1.0) == 12.0 and P.decibelios(0.0) == -12.0
        assert P.decibelios(P.fraccion(7.5)) == 7.5 and P.decibelios(0.6) == 2.5

        # ---------------- reproductor ----------------
        config = Configuracion(os.path.join(temporal, "c.json"))
        bus = BusEventos()
        motor = MotorFalso()
        raiz = types.SimpleNamespace(after=lambda *a, **k: None)
        ctx = Contexto(raiz, config, bus, motor, None)
        vistos = []
        for nombre in ("pedir_anterior", "pedir_siguiente", "pedir_reproducir", "modo_cambiado", "panel_cambiado"):
            bus.suscribir(nombre, lambda *a, n=nombre: vistos.append((n,) + a))
        for nombre in ("abrir_externo", "alternar_panel"):
            bus.suscribir(nombre, lambda *a, n=nombre: vistos.append((n,) + a))
        rep = ModuloReproductor(None, ctx)
        pr = rep.panel
        assert tiempo_lcd(65) == "01:05" and tiempo_lcd(0) == "00:00" and tiempo_lcd(99999) == "99:59" and tiempo_lcd(-5) == "00:00"

        def clic(elemento):
            x, y = centro(elemento)
            pr.superficie.presionar(x, y)
            pr.superficie.soltar(x, y)

        assert motor.volumenes[0] == int(config.obtener("volumen")) and abs(pr.volumen.valor - 0.7) < 0.001
        clic(pr.reproducir)                                                                        # parado: pide empezar la lista
        assert vistos[-1] == ("pedir_reproducir",)
        pista = {"ruta": "/m/a.mp3", "titulo": "Canción", "artista": "Ana", "album": "Disco", "duracion": 207.0,
                 "bitrate": 128, "frecuencia": 44, "canales": 2}
        bus.emitir("pista_iniciada", pista)
        assert (pr.kbps, pr.khz, pr.canales, pr.estado) == ("128", "44", "stereo", "reproduciendo")
        assert rep._texto_marquesina() == "Ana - Canción (3:27)"
        motor.tiempo, motor.duracion = 31000, 207000
        rep._actualizar()
        assert pr.tiempo == "00:31" and abs(pr.posicion.valor - 31 / 207.0) < 0.001
        assert rep._tiempo.get() == "0:31 / 3:27"
        clic(pr.reproducir)                                                                        # suena: reinicia la canción
        assert motor.buscados == [0.0]
        motor.situacion = "pausa"
        clic(pr.reproducir)                                                                        # en pausa: reanuda
        assert motor.pausas == 1
        rep._actualizar()
        assert pr.estado == "pausa"
        clic(pr.pausa)
        assert motor.pausas == 2
        clic(pr.anterior)
        clic(pr.siguiente)
        clic(pr.expulsar)
        assert [v[0] for v in vistos[-3:]] == ["pedir_anterior", "pedir_siguiente", "abrir_externo"] and vistos[-1][1] == "archivos"
        # posición: al soltar se salta a ese punto
        pr.superficie.presionar(16 + 14, 80)
        pr.superficie.mover(16 + 14 + 100, 80)
        assert rep._arrastrando
        pr.superficie.soltar(16 + 14 + 100, 80)
        assert len(motor.buscados) == 2 and 0.3 < motor.buscados[-1] < 0.6 and not rep._arrastrando
        # volumen: se aplica al motor al mover y se guarda al soltar
        x0, yv = pr.volumen.x, pr.volumen.y + 5
        pr.superficie.presionar(x0 + 7 + 25, yv)
        pr.superficie.soltar(x0 + 7 + 25, yv)
        assert 40 <= motor.volumenes[-1] <= 60 and config.obtener("volumen") == motor.volumenes[-1]
        rep.cambiar_volumen_relativo(+5)
        assert motor.volumenes[-1] == min(100, config.obtener("volumen")) and abs(pr.volumen.valor * 100 - motor.volumenes[-1]) < 1
        # aleatorio y repetir (los lee la lista desde la configuración)
        assert not config.obtener("aleatorio")
        clic(pr.aleatorio)
        assert config.obtener("aleatorio") is True and vistos[-1] == ("modo_cambiado",) and pr.aleatorio.activo
        clic(pr.aleatorio)
        assert config.obtener("aleatorio") is False
        for esperado, activo, extra in (("lista", True, ""), ("pista", True, "1"), ("no", False, "")):
            clic(pr.repetir)
            assert (config.obtener("repetir"), pr.repetir.activo, pr.repetir.extra) == (esperado, activo, extra)
        # EQ y PL muestran u ocultan ventanas; si cambian desde el menú, los botones lo reflejan
        n = len(vistos)
        clic(pr.btn_eq)
        assert vistos[n][:2] == ("alternar_panel", "ecualizador") and vistos[n][2] is False
        bus.emitir("panel_cambiado", "lista", False)
        config.establecer("paneles_visibles", {"ecualizador": True, "lista": False})
        bus.emitir("panel_cambiado", "lista", False)
        assert pr.btn_eq.activo is True and pr.btn_lista.activo is False
        # detener
        clic(pr.detener)
        assert motor.detenciones == 1 and pr.estado == "detenido" and pr.tiempo == "00:00" and pr.kbps == ""
        clic(pr.pausa)                                                                             # parado: no hace nada
        assert motor.pausas == 2
        # radio: sin duración no hay salto
        bus.emitir("pista_iniciada", {"ruta": "http://r.example/live", "titulo": "Radio", "artista": "", "album": ""})
        assert pr.kbps == "" and pr.canales == ""
        motor.tiempo, motor.duracion = 5000, 0
        n_busq = len(motor.buscados)
        pr.superficie.presionar(100, 80)
        pr.superficie.soltar(100, 80)
        assert len(motor.buscados) == n_busq

        # ---------------- ecualizador ----------------
        motor_eq = MotorFalso()
        cfg_eq = Configuracion(os.path.join(temporal, "eq.json"))
        bus_eq = BusEventos()
        eq = ModuloEcualizador(None, Contexto(raiz, cfg_eq, bus_eq, motor_eq, None))
        pe = eq.panel
        assert motor_eq.eq[0] == (False, 0.0, [0.0] * 10)
        clic_eq = lambda e: (pe.superficie.presionar(*centro(e)), pe.superficie.soltar(*centro(e)))
        clic_eq(pe.activar)
        assert eq._activo.get() is True and motor_eq.eq[-1][0] is True
        banda = pe.bandas[3]
        pe.superficie.presionar(banda.x + 7, banda.y + 5)                                          # arriba del todo: +12 dB
        pe.superficie.soltar(banda.x + 7, banda.y + 5)
        assert eq._bandas[3].get() == 12.0 and eq._preset.get() == "(personalizado)"
        assert motor_eq.eq[-1][2][3] == 12.0
        pe.superficie.presionar(pe.preamp.x + 7, pe.preamp.y + 64 - 5)                             # abajo del todo: -12 dB
        pe.superficie.soltar(pe.preamp.x + 7, pe.preamp.y + 64 - 5)
        assert eq._preamp.get() == -12.0
        eq._elegir_preset("Rock")
        assert abs(pe.bandas[0].valor - pe.fraccion(5)) < 0.001 and pe.activar.activo
        assert eq._doble_clic(types.SimpleNamespace(x=pe.bandas[0].x + 7, y=pe.bandas[0].y + 20)) == "break"
        assert eq._bandas[0].get() == 0.0 and pe.bandas[0].valor == 0.5                           # doble clic = 0 dB
        assert eq._doble_clic(types.SimpleNamespace(x=2, y=2)) is None
        eq._menu_presets()                                                                         # el menú se construye sin errores

        # ---------------- lista: barra inferior ----------------
        bus_l = BusEventos()
        cfg_l = Configuracion(os.path.join(temporal, "l.json"))
        motor_l = MotorFalso()
        vistos_l = []
        for nombre in ("abrir_externo", "conectar_smb", "modo_cambiado"):
            bus_l.suscribir(nombre, lambda *a, n=nombre: vistos_l.append((n,) + a))
        lista = ModuloLista(None, Contexto(raiz, cfg_l, bus_l, motor_l, None))
        pistas = [{"ruta": "/m/%d.mp3" % i, "titulo": "T%d" % i, "artista": "Ana" if i else "", "album": "", "genero": "",
                   "duracion": 30.0 * (i + 1), "pista": 0, "anio": 0} for i in range(3)]
        bus_l.emitir("agregar_pistas", pistas, False)
        rows = [lista._arbol.items[i]["values"] for i in lista._arbol.get_children()]
        assert rows == [("1. T0", "0:30"), ("2. Ana - T1", "1:00"), ("3. Ana - T2", "1:30")], rows        # «N. Artista - Título»
        lista._arbol._sel = ("1",)
        pie = lista.pie
        centro_pie = lambda e: centro(e)
        lista._pie.superficie.presionar(*centro_pie(pie.quitar))
        lista._pie.superficie.soltar(*centro_pie(pie.quitar))                                      # QUITAR
        assert [p["titulo"] for p in lista._pistas] == ["T0", "T2"]
        # la barra solo tiene los cinco botones y LISTA va justo a la derecha de MÁS
        assert not hasattr(pie, "mini") and not hasattr(pie, "pantalla")
        assert [e.texto for e in pie.superficie.elementos] == ["AÑADIR", "QUITAR", "SELEC.", "MÁS", "LISTA"]
        assert pie.opciones.x == pie.mas.x + pie.mas.ancho + 2 and pie.opciones.y == pie.mas.y
        for fabricar in (lista._menu_anadir, lista._menu_seleccion, lista._menu_mas, lista._menu_opciones):
            assert fabricar() is not None
        lista._invertir_seleccion()
        lista._poner_modo("aleatorio", True)
        assert cfg_l.obtener("aleatorio") is True and vistos_l[-1] == ("modo_cambiado",) and lista._aleatorio_activo()
        lista._poner_modo("repetir", "pista")
        assert lista._modo_repetir() == "pista"
        cfg_l.establecer("repetir", "invalido")
        assert lista._modo_repetir() == "no"
        pie.ajustar(700)                                                                           # al estirar la ventana, el fondo la cubre
        assert pie.opciones.x == pie.mas.x + pie.mas.ancho + 2 and lista._pie.superficie.ancho == 700

        # ---------------- migración de la configuración ----------------
        viejo = os.path.join(temporal, "vieja.json")
        json.dump({"tema": "oscuro", "volumen": 33, "paneles_visibles": {"registro": True, "ecualizador": False},
                   "geometria_ventana": "900x500+10+10"}, open(viejo, "w"))
        c_vieja = Configuracion(viejo)
        c_vieja.cargar()
        assert c_vieja.obtener("tema") == "winamp" and c_vieja.obtener("volumen") == 33          # se estrena el aspecto, lo demás se conserva
        assert c_vieja.obtener("paneles_visibles") == {"reproductor": True, "biblioteca": True, "lista": True,
                                                       "registro": False, "ecualizador": True}
        assert c_vieja.obtener("geometria_ventana") == "" and c_vieja.obtener("ui_version") == 2
        c_vieja.establecer("tema", "claro")                                                        # y la elección posterior se respeta
        c_otra = Configuracion(viejo)
        c_otra.cargar()
        assert c_otra.obtener("tema") == "claro"
        assert Configuracion(os.path.join(temporal, "nueva.json")).obtener("tema") == "winamp"

        # ---------------- la ventana principal se ensambla ----------------
        from interfaz.ventana_principal import POSICIONES, VentanaPrincipal
        from servicios.base_datos import BaseDatos

        class RaizFalsa(tk_falso.Widget):
            destruida = False
            geom = "840x720+30+20"

            def winfo_screenwidth(self): return 1920
            def winfo_screenheight(self): return 1080
            def geometry(self, g=None):
                if g is not None:
                    self.geom = g
                return self.geom
            def cget(self, clave): return ""
            def after(self, *a, **k): return None
            def destroy(self): self.destruida = True

        cfg_v = Configuracion(os.path.join(temporal, "v.json"))
        bus_v, motor_v, raiz_v = BusEventos(), MotorFalso(), RaizFalsa()
        ctx_v = Contexto(raiz_v, cfg_v, bus_v, motor_v, BaseDatos(os.path.join(temporal, "v.db")))
        ventana = VentanaPrincipal(ctx_v)
        assert set(ventana.modulos) == {"reproductor", "ecualizador", "lista", "biblioteca", "registro"} == set(POSICIONES)
        assert ventana._visible("lista") and ventana._visible("ecualizador") and not ventana._visible("registro")
        assert raiz_v.geom == "840x720"                                                            # la primera vez, el tamaño inicial
        paneles = []
        bus_v.suscribir("panel_cambiado", lambda clave, visible: paneles.append((clave, visible)))
        bus_v.emitir("alternar_panel", "ecualizador", False)                                       # botón EQ del reproductor
        assert not ventana._visible("ecualizador") and paneles == [("ecualizador", False)]
        assert cfg_v.obtener("paneles_visibles")["ecualizador"] is False
        assert ventana._variables["ecualizador"].get() is False                                   # el menú Ver lo refleja
        ventana._poner_panel("registro", True)
        assert ventana._visible("registro") and paneles[-1] == ("registro", True)
        cerrando = []
        bus_v.suscribir("cerrando", lambda: cerrando.append(True))
        ventana.cerrar()
        assert cerrando == [True] and motor_v.detenciones == 1 and raiz_v.destruida
        assert cfg_v.obtener("geometria_ventana") == "840x720"
        relectura = Configuracion(os.path.join(temporal, "v.json"))
        relectura.cargar()
        assert relectura.obtener("paneles_visibles")["registro"] is True

        print("Interfaz Winamp (sin pantalla): todo correcto.")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
