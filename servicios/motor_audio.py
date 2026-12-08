"""Motor de audio. Es el único archivo que conoce libVLC.

Si más adelante se quiere usar otro motor (por ejemplo Audacious), solo hay
que escribir otra clase con los mismos métodos.
"""
from nucleo import registro_errores
from nucleo.utilidades import es_url

log = registro_errores.obtener("motor_audio")


class MotorAudioError(Exception):
    pass


class MotorAudio:
    def __init__(self, volumen=70):
        try:
            import vlc
        except Exception as error:
            raise MotorAudioError(
                "No se pudo cargar python-vlc / libVLC (%s).\n"
                "Instala VLC y python-vlc (ver README)." % error)
        self._vlc = vlc
        instancia = vlc.Instance("--no-video", "--quiet")
        if instancia is None:
            raise MotorAudioError("libVLC no se pudo iniciar. ¿Está VLC instalado?")
        self._instancia = instancia
        self._reproductor = instancia.media_player_new()
        self._hay_medio = False
        self._ecualizador = None  # se guarda para que no lo libere el recolector
        self._volumen = 70
        self._stream_activo = False
        self._stream_puerto = 8000
        self.volumen(volumen)

    def configurar_stream(self, activo, puerto=8000):
        self._stream_activo = bool(activo)
        try:
            self._stream_puerto = max(1024, min(65535, int(puerto)))
        except Exception:
            self._stream_puerto = 8000

    def listar_salidas_audio(self):
        """Devuelve [{'id': str, 'nombre': str}, ...] para el aout actual."""
        dispositivos = []
        try:
            enum = self._reproductor.audio_output_device_enum()
        except Exception:
            return dispositivos
        if not enum:
            return dispositivos
        try:
            actual = enum
            while actual:
                try:
                    contenido = actual.contents
                    dev = contenido.device
                    desc = contenido.description
                    if isinstance(dev, bytes):
                        dev = dev.decode("utf-8", errors="replace")
                    if isinstance(desc, bytes):
                        desc = desc.decode("utf-8", errors="replace")
                    dev = str(dev or "")
                    desc = str(desc or dev)
                    if dev:
                        dispositivos.append({"id": dev, "nombre": desc})
                    actual = contenido.next
                except Exception:
                    break
        finally:
            try:
                self._vlc.libvlc_audio_output_device_list_release(enum)
            except Exception:
                pass
        return dispositivos

    def salida_audio_actual(self):
        try:
            dev = self._reproductor.audio_output_device_get()
        except Exception:
            return ""
        if isinstance(dev, bytes):
            dev = dev.decode("utf-8", errors="replace")
        return str(dev or "")

    def establecer_salida_audio(self, dispositivo_id=""):
        """Aplica un dispositivo de salida. Cadena vacía = automática."""
        dispositivo_id = str(dispositivo_id or "")
        try:
            if dispositivo_id:
                valor = dispositivo_id.encode("utf-8", errors="replace")
                self._reproductor.audio_output_device_set(None, valor)
            else:
                # Vaciar selección: intentar restablecer al dispositivo por defecto.
                self._reproductor.audio_output_device_set(None, b"")
        except Exception:
            log.exception("No se pudo aplicar la salida de audio")

    def stream_activo(self):
        return bool(self._stream_activo)

    def stream_puerto(self):
        return int(self._stream_puerto)

    def cargar_y_reproducir(self, ruta):
        if es_url(ruta):  # transmisión, carpeta de red (smb://...), etc.
            medio = self._instancia.media_new(ruta)
        else:
            medio = self._instancia.media_new_path(ruta)
        if self._stream_activo:
            puerto = int(self._stream_puerto or 8000)
            sout = (
                "#duplicate{dst=display,"
                "dst=\"transcode{acodec=mp3,ab=192,channels=2,samplerate=44100}:"
                "standard{access=http,mux=mp3,dst=:%d/stream.mp3}\"}" % puerto
            )
            try:
                medio.add_option(":sout=" + sout)
                medio.add_option(":sout-keep")
            except Exception:
                log.exception("No se pudo configurar el stream por red local")
        self._reproductor.set_media(medio)
        self._hay_medio = True
        self._reproductor.play()
        self._reproductor.audio_set_volume(self._volumen)

    def ahora_suena(self):
        """Título que anuncia una radio en línea (vacío si no hay o no es una transmisión)."""
        try:
            medio = self._reproductor.get_media()
            if medio is None:
                return ""
            vlc = self._vlc
            def meta(nombre):
                try:
                    k = getattr(vlc.Meta, nombre, None)
                    if k is None:
                        return ""
                    return (medio.get_meta(k) or "").strip()
                except Exception:
                    return ""
            now = meta("NowPlaying")
            title = meta("Title")
            artist = meta("Artist")
            # NowPlaying suele ser lo que suena ahora (ICY StreamTitle)
            if now:
                return now
            # Algunos streams actualizan Title con la canción actual
            if artist and title:
                return f"{artist} - {title}"
            if title:
                return title
            if artist:
                return artist
            # Otros campos ocasionales
            for nombre in ("Description", "Genre", "Setting"):
                v = meta(nombre)
                if v:
                    return v
            return ""
        except Exception:
            return ""

    def alternar_pausa(self):
        estado = self._reproductor.get_state()
        if estado == self._vlc.State.Playing:
            self._reproductor.set_pause(1)
        elif estado == self._vlc.State.Paused:
            self._reproductor.set_pause(0)
        elif self._hay_medio:
            self._reproductor.play()

    # --- ecualizador (10 bandas, libVLC) -----------------------------------------
    def ecualizador_disponible(self):
        return hasattr(self._vlc, "AudioEqualizer")

    def aplicar_ecualizador(self, activo, preamp, bandas):
        """Aplica el ecualizador (también mientras suena). Sin 'activo' queda plano."""
        if not self.ecualizador_disponible():
            raise MotorAudioError("Esta versión de python-vlc no admite ecualizador.")
        eq = self._vlc.AudioEqualizer()  # nuevo = todas las bandas en 0 dB
        if activo:
            eq.set_preamp(max(-20.0, min(20.0, float(preamp))))
            for indice, valor in enumerate(list(bandas)[:10]):
                eq.set_amp_at_index(max(-20.0, min(20.0, float(valor))), indice)
        if self._reproductor.set_equalizer(eq) != 0:
            log.warning("VLC rechazó la configuración del ecualizador")
        self._ecualizador = eq

    def detener(self):
        self._reproductor.stop()

    def volumen(self, valor):
        self._volumen = max(0, min(100, int(valor)))
        self._reproductor.audio_set_volume(self._volumen)

    def buscar(self, fraccion):
        self._reproductor.set_position(max(0.0, min(1.0, float(fraccion))))

    def tiempo_ms(self):
        return max(0, self._reproductor.get_time())

    def duracion_ms(self):
        return max(0, self._reproductor.get_length())

    def estado(self):
        """'reproduciendo', 'pausa' o 'detenido' (para la pantalla del reproductor)."""
        if not self._hay_medio:
            return "detenido"
        actual = self._reproductor.get_state()
        estados = self._vlc.State
        if actual == estados.Paused:
            return "pausa"
        activos = [getattr(estados, n) for n in ("Playing", "Opening", "Buffering") if hasattr(estados, n)]
        return "reproduciendo" if actual in activos else "detenido"

    def termino(self):
        return self._hay_medio and self._reproductor.get_state() == self._vlc.State.Ended

    def con_error(self):
        return self._hay_medio and self._reproductor.get_state() == self._vlc.State.Error
