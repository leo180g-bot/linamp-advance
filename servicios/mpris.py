"""Integración MPRIS2 (Linux) para controles multimedia del escritorio."""
import threading

from nucleo import registro_errores

log = registro_errores.obtener("mpris")


class ServicioMPRIS:
    def __init__(self, ctx):
        self.ctx = ctx
        self._bus = None
        self._obj = None
        self._loop = None
        self._thread = None
        self._metadata = {}
        self._status = "Stopped"
        self._started = False

    def iniciar(self):
        if self._started:
            return
        self._started = True
        self._thread = threading.Thread(target=self._run, name="mpris", daemon=True)
        self._thread.start()

    def _run(self):
        try:
            import dbus
            import dbus.service
            import dbus.mainloop.glib
            from gi.repository import GLib

            dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
            session_bus = dbus.SessionBus()
            bus_name = dbus.service.BusName("org.mpris.MediaPlayer2.linampadvance", bus=session_bus)
            self._bus = session_bus

            ctx = self.ctx
            servicio = self

            class _MprisObject(dbus.service.Object):
                def __init__(self):
                    dbus.service.Object.__init__(self, bus_name, "/org/mpris/MediaPlayer2")

                # ---- org.mpris.MediaPlayer2 ----
                @dbus.service.method("org.mpris.MediaPlayer2")
                def Raise(self):
                    ctx.raiz.after(0, lambda: (ctx.raiz.deiconify(), ctx.raiz.lift(), ctx.raiz.focus_force()))

                @dbus.service.method("org.mpris.MediaPlayer2")
                def Quit(self):
                    ctx.raiz.after(0, ctx.raiz.destroy)

                # ---- org.mpris.MediaPlayer2.Player ----
                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def PlayPause(self):
                    def _t():
                        if ctx.motor.estado() == "detenido":
                            ctx.bus.emitir("pedir_reproducir")
                        else:
                            ctx.motor.alternar_pausa()
                    ctx.raiz.after(0, _t)

                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def Play(self):
                    def _t():
                        if ctx.motor.estado() == "detenido":
                            ctx.bus.emitir("pedir_reproducir")
                        elif ctx.motor.estado() == "pausa":
                            ctx.motor.alternar_pausa()
                    ctx.raiz.after(0, _t)

                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def Pause(self):
                    ctx.raiz.after(0, lambda: ctx.motor.alternar_pausa() if ctx.motor.estado() == "reproduciendo" else None)

                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def Stop(self):
                    ctx.raiz.after(0, lambda: (ctx.motor.detener(), ctx.bus.emitir("pista_detenida")))

                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def Next(self):
                    ctx.raiz.after(0, lambda: ctx.bus.emitir("pedir_siguiente"))

                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def Previous(self):
                    ctx.raiz.after(0, lambda: ctx.bus.emitir("pedir_anterior"))

                @dbus.service.method("org.mpris.MediaPlayer2.Player", in_signature="x")
                def Seek(self, offset_us):
                    try:
                        pos_ms = max(0, ctx.motor.tiempo_ms() + int(offset_us / 1000))
                        dur = max(1, ctx.motor.duracion_ms())
                        frac = max(0.0, min(1.0, pos_ms / dur))
                        ctx.raiz.after(0, lambda f=frac, p=pos_ms: (ctx.motor.buscar(f), servicio.emitir_seeked(p)))
                    except Exception:
                        pass

                @dbus.service.method("org.mpris.MediaPlayer2.Player", in_signature="ox")
                def SetPosition(self, track_id, position_us):
                    try:
                        pos_ms = max(0, int(position_us / 1000))
                        dur = max(1, ctx.motor.duracion_ms())
                        frac = max(0.0, min(1.0, pos_ms / dur))
                        ctx.raiz.after(0, lambda f=frac, p=pos_ms: (ctx.motor.buscar(f), servicio.emitir_seeked(p)))
                    except Exception:
                        pass

                @dbus.service.method("org.mpris.MediaPlayer2.Player")
                def OpenUri(self, uri):
                    pass

                # ---- Properties ----
                @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="ss", out_signature="v")
                def Get(self, interface, prop):
                    return self.GetAll(interface).get(prop, "")

                @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="s", out_signature="a{sv}")
                def GetAll(self, interface):
                    if interface == "org.mpris.MediaPlayer2":
                        return {
                            "CanQuit": dbus.Boolean(True),
                            "CanRaise": dbus.Boolean(True),
                            "HasTrackList": dbus.Boolean(False),
                            "Identity": dbus.String("Linamp advance"),
                            "DesktopEntry": dbus.String("linamp-advance"),
                            "SupportedUriSchemes": dbus.Array(["file", "http", "https"], signature="s"),
                            "SupportedMimeTypes": dbus.Array(["audio/mpeg", "audio/flac", "audio/ogg", "audio/mp4"], signature="s"),
                        }
                    if interface == "org.mpris.MediaPlayer2.Player":
                        md = servicio._metadata or {}
                        try:
                            vol = max(0.0, min(1.0, float(ctx.config.obtener("volumen") or 0) / 100.0))
                        except Exception:
                            vol = 1.0
                        try:
                            pos = dbus.Int64(max(0, int(ctx.motor.tiempo_ms() * 1000)))
                        except Exception:
                            pos = dbus.Int64(0)
                        return {
                            "PlaybackStatus": dbus.String(servicio._status),
                            "Metadata": dbus.Dictionary(md, signature="sv"),
                            "Rate": dbus.Double(1.0),
                            "Volume": dbus.Double(vol),
                            "Position": pos,
                            "MinimumRate": dbus.Double(1.0),
                            "MaximumRate": dbus.Double(1.0),
                            "CanGoNext": dbus.Boolean(True),
                            "CanGoPrevious": dbus.Boolean(True),
                            "CanPlay": dbus.Boolean(True),
                            "CanPause": dbus.Boolean(True),
                            "CanSeek": dbus.Boolean(True),
                            "CanControl": dbus.Boolean(True),
                        }
                    return {}

                @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="ssv")
                def Set(self, interface, prop, value):
                    if interface == "org.mpris.MediaPlayer2.Player" and prop == "Volume":
                        try:
                            vol = int(max(0, min(100, round(float(value) * 100))))
                            ctx.raiz.after(0, lambda v=vol: ctx.motor.volumen(v))
                            ctx.raiz.after(0, lambda v=vol: ctx.config.establecer("volumen", v))
                        except Exception:
                            pass

                @dbus.service.signal(dbus.PROPERTIES_IFACE, signature="sa{sv}as")
                def PropertiesChanged(self, interface, changed, invalidated):
                    pass

                @dbus.service.signal("org.mpris.MediaPlayer2.Player", signature="x")
                def Seeked(self, position):
                    pass

            self._obj = _MprisObject()
            log.info("MPRIS iniciado")
            self._loop = GLib.MainLoop()
            self._loop.run()
        except Exception:
            log.exception("No se pudo iniciar MPRIS (se desactiva)")

    def _emit_props(self, changed):
        try:
            if self._obj:
                self._obj.PropertiesChanged("org.mpris.MediaPlayer2.Player", changed, [])
        except Exception:
            pass

    def actualizar_pista(self, pista):
        try:
            import dbus
            titulo = (pista or {}).get("titulo") or "Desconocido"
            artista = (pista or {}).get("artista") or ""
            album = (pista or {}).get("album") or ""
            dur = int(float((pista or {}).get("duracion") or 0) * 1000 * 1000)  # us
            ruta = (pista or {}).get("ruta") or ""
            trackid = dbus.ObjectPath("/org/mpris/MediaPlayer2/Track/linamp")
            md = {
                "mpris:trackid": trackid,
                "xesam:title": dbus.String(titulo),
                "xesam:artist": dbus.Array([dbus.String(artista)] if artista else [dbus.String("")], signature="s"),
                "xesam:album": dbus.String(album),
            }
            if dur > 0:
                md["mpris:length"] = dbus.Int64(dur)
            if ruta.startswith("/"):
                md["xesam:url"] = dbus.String("file://" + ruta)
            elif ruta:
                md["xesam:url"] = dbus.String(ruta)
            # carátula (si existe en disco)
            try:
                from servicios import caratula as _svc_caratula
                ruta_img, _data, _mime = _svc_caratula.obtener(ruta)
                if ruta_img and ruta_img.startswith("/"):
                    md["mpris:artUrl"] = dbus.String("file://" + ruta_img)
            except Exception:
                pass
            self._metadata = md
            self._status = "Playing"
            self._emit_props({
                "Metadata": dbus.Dictionary(md, signature="sv"),
                "PlaybackStatus": dbus.String(self._status),
                "CanPlay": dbus.Boolean(True),
                "CanPause": dbus.Boolean(True),
            })
        except Exception:
            log.exception("No se pudo actualizar MPRIS")

    def actualizar_estado(self, estado):
        try:
            import dbus
            mapa = {"reproduciendo": "Playing", "pausa": "Paused", "detenido": "Stopped"}
            nuevo = mapa.get(estado, "Stopped")
            if nuevo == self._status:
                return
            self._status = nuevo
            self._emit_props({"PlaybackStatus": dbus.String(self._status)})
        except Exception:
            pass

    def actualizar_volumen(self, volumen_pct):
        try:
            import dbus
            vol = max(0.0, min(1.0, float(volumen_pct or 0) / 100.0))
            self._emit_props({"Volume": dbus.Double(vol)})
        except Exception:
            pass

    def emitir_seeked(self, posicion_ms):
        try:
            import dbus
            if self._obj:
                # org.mpris.MediaPlayer2.Player.Seeked(x)
                self._obj.Seeked(dbus.Int64(max(0, int(posicion_ms * 1000))))
        except Exception:
            pass
