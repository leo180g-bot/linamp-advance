"""Módulo 6 - Ecualizador de 10 bandas con preamplificador y presets.

Usa el ecualizador de libVLC. Los ajustes (activo, preamp, bandas, preset y los
presets propios) se guardan al instante y se recuperan al abrir el programa.
"""
import tkinter as tk
from tkinter import ttk

from nucleo import registro_errores

log = registro_errores.obtener("ecualizador")

FRECUENCIAS = ("60", "170", "310", "600", "1K", "3K", "6K", "12K", "14K", "16K")
RANGO_DB = 12
PERSONALIZADO = "(personalizado)"


def _con_preamp(nombre, bandas):
    """Preamp automático: baja el volumen general lo que suben las bandas, para no saturar."""
    return (nombre, -round(max(0, max(bandas)) * 0.5), list(bandas))


# Valores aproximados, ajustados a oído; sirven de punto de partida.
PRESETS = (
    ("Plano", 0, [0] * 10),
    _con_preamp("Rock", [5, 4, 3, 1, -1, -1, 1, 3, 4, 5]),
    _con_preamp("Pop", [-1, 2, 4, 5, 4, 1, -1, -1, -2, -2]),
    _con_preamp("Clásica", [0, 0, 0, 0, 0, 0, -3, -4, -4, -6]),
    _con_preamp("Jazz", [3, 2, 1, 2, -2, -2, 0, 1, 2, 3]),
    _con_preamp("Graves", [6, 5, 4, 2, 0, 0, 0, 0, 0, 0]),
    _con_preamp("Agudos", [0, 0, 0, 0, 0, 2, 4, 6, 7, 8]),
    _con_preamp("Graves y agudos", [5, 4, 2, 0, -2, -1, 1, 4, 5, 6]),
    _con_preamp("Dance", [6, 4, 2, 0, 0, -3, -4, -4, 0, 0]),
    _con_preamp("Techno", [5, 4, 0, -3, -2, 0, 4, 5, 5, 4]),
    _con_preamp("Reggae", [0, 0, 0, -3, 0, 3, 3, 0, 0, 0]),
    _con_preamp("Fiesta", [5, 5, 0, 0, 0, 0, 0, 0, 5, 5]),
    _con_preamp("Voz", [-2, -3, -3, 1, 4, 4, 3, 1, 0, 0]),
)
NOMBRES_PRESETS = tuple(p[0] for p in PRESETS)


def _redondear(valor):
    """A pasos de 0,5 dB y dentro del rango."""
    return max(-RANGO_DB, min(RANGO_DB, round(float(valor) * 2) / 2.0))


def _texto_db(valor):
    return ("%+g" % valor) if valor else "0"


class ModuloEcualizador(ttk.Frame):
    nombre = "ecualizador"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._guardado = None
        self._activo = tk.BooleanVar(value=bool(ctx.config.obtener("eq_activo")))
        self._preset = tk.StringVar(value=ctx.config.obtener("eq_preset") or PERSONALIZADO)
        self._preamp = tk.DoubleVar(value=0.0)
        self._bandas = [tk.DoubleVar(value=0.0) for _ in FRECUENCIAS]
        self._cargar_de_config()
        self._construir()
        self._actualizar_etiquetas()
        self._aplicar(guardar=False)  # el motor arranca con lo último que se usó
        ctx.bus.suscribir("cerrando", self._al_cerrar)

    # --- estado ---------------------------------------------------------------------
    def _cargar_de_config(self):
        cfg = self.ctx.config
        try:
            self._preamp.set(_redondear(cfg.obtener("eq_preamp")))
            guardadas = list(cfg.obtener("eq_bandas"))[:len(FRECUENCIAS)]
            for variable, valor in zip(self._bandas, guardadas):
                variable.set(_redondear(valor))
        except (TypeError, ValueError):
            log.warning("Ajustes del ecualizador ilegibles; se usan valores planos")

    def _presets_usuario(self):
        valor = self.ctx.config.obtener("eq_presets_usuario")
        return valor if isinstance(valor, dict) else {}

    def _nombres_presets(self):
        return list(NOMBRES_PRESETS) + sorted(self._presets_usuario(), key=str.lower)

    def _valores(self):
        return self._preamp.get(), [v.get() for v in self._bandas]

    # --- construcción -----------------------------------------------------------------
    def _construir(self):
        from interfaz import ventanas_winamp
        from interfaz.widgets_tk import LienzoSuperficie
        self.panel = ventanas_winamp.PanelEcualizador()
        p = self.panel
        self._lienzo = LienzoSuperficie(self, p.superficie, self.ctx.config.obtener("tema"))
        self._lienzo.pack()
        p.activar.activo = bool(self._activo.get())
        p.activar.comando = self._alternar_activo
        p.presets.comando = self._menu_presets
        p.preamp.al_cambiar = lambda f: self._desde_deslizador(0, f)
        for i, banda in enumerate(p.bandas):
            banda.al_cambiar = lambda f, columna=i + 1: self._desde_deslizador(columna, f)
        self._lienzo.bind("<Double-1>", self._doble_clic)
        self.ctx.bus.suscribir("tema_cambiado", self._lienzo.poner_tema)
        if not self.ctx.motor.ecualizador_disponible():
            log.warning("python-vlc no admite ecualizador: los controles no tendrán efecto")

    def _alternar_activo(self, activo):
        self._activo.set(bool(activo))
        self._aplicar()

    def _desde_deslizador(self, columna, fraccion):
        """Se movió un deslizador: a pasos de 0,5 dB, y se avisa como antes."""
        variable = self._preamp if columna == 0 else self._bandas[columna - 1]
        variable.set(self.panel.decibelios(fraccion))
        self._al_mover(columna)

    def _doble_clic(self, evento):
        """Doble clic sobre un deslizador: lo devuelve a 0 dB."""
        for columna, d in enumerate([self.panel.preamp] + self.panel.bandas):
            if d.contiene(evento.x, evento.y):
                (self._preamp if columna == 0 else self._bandas[columna - 1]).set(0.0)
                self._al_mover(columna)
                return "break"

    def _sincronizar_deslizadores(self):
        p = self.panel
        p.preamp.poner(p.fraccion(self._preamp.get()))
        for deslizador, variable in zip(p.bandas, self._bandas):
            deslizador.poner(p.fraccion(variable.get()))
        p.activar.activo = bool(self._activo.get())
        self._lienzo.redibujar()

    def _menu_presets(self):
        """Botón PRESETS: lista de presets, guardar el actual, eliminar uno propio, restablecer."""
        menu = tk.Menu(self, tearoff=False)
        for nombre in self._nombres_presets():
            menu.add_command(label=("● " if nombre == self._preset.get() else "   ") + nombre,
                             command=lambda n=nombre: self._elegir_preset(n))
        menu.add_separator()
        menu.add_command(label="Guardar como preset…", command=self._guardar_preset)
        menu.add_command(label="Eliminar este preset", command=self._eliminar_preset)
        menu.add_command(label="Restablecer (plano)", command=lambda: self._elegir_preset("Plano"))
        boton = self.panel.presets
        menu.tk_popup(self._lienzo.winfo_rootx() + boton.x, self._lienzo.winfo_rooty() + boton.y + boton.alto)

    def _al_mover(self, columna):
        variable = self._preamp if columna == 0 else self._bandas[columna - 1]
        redondeado = _redondear(variable.get())
        if redondeado != variable.get():
            variable.set(redondeado)
        self._preset.set(PERSONALIZADO)
        self._actualizar_etiquetas()
        self._aplicar()

    def _actualizar_etiquetas(self):
        self._sincronizar_deslizadores()

    def _elegir_preset(self, nombre):
        if nombre == PERSONALIZADO:
            return
        datos = self._datos_preset(nombre)
        if datos is None:
            return
        preamp, bandas = datos
        self._preamp.set(_redondear(preamp))
        for variable, valor in zip(self._bandas, bandas):
            variable.set(_redondear(valor))
        self._preset.set(nombre)
        self._actualizar_etiquetas()
        self._aplicar()

    def _datos_preset(self, nombre):
        for n, preamp, bandas in PRESETS:
            if n == nombre:
                return preamp, bandas
        propio = self._presets_usuario().get(nombre)
        if isinstance(propio, dict) and len(propio.get("bandas", [])) == len(FRECUENCIAS):
            return propio.get("preamp", 0), propio["bandas"]
        return None

    # --- presets propios --------------------------------------------------------------------
    def _pedir_nombre(self):
        from tkinter import simpledialog
        return simpledialog.askstring("Guardar preset", "Nombre del preset:", parent=self)

    def _confirmar(self, mensaje):
        from tkinter import messagebox
        return messagebox.askyesno("Ecualizador", mensaje, parent=self)

    def _avisar(self, mensaje):
        from tkinter import messagebox
        messagebox.showinfo("Ecualizador", mensaje, parent=self)

    def _guardar_preset(self):
        nombre = (self._pedir_nombre() or "").strip()
        if not nombre:
            return
        if nombre in NOMBRES_PRESETS or nombre == PERSONALIZADO:
            self._avisar("Ese nombre está reservado. Elige otro.")
            return
        propios = dict(self._presets_usuario())
        preamp, bandas = self._valores()
        propios[nombre] = {"preamp": preamp, "bandas": bandas}
        self.ctx.config.establecer("eq_presets_usuario", propios)
        self._preset.set(nombre)
        self._aplicar()

    def _eliminar_preset(self):
        nombre = self._preset.get()
        propios = dict(self._presets_usuario())
        if nombre not in propios:
            self._avisar("Solo se pueden eliminar los presets que tú guardaste.")
            return
        if not self._confirmar("¿Eliminar el preset «%s»?" % nombre):
            return
        del propios[nombre]
        self.ctx.config.establecer("eq_presets_usuario", propios)
        self._preset.set(PERSONALIZADO)
        self._aplicar()

    # --- aplicar y guardar ----------------------------------------------------------------------
    def _aplicar(self, guardar=True):
        preamp, bandas = self._valores()
        try:
            if self.ctx.motor.ecualizador_disponible():
                self.ctx.motor.aplicar_ecualizador(bool(self._activo.get()), preamp, bandas)
        except Exception:
            log.exception("No se pudo aplicar el ecualizador")
        if guardar:
            self._guardar_diferido()

    def _guardar_diferido(self):
        # Al arrastrar un control salen muchos eventos: se escribe una sola vez al final.
        if self._guardado is not None:
            self.after_cancel(self._guardado)
        self._guardado = self.after(400, self._guardar_ahora)

    def _al_cerrar(self):
        if self._guardado is not None:
            self.after_cancel(self._guardado)
            self._guardar_ahora()

    def _guardar_ahora(self):
        self._guardado = None
        preamp, bandas = self._valores()
        self.ctx.config.establecer_varios({
            "eq_activo": bool(self._activo.get()),
            "eq_preamp": preamp,
            "eq_bandas": bandas,
            "eq_preset": self._preset.get(),
        })
