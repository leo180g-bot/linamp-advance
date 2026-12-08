"""Módulo 1 - Reproductor: la ventana principal al estilo Winamp (pantalla LCD, posición, volumen y
botones de reproducción). El aspecto está en interfaz/ventanas_winamp.py; aquí está la lógica."""
import tkinter as tk
from tkinter import ttk

from interfaz import ventanas_winamp
from interfaz.widgets_tk import LienzoSuperficie, Marquesina
from nucleo import registro_errores
from servicios import progreso as svc_progreso
from nucleo.utilidades import es_url, formato_segundos, formato_tiempo

log = registro_errores.obtener("reproductor")

TITULO_VACIO = "Linamp advance"
MODOS_REPETIR = ("no", "lista", "pista")


def tiempo_lcd(segundos):
    """65 -> '01:05' (la pantalla LCD muestra minutos y segundos)."""
    minutos, segundos = divmod(max(0, int(segundos)), 60)
    if minutos > 99:
        return "99:59"  # la pantalla solo tiene dos dígitos de minutos
    return "%02d:%02d" % (minutos, segundos)


class ModuloReproductor(ttk.Frame):
    nombre = "reproductor"

    def __init__(self, padre, ctx):
        super().__init__(padre)
        self.ctx = ctx
        self._activa = False
        self._arrastrando = False
        self._titulo_actual = ""
        self._es_stream = False
        self._ticks = 0
        self._ticks_guardado = 0
        self._ultimo_anuncio = ""
        self._pista = {}
        self._guardar_vol = None
        self._volumen_base = 100
        self._crossfade_after = None
        self._crossfade_objetivo = 100
        self._construir()
        bus = ctx.bus
        bus.suscribir("pista_iniciada", self._pista_iniciada)
        bus.suscribir("pista_detenida", self._al_detener)
        bus.suscribir("modo_cambiado", self._sincronizar_modos)
        bus.suscribir("panel_cambiado", self._sincronizar_paneles)
        bus.suscribir("tema_cambiado", self._cambiar_tema)
        self.after(250, self._actualizar)

    # --- construcción ---------------------------------------------------------------------
    def _construir(self):
        cfg = self.ctx.config
        self._titulo = tk.StringVar(value=TITULO_VACIO)
        self._detalle = tk.StringVar(value="")
        self._tiempo = tk.StringVar(value="0:00 / 0:00")
        self._pos = tk.DoubleVar(value=0)  # posición de la canción, 0-1000
        self._vol = tk.DoubleVar(value=cfg.obtener("volumen"))  # 0-100

        self.panel = ventanas_winamp.PanelReproductor()
        p = self.panel
        tema = cfg.obtener("tema")
        self._lienzo = LienzoSuperficie(self, p.superficie, tema)
        self._lienzo.pack()
        x, y, ancho, alto = ventanas_winamp.MARQUESINA
        self._marquesina = Marquesina(self, tema)
        self._marquesina.place(x=x + 2, y=y + 2, width=ancho - 4, height=alto - 4)

        bus = self.ctx.bus
        p.anterior.comando = lambda: bus.emitir("pedir_anterior")
        p.siguiente.comando = lambda: bus.emitir("pedir_siguiente")
        p.reproducir.comando = self.reproducir
        p.pausa.comando = self.pausar
        p.detener.comando = self.detener
        p.expulsar.comando = lambda: bus.emitir("abrir_externo", "archivos")
        p.aleatorio.comando = self._alternar_aleatorio
        p.repetir.comando = self._ciclar_repetir
        p.btn_eq.comando = lambda activo: bus.emitir("alternar_panel", "ecualizador", activo)
        p.btn_lista.comando = lambda activo: bus.emitir("alternar_panel", "lista", activo)
        p.volumen.al_cambiar = self._volumen_desde_deslizador
        p.volumen.al_soltar = lambda f: self._guardar_volumen()
        p.posicion.al_cambiar = lambda f: setattr(self, "_arrastrando", True)
        p.posicion.al_soltar = self._posicion_desde_deslizador
        p.volumen.valor = self._vol.get() / 100.0
        self._volumen_base = int(self._vol.get())
        self._aplicar_volumen_efectivo()
        self._sincronizar_modos()
        self._sincronizar_paneles()
        self._refrescar()

    def _cambiar_tema(self, nombre):
        self._lienzo.poner_tema(nombre)
        self._marquesina.poner_tema(nombre)

    # --- acciones de los botones ---------------------------------------------------------------
    def reproducir(self):
        """Botón ▶: reanuda si está en pausa, reinicia si suena, o empieza la lista si está parado."""
        if self._activa:
            if self.ctx.motor.estado() == "pausa":
                self.ctx.motor.alternar_pausa()
            else:
                self.ctx.motor.buscar(0.0)
        else:
            self.ctx.bus.emitir("pedir_reproducir")

    def pausar(self):
        if self._activa:
            self.ctx.motor.alternar_pausa()

    def alternar_reproduccion(self):
        """Reproducir / pausa con un solo atajo."""
        if self._activa:
            self.ctx.motor.alternar_pausa()
        else:
            self.ctx.bus.emitir("pedir_reproducir")

    def detener(self):
        self.ctx.motor.detener()
        self._al_detener(limpiar_progreso=True)

    def _alternar_aleatorio(self, activo):
        self.ctx.config.establecer("aleatorio", bool(activo))
        self.ctx.bus.emitir("modo_cambiado")

    def _ciclar_repetir(self):
        actual = self.ctx.config.obtener("repetir")
        siguiente = MODOS_REPETIR[(MODOS_REPETIR.index(actual) + 1) % 3] if actual in MODOS_REPETIR else "lista"
        self.ctx.config.establecer("repetir", siguiente)
        self.ctx.bus.emitir("modo_cambiado")

    def _sincronizar_modos(self):
        cfg = self.ctx.config
        self.panel.aleatorio.activo = bool(cfg.obtener("aleatorio"))
        modo = cfg.obtener("repetir")
        self.panel.repetir.activo = modo in ("lista", "pista")
        self.panel.repetir.extra = "1" if modo == "pista" else ""
        self._lienzo.redibujar()

    def _sincronizar_paneles(self, clave=None, visible=None):
        visibles = self.ctx.config.obtener("paneles_visibles")
        self.panel.btn_eq.activo = bool(visibles.get("ecualizador", True))
        self.panel.btn_lista.activo = bool(visibles.get("lista", True))
        self._lienzo.redibujar()

    # --- volumen y posición ------------------------------------------------------------------------
    def cambiar_volumen_relativo(self, delta):
        nuevo = max(0, min(100, self._vol.get() + delta))
        self._vol.set(nuevo)
        self.panel.volumen.valor = nuevo / 100.0
        self._cambiar_volumen(nuevo)
        self._guardar_volumen()
        self._lienzo.redibujar()

    def _volumen_desde_deslizador(self, fraccion):
        self._vol.set(round(fraccion * 100))
        self._cambiar_volumen(self._vol.get())

    def _cambiar_volumen(self, valor):
        self._volumen_base = int(float(valor))
        self._aplicar_volumen_efectivo()

    def _ganancia_replaygain(self, pista):
        modo = str(self.ctx.config.obtener("replaygain_modo") or "apagado").lower()
        # Compatibilidad: config antigua con normalizar_volumen=True
        if modo == "apagado" and self.ctx.config.obtener("normalizar_volumen"):
            modo = "pista"
        if modo not in ("pista", "album"):
            return 0.0
        claves = ["replaygain_track_gain", "replaygain_album_gain"] if modo == "pista" else ["replaygain_album_gain", "replaygain_track_gain"]
        ganancia = 0.0
        for k in claves:
            v = (pista or {}).get(k)
            if v is None:
                continue
            try:
                ganancia = float(v)
                break
            except Exception:
                pass
        try:
            preamp = float(self.ctx.config.obtener("replaygain_preamp_db") or 0.0)
        except Exception:
            preamp = 0.0
        return ganancia + preamp

    def _volumen_efectivo_objetivo(self):
        base = int(getattr(self, "_volumen_base", self._vol.get()))
        pista = getattr(self, "_pista", None) or {}
        gain_db = self._ganancia_replaygain(pista)
        factor = 10 ** (gain_db / 20.0)
        return max(0, min(100, int(round(base * factor))))

    def _aplicar_volumen_efectivo(self):
        objetivo = self._volumen_efectivo_objetivo()
        self._crossfade_objetivo = objetivo
        # si hay un fade-in en curso, no pisarlo; el fade llegará al objetivo
        if self._crossfade_after is None:
            self.ctx.motor.volumen(objetivo)

    def _cancelar_crossfade(self):
        if self._crossfade_after is not None:
            try:
                self.after_cancel(self._crossfade_after)
            except Exception:
                pass
            self._crossfade_after = None

    def _iniciar_crossfade_in(self):
        self._cancelar_crossfade()
        try:
            seg = float(self.ctx.config.obtener("crossfade_seg") or 0)
        except Exception:
            seg = 0
        objetivo = self._volumen_efectivo_objetivo()
        self._crossfade_objetivo = objetivo
        if seg <= 0 or objetivo <= 0:
            self.ctx.motor.volumen(objetivo)
            return
        pasos = max(4, int(seg * 10))
        intervalo = max(30, int((seg * 1000) / pasos))
        self.ctx.motor.volumen(0)
        estado = {"i": 0}
        def paso():
            estado["i"] += 1
            v = int(round(self._crossfade_objetivo * (estado["i"] / pasos)))
            if estado["i"] >= pasos:
                self.ctx.motor.volumen(self._crossfade_objetivo)
                self._crossfade_after = None
                return
            self.ctx.motor.volumen(max(0, min(100, v)))
            self._crossfade_after = self.after(intervalo, paso)
        self._crossfade_after = self.after(intervalo, paso)

    def iniciar_crossfade_out(self, al_terminar=None):
        # Fade-out rápido antes de cambio manual de pista.
        self._cancelar_crossfade()
        try:
            seg = float(self.ctx.config.obtener("crossfade_seg") or 0)
        except Exception:
            seg = 0
        if seg <= 0:
            if al_terminar:
                al_terminar()
            return
        inicio = self._volumen_efectivo_objetivo()
        pasos = max(4, int(seg * 10))
        intervalo = max(30, int((seg * 1000) / pasos))
        estado = {"i": 0}
        def paso():
            estado["i"] += 1
            v = int(round(inicio * (1 - (estado["i"] / pasos))))
            if estado["i"] >= pasos:
                self.ctx.motor.volumen(0)
                self._crossfade_after = None
                if al_terminar:
                    al_terminar()
                return
            self.ctx.motor.volumen(max(0, min(100, v)))
            self._crossfade_after = self.after(intervalo, paso)
        self._crossfade_after = self.after(intervalo, paso)

    def _guardar_volumen(self, evento=None):
        self.ctx.config.establecer("volumen", int(self._vol.get()))

    def _posicion_desde_deslizador(self, fraccion):
        self._pos.set(fraccion * 1000)
        self._soltar_barra(None)

    def _soltar_barra(self, evento):
        self._arrastrando = False
        if self._activa and self.ctx.motor.duracion_ms() > 0:  # en una radio no se puede saltar
            self.ctx.motor.buscar(self._pos.get() / 1000.0)

    # --- estado de la pista ------------------------------------------------------------------------
    def _pista_iniciada(self, pista):
        self._activa = True
        self._pista = pista
        self._titulo_actual = pista["titulo"]
        self._titulo.set(pista["titulo"])
        self._es_stream = es_url(pista["ruta"])
        self._ticks = 0
        self._ticks_guardado = 0
        self._ultimo_anuncio = ""
        partes = [p for p in (pista.get("artista"), pista.get("album")) if p]
        if not partes and self._es_stream:
            partes = ["Transmisión en línea"]
        self._detalle.set(" - ".join(partes))
        p = self.panel
        p.kbps = str(pista["bitrate"]) if pista.get("bitrate") else ""
        p.khz = str(pista["frecuencia"]) if pista.get("frecuencia") else ""
        p.canales = {1: "mono", 2: "stereo"}.get(pista.get("canales"), "")
        p.estado = "reproduciendo"
        self._refrescar()
        self._iniciar_crossfade_in()
        # continuar podcast/episodio donde quedó
        self._restaurar_progreso(pista)

    def _restaurar_progreso(self, pista):
        ruta = (pista or {}).get("ruta", "")
        # Solo continuar automáticamente episodios remotos (podcasts/URLs).
        # Las canciones locales deben empezar desde el principio al reproducirse de nuevo.
        if not ruta or not es_url(ruta):
            return
        prog = svc_progreso.obtener(ruta)
        if not prog or prog.get("escuchado"):
            return
        pos = int(prog.get("pos_ms") or 0)
        dur = int(prog.get("dur_ms") or 0)
        if pos < 15000 or (dur > 0 and pos >= dur * 0.95):
            return
        def intentar(intentos=20):
            if not self._activa or (self._pista or {}).get("ruta") != ruta:
                return
            d = self.ctx.motor.duracion_ms()
            if d > 0:
                self.ctx.motor.buscar(max(0.0, min(0.99, pos / float(d))))
                return
            if intentos > 0:
                self.after(300, lambda: intentar(intentos - 1))
        self.after(800, intentar)

    def _al_detener(self, limpiar_progreso=False):
        # guardar progreso antes de limpiar (salvo parada explícita)
        try:
            pista = self._pista or {}
            ruta = pista.get("ruta", "")
            if ruta and self.ctx.motor.duracion_ms() > 0:
                if limpiar_progreso:
                    svc_progreso.limpiar(ruta)
                else:
                    svc_progreso.guardar(ruta, self.ctx.motor.tiempo_ms(), self.ctx.motor.duracion_ms())
        except Exception:
            pass
        self._activa = False
        self._pista = {}
        self._ultimo_anuncio = ""
        self._titulo.set(TITULO_VACIO)
        self._detalle.set("")
        self._tiempo.set("0:00 / 0:00")
        self._pos.set(0)
        p = self.panel
        p.tiempo, p.estado, p.kbps, p.khz, p.canales = "00:00", "detenido", "", "", ""
        p.posicion.poner(0.0)
        self._refrescar()

    def _texto_marquesina(self):
        if not self._activa:
            return TITULO_VACIO
        pista = self._pista
        anuncio = self._detalle.get() if self._es_stream else ""
        base = pista.get("titulo", "")
        if self._es_stream:
            texto = "%s - %s" % (base, anuncio) if anuncio else base
        else:
            texto = "%s - %s" % (pista["artista"], base) if pista.get("artista") else base
            if pista.get("duracion"):
                texto += " (%s)" % formato_segundos(pista["duracion"])
        return texto

    def _refrescar(self):
        self._marquesina.poner_texto(self._texto_marquesina())
        self._lienzo.redibujar()

    def _actualizar(self):
        try:
            motor = self.ctx.motor
            if self._activa:
                if motor.con_error():
                    self._activa = False
                    log.warning("El motor no pudo reproducir: %s", self._titulo_actual)
                    self.ctx.bus.emitir("pista_con_error")
                elif motor.termino():
                    self._activa = False
                    self.ctx.bus.emitir("pista_terminada")
                else:
                    duracion, tiempo = motor.duracion_ms(), motor.tiempo_ms()
                    p = self.panel
                    p.tiempo = tiempo_lcd(tiempo // 1000)
                    p.estado = motor.estado()
                    if duracion > 0:
                        if not self._arrastrando:
                            self._pos.set(1000.0 * tiempo / duracion)
                            p.posicion.poner(tiempo / float(duracion))
                        self._tiempo.set("%s / %s" % (formato_tiempo(tiempo), formato_tiempo(duracion)))
                        # guardar progreso cada ~10 s
                        self._ticks_guardado = getattr(self, '_ticks_guardado', 0) + 1
                        if self._ticks_guardado % 40 == 1:
                            ruta = (self._pista or {}).get("ruta", "")
                            if ruta:
                                escuchado = tiempo >= duracion * 0.95
                                svc_progreso.guardar(ruta, tiempo, duracion, escuchado=escuchado)
                    else:  # transmisión en vivo: no hay duración
                        self._pos.set(0)
                        p.posicion.poner(0.0)
                        self._tiempo.set(formato_tiempo(tiempo) + (" · en vivo" if self._es_stream else ""))
                    if self._es_stream:
                        self._ticks += 1
                        if self._ticks % 20 == 1:  # cada ~5 s: lo que anuncia la radio
                            anuncio = motor.ahora_suena()
                            if anuncio and anuncio != self._ultimo_anuncio:
                                self._ultimo_anuncio = anuncio
                                self._detalle.set(anuncio)
                                # Intentar extraer artista/título ("Artista - Título")
                                artista, titulo = "", anuncio
                                if " - " in anuncio:
                                    a, t = anuncio.split(" - ", 1)
                                    if a.strip() and t.strip():
                                        artista, titulo = a.strip(), t.strip()
                                self.ctx.bus.emitir("metadatos_radio", {
                                    "titulo": titulo, "artista": artista, "album": "",
                                    "ruta": (self._pista or {}).get("ruta", ""),
                                    "anuncio": anuncio,
                                })
                    self._refrescar()
        except Exception:
            log.exception("Error al actualizar el reproductor")
        finally:
            self.after(250, self._actualizar)
