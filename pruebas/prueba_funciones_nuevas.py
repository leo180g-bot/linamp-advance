"""Pruebas sin pantalla de: arrastrar a la lista, tecla Supr, guardado de la lista y de
los ajustes, ecualizador y tamaño de ventana.  Ejecutar:
    python3 pruebas/prueba_funciones_nuevas.py
"""
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tk_falso  # noqa: E402

tk_falso.instalar()

from interfaz.geometria import geometria_segura  # noqa: E402
from modulos import ecualizador as eq_mod  # noqa: E402
from modulos.biblioteca import ModuloBiblioteca  # noqa: E402
from modulos.ecualizador import ModuloEcualizador  # noqa: E402
from modulos.lista_reproduccion import ModuloLista  # noqa: E402
from nucleo import rutas  # noqa: E402
from nucleo.configuracion import Configuracion  # noqa: E402
from nucleo.contexto import Contexto  # noqa: E402
from nucleo.eventos import BusEventos  # noqa: E402
from servicios.base_datos import BaseDatos  # noqa: E402


class MotorFalso:
    def __init__(self, eq=True):
        self.abiertos, self.llamadas_eq, self.eq = [], [], eq

    def cargar_y_reproducir(self, ruta):
        self.abiertos.append(ruta)

    def detener(self):
        pass

    def tiempo_ms(self):
        return 0

    def buscar(self, f):
        pass

    def ecualizador_disponible(self):
        return self.eq

    def aplicar_ecualizador(self, activo, preamp, bandas):
        self.llamadas_eq.append((activo, preamp, list(bandas)))


def evento(x=0, y=0, x_root=0, y_root=0, state=0):
    return types.SimpleNamespace(x=x, y=y, x_root=x_root, y_root=y_root, state=state)


def nueva_lista(config, motor):
    return ModuloLista(None, Contexto(None, config, BusEventos(), motor, None))


def probar_motor_con_vlc_falso():
    """El motor real contra un 'vlc' falso: comprueba cómo se arma y aplica el ecualizador."""
    class EQ:
        def __init__(self):
            self.preamp, self.amps = None, {}

        def set_preamp(self, v):
            self.preamp = v

        def set_amp_at_index(self, v, i):
            self.amps[i] = v

    class Reproductor:
        eq = None

        def set_equalizer(self, eq):
            self.eq = eq
            return 0

        def audio_set_volume(self, v):
            pass

    reproductor = Reproductor()
    vlc = types.ModuleType("vlc")
    vlc.Instance = lambda *a: types.SimpleNamespace(media_player_new=lambda: reproductor)
    vlc.AudioEqualizer = EQ
    vlc.State = types.SimpleNamespace(Playing=1, Paused=2, Ended=3, Error=4)
    sys.modules["vlc"] = vlc
    from servicios.motor_audio import MotorAudio, MotorAudioError
    motor = MotorAudio(50)
    assert motor.ecualizador_disponible()
    motor.aplicar_ecualizador(True, 3, list(range(-5, 5)))
    assert reproductor.eq.preamp == 3.0 and reproductor.eq.amps == {i: float(i - 5) for i in range(10)}
    motor.aplicar_ecualizador(False, 3, [5] * 10)               # desactivado: queda plano
    assert reproductor.eq.preamp is None and reproductor.eq.amps == {}
    motor.aplicar_ecualizador(True, 99, [-99] + [0] * 9)         # se limita a ±20 dB
    assert reproductor.eq.preamp == 20.0 and reproductor.eq.amps[0] == -20.0
    del vlc.AudioEqualizer                                       # python-vlc antiguo
    assert not motor.ecualizador_disponible()
    try:
        motor.aplicar_ecualizador(True, 0, [0] * 10)
        raise AssertionError("debía fallar")
    except MotorAudioError:
        pass
    del sys.modules["vlc"]


def main():
    temporal = tempfile.mkdtemp()
    try:
        rutas.RUTA_LISTA = os.path.join(temporal, "lista.json")
        config = Configuracion(os.path.join(temporal, "c.json"))
        bus = BusEventos()
        motor = MotorFalso()
        ctx = Contexto(None, config, bus, motor, None)

        # ---------------- tamaño de ventana ----------------
        assert geometria_segura("940x640+100+50", 1920, 1080) == "940x640+100+50"
        assert geometria_segura("940x640+2500+50", 1920, 1080) == "940x640"      # fuera de pantalla
        assert geometria_segura("940x640+-8+-8", 1920, 1080) == "940x640+-8+-8"
        assert geometria_segura("3000x2000", 1920, 1080) == "1920x1080"
        assert geometria_segura("10x10", 1920, 1080) == "" and geometria_segura("x", 1, 1) == ""
        assert geometria_segura("", 1920, 1080) == ""

        # ---------------- lista: guardado entre sesiones ----------------
        def pista(n):
            ruta = os.path.join(temporal, "p%d.mp3" % n)
            open(ruta, "wb").close()
            return {"ruta": ruta, "titulo": "T%d" % n, "artista": "A", "album": "Al", "genero": "G",
                    "duracion": 60.0 + n, "pista": n, "anio": 2000 + n, "agregado": 1.0}

        p = [pista(n) for n in range(1, 8)]
        lista = ModuloLista(None, ctx)
        assert lista._pistas == []
        bus.emitir("agregar_pistas", p[:3], False)
        assert [x["titulo"] for x in lista._pistas] == ["T1", "T2", "T3"]
        lista._guardar_ahora()
        assert os.path.exists(rutas.RUTA_LISTA)
        otra = nueva_lista(config, motor)
        assert [x["titulo"] for x in otra._pistas] == ["T1", "T2", "T3"] and otra._indice == -1
        assert otra._pistas[1]["anio"] == 2002 and "agregado" not in otra._pistas[1]

        lista._reproducir(1, manual=True)                      # suena la 2.ª
        assert motor.abiertos[-1] == p[1]["ruta"]
        lista._guardar_ahora()
        assert nueva_lista(config, motor)._indice == 1             # también se recuerda cuál era

        # cerrar guarda aunque haya un cambio pendiente
        lista._pistas.append(_pista_extra := dict(p[3]))
        bus.emitir("cerrando")
        assert len(nueva_lista(config, motor)._pistas) == 4
        lista._pistas.pop()
        lista._guardar_ahora()

        # ---------------- lista: soltar canciones arrastradas ----------------
        lista.winfo_rootx = lambda: 100
        lista.winfo_rooty = lambda: 50
        lista.winfo_width = lambda: 400
        lista.winfo_height = lambda: 300
        a = lista._arbol
        a.winfo_rootx, a.winfo_rooty = (lambda: 100), (lambda: 80)
        a.winfo_width, a.winfo_height = (lambda: 400), (lambda: 250)

        bus.emitir("arrastre_soltado", [p[3], p[4]], 150, 80 + 25)   # sobre la fila 2 (índice 1)
        assert [x["titulo"] for x in lista._pistas] == ["T1", "T4", "T5", "T2", "T3"]
        assert lista._indice == 3 and lista._pistas[lista._indice]["titulo"] == "T2"  # la que suena sigue marcada

        bus.emitir("arrastre_soltado", [p[5]], 900, 105)               # fuera de la lista: nada
        assert len(lista._pistas) == 5
        bus.emitir("arrastre_soltado", [p[5]], 150, 80 + 190)          # zona vacía debajo de las filas: al final
        assert [x["titulo"] for x in lista._pistas][-1] == "T6" and len(lista._pistas) == 6
        bus.emitir("arrastre_soltado", [p[6]], 150, 51)                # sobre el título de la lista (no hay fila): al final
        assert lista._pistas[-1]["titulo"] == "T7"
        lista.agregar([p[0]], False, 0)                                # al principio
        assert lista._pistas[0]["titulo"] == "T1" and lista._indice == 4

        # ---------------- tecla Supr ----------------
        antes = [x["titulo"] for x in lista._pistas]
        sonando = lista._pistas[lista._indice]["titulo"]
        a._sel = ("0", "2")
        assert lista._tecla_suprimir() == "break"
        assert len(lista._pistas) == len(antes) - 2
        assert lista._pistas[lista._indice]["titulo"] == sonando       # la que suena sigue marcada
        a._sel = ()
        n = len(lista._pistas)
        lista._tecla_suprimir()                                         # sin selección: no pasa nada
        assert len(lista._pistas) == n
        a._sel = tuple(str(i) for i in range(n))                        # quitar todas, también la que suena
        lista._tecla_suprimir()
        assert lista._pistas == [] and lista._indice == -1
        lista._guardar_ahora()
        assert nueva_lista(config, motor)._pistas == []

        # archivo dañado o con entradas inválidas: no rompe el arranque
        open(rutas.RUTA_LISTA, "w").write("{{{ no es json")
        assert nueva_lista(config, motor)._pistas == []
        import json
        json.dump({"indice": 99, "pistas": [{"ruta": p[0]["ruta"], "duracion": "x"}, 5, {"titulo": "sin ruta"},
                                           {"ruta": p[1]["ruta"], "titulo": "ok"}]}, open(rutas.RUTA_LISTA, "w"))
        rara = nueva_lista(config, motor)
        assert [x["titulo"] for x in rara._pistas] == ["ok"] and rara._indice == -1

        # ---------------- biblioteca: arrastrar ----------------
        db = BaseDatos(os.path.join(temporal, "b.db"))
        filas = [dict(ruta="/m/%d.mp3" % i, titulo="C%d" % i, artista="X", album="Y", genero="", duracion=10.0,
                      mtime=1.0, agregado=float(i), leidas=True, pista=i, anio=2000) for i in range(5)]
        db.guardar_pistas(filas)
        config.establecer("carpeta_musica", "/m")
        ctx2 = Contexto(None, config, bus, motor, db)
        mb = ModuloBiblioteca(None, ctx2)
        soltadas = []
        bus.suscribir("arrastre_soltado", lambda ps, x, y: soltadas.append((len(ps), x, y)))
        arbol = mb._arbol
        arbol._sel = ("0", "1", "2")

        assert mb._pulsar(evento(y=25, x_root=10, y_root=10)) == "break"      # fila ya seleccionada: se conserva
        assert arbol._sel == ("0", "1", "2")
        assert mb._arrastrar(evento(x_root=12, y_root=10)) is None             # movimiento mínimo: aún no es arrastre
        assert mb._arrastrar(evento(x_root=60, y_root=10)) == "break"          # ya arrastra
        assert arbol.opciones.get("cursor") == "hand2"
        assert mb._soltar(evento(x_root=500, y_root=300)) == "break"
        assert soltadas == [(3, 500, 300)] and arbol.opciones.get("cursor") == ""
        assert arbol._sel == ("0", "1", "2")                                    # el arrastre no toca la selección

        mb._pulsar(evento(y=25, x_root=10, y_root=10))                          # clic simple sobre una seleccionada
        mb._soltar(evento(x_root=10, y_root=10))
        assert arbol._sel == ("1",) and len(soltadas) == 1                      # queda solo esa fila, sin arrastre

        assert mb._pulsar(evento(y=65, x_root=10, y_root=10)) is None           # fila no seleccionada: selección normal
        assert mb._pulsar(evento(y=25, state=0x0004)) is None and mb._arrastre is None   # Ctrl: selección normal
        assert mb._pulsar(evento(y=500)) is None and mb._arrastre is None       # fuera de las filas
        assert mb._arrastrar(evento()) is None and mb._soltar(evento()) is None

        # ---------------- biblioteca: recuerda vista, orden y carpeta ----------------
        mb._elegir_categoria("carpetas")
        mb._ordenar_por("titulo")
        mb._subcarpetas.set(False)
        mb._cambio_subcarpetas()
        config2 = Configuracion(os.path.join(temporal, "c.json"))
        config2.cargar()
        assert config2.obtener("biblioteca_vista") == "carpetas"
        assert config2.obtener("biblioteca_subcarpetas") is False
        assert config2.obtener("orden_columna") == "titulo"
        assert config2.obtener("biblioteca_carpeta") == "/m"
        mb2 = ModuloBiblioteca(None, Contexto(None, config2, bus, motor, db))
        assert mb2._vista_actual() == "carpetas"
        assert mb2._subcarpetas.get() is False and mb2._orden == "titulo"

        # ---------------- ecualizador ----------------
        config3 = Configuracion(os.path.join(temporal, "eq.json"))
        motor3 = MotorFalso()
        bus3 = BusEventos()
        ctx3 = Contexto(None, config3, bus3, motor3, None)
        eq = ModuloEcualizador(None, ctx3)
        assert motor3.llamadas_eq[0] == (False, 0.0, [0.0] * 10)               # al abrir se aplica lo guardado

        eq._activo.set(True)
        eq._elegir_preset("Rock")
        esperado = [p_ for p_ in eq_mod.PRESETS if p_[0] == "Rock"][0]
        activo, preamp, bandas = motor3.llamadas_eq[-1]
        assert activo is True and bandas == [float(b) for b in esperado[2]] and preamp == esperado[1]
        assert preamp == -round(5 * 0.5) and eq._preset.get() == "Rock"

        eq._bandas[3].set(7.3)
        eq._al_mover(4)                                                          # columna 4 = banda 4 (índice 3)
        assert eq._bandas[3].get() == 7.5 and eq._preset.get() == eq_mod.PERSONALIZADO
        assert motor3.llamadas_eq[-1][2][3] == 7.5
        eq._preamp.set(-30.0)
        eq._al_mover(0)
        assert eq._preamp.get() == -12.0                                         # dentro del rango
        eq._guardar_ahora()

        cfg_eq = Configuracion(os.path.join(temporal, "eq.json"))
        cfg_eq.cargar()
        eq_b = ModuloEcualizador(None, Contexto(None, cfg_eq, BusEventos(), MotorFalso(), None))
        assert eq_b._activo.get() is True and eq_b._bandas[3].get() == 7.5 and eq_b._preamp.get() == -12.0
        assert eq_b._preset.get() == eq_mod.PERSONALIZADO

        # presets propios
        eq._pedir_nombre = lambda: "Mi mezcla"
        eq._guardar_preset()
        assert "Mi mezcla" in eq._nombres_presets() and eq._preset.get() == "Mi mezcla"
        assert config3.obtener("eq_presets_usuario")["Mi mezcla"]["bandas"][3] == 7.5
        eq._elegir_preset("Plano")
        assert all(b.get() == 0 for b in eq._bandas) and eq._preamp.get() == 0
        eq._elegir_preset("Mi mezcla")
        assert eq._bandas[3].get() == 7.5 and eq._preamp.get() == -12.0
        avisos = []
        eq._avisar = avisos.append
        eq._pedir_nombre = lambda: "Rock"
        eq._guardar_preset()                                                     # nombre reservado
        assert avisos and "Rock" not in config3.obtener("eq_presets_usuario")
        eq._pedir_nombre = lambda: "   "
        eq._guardar_preset()                                                     # nombre vacío: nada
        eq._elegir_preset("Rock")
        eq._eliminar_preset()                                                    # no se borran los de fábrica
        assert len(avisos) == 2
        eq._elegir_preset("Mi mezcla")
        eq._confirmar = lambda m: False
        eq._eliminar_preset()
        assert "Mi mezcla" in eq._nombres_presets()
        eq._confirmar = lambda m: True
        eq._eliminar_preset()
        assert "Mi mezcla" not in eq._nombres_presets() and eq._preset.get() == eq_mod.PERSONALIZADO

        # cerrar guarda un cambio pendiente
        eq._guardado = "pendiente"
        eq._activo.set(False)
        bus3.emitir("cerrando")
        cfg_c = Configuracion(os.path.join(temporal, "eq.json"))
        cfg_c.cargar()
        assert cfg_c.obtener("eq_activo") is False

        # motor sin soporte de ecualizador: no se llama ni se rompe
        sin = MotorFalso(eq=False)
        e2 = ModuloEcualizador(None, Contexto(None, Configuracion(os.path.join(temporal, "e2.json")), BusEventos(), sin, None))
        e2._elegir_preset("Rock")
        assert sin.llamadas_eq == []

        # todos los presets: 10 bandas dentro del rango
        for nombre, pre, bandas in eq_mod.PRESETS:
            assert len(bandas) == 10 and all(-12 <= b <= 12 for b in bandas) and -12 <= pre <= 0, nombre
        assert len(set(eq_mod.NOMBRES_PRESETS)) == len(eq_mod.NOMBRES_PRESETS)

        probar_motor_con_vlc_falso()
        print("Funciones nuevas (sin pantalla): todo correcto.")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
