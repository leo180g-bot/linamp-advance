"""Módulo 4 - Ajustes: tema, carpeta de música y vigilancia de la carpeta."""
import json
import os
import zipfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import tkinter.font as tkfont

from interfaz import temas
from nucleo import registro_errores

log = registro_errores.obtener("ajustes")

INTERVALOS = ("10", "30", "60", "120", "300")


class ModuloAjustes:
    nombre = "ajustes"

    def __init__(self, ctx):
        self.ctx = ctx
        self._ventana = None
        self._carpeta = None

    def mostrar(self):
        if self._ventana is not None and self._ventana.winfo_exists():
            self._ventana.lift()
            return
        self._construir()

    def _cerrar(self):
        if self._ventana is not None:
            self._ventana.destroy()
        self._ventana = None
        self._carpeta = None

    def _construir(self):
        config = self.ctx.config
        ventana = tk.Toplevel(self.ctx.raiz)
        ventana.title("Ajustes")
        ventana.transient(self.ctx.raiz)
        ventana.resizable(True, True)
        ventana.configure(background=temas.colores(config.obtener("tema"))["fondo"])
        ventana.protocol("WM_DELETE_WINDOW", self._cerrar)
        self._ventana = ventana
        marco = ttk.Frame(ventana, padding=14)
        marco.grid()

        ttk.Label(marco, text="Tema").grid(row=0, column=0, sticky="w", pady=4)
        self._tema = tk.StringVar(value=config.obtener("tema"))
        for columna, (valor, texto) in enumerate((("winamp", "Winamp"), ("oscuro", "Oscuro"), ("claro", "Claro"))):
            ttk.Radiobutton(marco, text=texto, value=valor, variable=self._tema).grid(
                row=0, column=1 + columna, sticky="w", padx=6)

        ttk.Label(marco, text="Carpeta de música").grid(row=1, column=0, sticky="w", pady=4)
        self._carpeta = tk.StringVar(value=config.obtener("carpeta_musica") or "(ninguna)")
        ttk.Label(marco, textvariable=self._carpeta, width=38, style="Suave.TLabel").grid(
            row=1, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Button(marco, text="Elegir…", command=self.elegir_carpeta).grid(row=1, column=3)

        self._vigilar = tk.BooleanVar(value=bool(config.obtener("vigilar_carpeta")))
        ttk.Checkbutton(marco, text="Detectar música nueva automáticamente",
                        variable=self._vigilar).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=4)

        ttk.Label(marco, text="Revisar cada (segundos)").grid(row=3, column=0, sticky="w", pady=4)
        self._intervalo = tk.StringVar(value=str(config.obtener("intervalo_vigilancia_s")))
        combo = ttk.Combobox(marco, textvariable=self._intervalo, values=INTERVALOS,
                             state="readonly", width=6)
        combo.grid(row=3, column=1, sticky="w", padx=6)

        ttk.Label(marco, text="ReplayGain").grid(row=4, column=0, sticky="w", pady=4)
        modo_rg = str(config.obtener("replaygain_modo") or "apagado").lower()
        if modo_rg not in ("apagado", "pista", "album") and config.obtener("normalizar_volumen"):
            modo_rg = "pista"
        modos_rg = {"Apagado": "apagado", "Por pista": "pista", "Por álbum": "album"}
        self._rg_modos = modos_rg
        nombre_rg = next((k for k, v in modos_rg.items() if v == modo_rg), "Apagado")
        self._rg_modo = tk.StringVar(value=nombre_rg)
        ttk.Combobox(marco, textvariable=self._rg_modo, values=list(modos_rg.keys()), state="readonly", width=12).grid(row=4, column=1, sticky="w", padx=6)
        ttk.Label(marco, text="Preamp (dB)").grid(row=4, column=2, sticky="w", pady=4)
        self._rg_preamp = tk.StringVar(value=str(float(config.obtener("replaygain_preamp_db") or 0.0)))
        ttk.Spinbox(marco, from_=-12, to=12, increment=0.5, textvariable=self._rg_preamp, width=6).grid(row=4, column=3, sticky="w", padx=6)

        ttk.Label(marco, text="Fuente de información").grid(row=5, column=0, sticky="w", pady=4)
        fuentes = {"Automático (TheAudioDB + Wikipedia)": "auto", "TheAudioDB": "theaudiodb", "Wikipedia": "wikipedia"}
        self._fuentes_info = fuentes
        actual = config.obtener("info_fuente") or "auto"
        nombre_actual = next((k for k, v in fuentes.items() if v == actual), "Automático (TheAudioDB + Wikipedia)")
        self._fuente_info = tk.StringVar(value=nombre_actual)
        combo_info = ttk.Combobox(marco, textvariable=self._fuente_info, values=list(fuentes.keys()),
                                  state="readonly", width=30)
        combo_info.grid(row=5, column=1, columnspan=2, sticky="w", padx=6)

        ttk.Separator(marco).grid(row=6, column=0, columnspan=4, sticky="ew", pady=(8, 6))
        ttk.Label(marco, text="Letras").grid(row=7, column=0, sticky="w", pady=4)

        ttk.Label(marco, text="Fuente").grid(row=8, column=0, sticky="w", pady=4)
        self._letras_fuente = tk.StringVar(value=config.obtener("letras_fuente") or "Sans")
        fuentes_disp = sorted(set(tkfont.families()))
        comunes = [f for f in ("Sans", "Serif", "Monospace", "DejaVu Sans", "DejaVu Serif", "Noto Sans") if f in fuentes_disp]
        valores_fuentes = comunes + [f for f in fuentes_disp if f not in comunes][:80]
        combo_fuente = ttk.Combobox(marco, textvariable=self._letras_fuente, values=valores_fuentes, state="readonly", width=24)
        combo_fuente.grid(row=8, column=1, sticky="w", padx=6)

        ttk.Label(marco, text="Tamaño").grid(row=8, column=2, sticky="w", pady=4)
        self._letras_tamano = tk.StringVar(value=str(config.obtener("letras_tamano") or 12))
        tam = ttk.Spinbox(marco, from_=8, to=48, textvariable=self._letras_tamano, width=4)
        tam.grid(row=8, column=3, sticky="w", padx=6)

        ttk.Label(marco, text="Tema letras").grid(row=9, column=0, sticky="w", pady=4)
        self._letras_tema = tk.StringVar(value=config.obtener("letras_tema") or "claro")
        combo_tema_letras = ttk.Combobox(marco, textvariable=self._letras_tema, values=["claro", "oscuro"], state="readonly", width=10)
        combo_tema_letras.grid(row=9, column=1, sticky="w", padx=6)

        self._letras_centrado = tk.BooleanVar(value=bool(config.obtener("letras_centrado")))
        ttk.Checkbutton(marco, text="Centrar letra", variable=self._letras_centrado).grid(row=9, column=2, columnspan=2, sticky="w", padx=6)

        ttk.Label(marco, text="Panel derecho").grid(row=10, column=0, sticky="w", pady=4)
        self._letras_panel = tk.StringVar(value="Visualización" if (config.obtener("letras_panel_derecho") == "visualizacion") else "Carátula")
        combo_panel = ttk.Combobox(marco, textvariable=self._letras_panel, values=["Carátula", "Visualización"], state="readonly", width=14)
        combo_panel.grid(row=10, column=1, sticky="w", padx=6)

        ttk.Label(marco, text="Tipo visualización").grid(row=10, column=2, sticky="w", pady=4)
        mapa_viz = {"aleatorio": "Aleatorio", "barras": "Barras", "ondas": "Ondas", "mixto": "Mixto"}
        actual_viz = (config.obtener("visualizacion_tipo") or "aleatorio").strip().lower()
        self._viz_tipo = tk.StringVar(value=mapa_viz.get(actual_viz, "Aleatorio"))
        combo_viz = ttk.Combobox(marco, textvariable=self._viz_tipo, values=list(mapa_viz.values()), state="readonly", width=10)
        combo_viz.grid(row=10, column=3, sticky="w", padx=6)

        ttk.Separator(marco).grid(row=11, column=0, columnspan=4, sticky="ew", pady=(8, 6))
        ttk.Label(marco, text="Información (ventana)").grid(row=12, column=0, sticky="w", pady=4)

        ttk.Label(marco, text="Fuente").grid(row=13, column=0, sticky="w", pady=4)
        self._info_texto_fuente = tk.StringVar(value=config.obtener("info_texto_fuente") or "Sans")
        combo_fuente_info = ttk.Combobox(marco, textvariable=self._info_texto_fuente, values=valores_fuentes, state="readonly", width=24)
        combo_fuente_info.grid(row=13, column=1, sticky="w", padx=6)
        ttk.Label(marco, text="Tamaño").grid(row=13, column=2, sticky="w", pady=4)
        self._info_texto_tamano = tk.StringVar(value=str(config.obtener("info_texto_tamano") or 11))
        tam_info = ttk.Spinbox(marco, from_=8, to=48, textvariable=self._info_texto_tamano, width=4)
        tam_info.grid(row=13, column=3, sticky="w", padx=6)

        ttk.Label(marco, text="Tema info").grid(row=14, column=0, sticky="w", pady=4)
        self._info_tema = tk.StringVar(value=config.obtener("info_tema") or "claro")
        combo_tema_info = ttk.Combobox(marco, textvariable=self._info_tema, values=["claro", "oscuro"], state="readonly", width=10)
        combo_tema_info.grid(row=14, column=1, sticky="w", padx=6)

        ttk.Separator(marco).grid(row=15, column=0, columnspan=4, sticky="ew", pady=(8, 6))
        ttk.Label(marco, text="Reproducción").grid(row=16, column=0, sticky="w", pady=4)

        self._reanudar = tk.BooleanVar(value=bool(config.obtener("reanudar_sesion")))
        ttk.Checkbutton(marco, text="Reanudar sesión al iniciar", variable=self._reanudar).grid(
            row=16, column=1, columnspan=3, sticky="w", pady=4)

        ttk.Label(marco, text="Crossfade (s)").grid(row=17, column=0, sticky="w", pady=4)
        self._crossfade = tk.StringVar(value=str(int(config.obtener("crossfade_seg") or 0)))
        sp_cf = ttk.Spinbox(marco, from_=0, to=15, textvariable=self._crossfade, width=5)
        sp_cf.grid(row=17, column=1, sticky="w", padx=6)

        ttk.Label(marco, text="Salida de audio").grid(row=18, column=0, sticky="w", pady=4)
        self._salida_audio = tk.StringVar(value="")
        self._salidas_audio = [{"id": "", "nombre": "Automática (predeterminada)"}]
        self._combo_salida = ttk.Combobox(marco, textvariable=self._salida_audio, state="readonly", width=38)
        self._combo_salida.grid(row=18, column=1, columnspan=2, sticky="ew", padx=6)
        ttk.Button(marco, text="Actualizar", command=self._cargar_salidas_audio).grid(row=18, column=3, sticky="w")
        self._cargar_salidas_audio()

        ttk.Separator(marco).grid(row=19, column=0, columnspan=4, sticky="ew", pady=(8, 6))
        ttk.Label(marco, text="Red local / Podcasts").grid(row=20, column=0, sticky="w", pady=4)

        self._stream_activo = tk.BooleanVar(value=bool(config.obtener("stream_lan_activo")))
        ttk.Checkbutton(marco, text="Transmitir por red local (LAN)", variable=self._stream_activo).grid(row=20, column=1, columnspan=3, sticky="w", pady=4)
        ttk.Label(marco, text="Puerto stream").grid(row=21, column=0, sticky="w", pady=4)
        self._stream_puerto = tk.StringVar(value=str(int(config.obtener("stream_lan_puerto") or 8000)))
        sp_port = ttk.Spinbox(marco, from_=1024, to=65535, textvariable=self._stream_puerto, width=7)
        sp_port.grid(row=21, column=1, sticky="w", padx=6)
        self._stream_url = tk.StringVar(value="")
        ttk.Label(marco, textvariable=self._stream_url, style="Suave.TLabel").grid(row=21, column=2, columnspan=2, sticky="w", padx=6)
        self._actualizar_url_stream()

        ttk.Label(marco, text="Máx. descargas").grid(row=22, column=0, sticky="w", pady=4)
        self._pod_auto = tk.BooleanVar(value=bool(config.obtener("podcast_auto_descargar")))
        ttk.Checkbutton(marco, text="Auto-descargar podcasts nuevos", variable=self._pod_auto).grid(row=22, column=1, columnspan=2, sticky="w", pady=4)
        self._pod_max = tk.StringVar(value=str(int(config.obtener("podcast_max_descargas") or 20)))
        sp_pod = ttk.Spinbox(marco, from_=1, to=200, textvariable=self._pod_max, width=5)
        sp_pod.grid(row=22, column=3, sticky="w", padx=6)

        ttk.Separator(marco).grid(row=23, column=0, columnspan=4, sticky="ew", pady=(8, 6))
        ttk.Label(marco, text="Backup configuración").grid(row=24, column=0, sticky="w", pady=4)
        bk = ttk.Frame(marco)
        bk.grid(row=24, column=1, columnspan=3, sticky="w", pady=4)
        ttk.Button(bk, text="Exportar…", command=self._exportar_config).pack(side="left")
        ttk.Button(bk, text="Importar…", command=self._importar_config).pack(side="left", padx=(6,0))

        btns = ttk.Frame(marco)
        btns.grid(row=25, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="Aceptar", command=self._aceptar).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Aplicar", command=self._aplicar_todo).pack(side="left", padx=(0,6))
        ttk.Button(btns, text="Cerrar", command=self._cerrar).pack(side="left")

    def _exportar_config(self):
        from nucleo import rutas
        ruta = filedialog.asksaveasfilename(
            title="Exportar configuración",
            defaultextension=".zip",
            filetypes=[("Backup Linamp (.zip)", "*.zip"), ("JSON", "*.json"), ("Todos", "*.*")],
            initialfile="linamp-config-backup.zip",
            parent=self._ventana or self.ctx.raiz,
        )
        if not ruta:
            return
        try:
            if ruta.lower().endswith(".json"):
                # solo config
                with open(rutas.RUTA_CONFIG, "r", encoding="utf-8") as f:
                    data = json.load(f)
                with open(ruta, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            else:
                with zipfile.ZipFile(ruta, "w", compression=zipfile.ZIP_DEFLATED) as z:
                    if os.path.exists(rutas.RUTA_CONFIG):
                        z.write(rutas.RUTA_CONFIG, "config.json")
                    offsets = os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "letras_offsets.json")
                    if os.path.exists(offsets):
                        z.write(offsets, "letras_offsets.json")
                    progreso = os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "podcast_progreso.json")
                    if os.path.exists(progreso):
                        z.write(progreso, "podcast_progreso.json")
                    desc = os.path.join(os.path.dirname(rutas.RUTA_CONFIG), "podcast_descargas.json")
                    if os.path.exists(desc):
                        z.write(desc, "podcast_descargas.json")
            messagebox.showinfo("Configuración", "Backup exportado.", parent=self._ventana or self.ctx.raiz)
        except Exception as e:
            messagebox.showerror("Configuración", f"No se pudo exportar: {e}", parent=self._ventana or self.ctx.raiz)

    def _importar_config(self):
        from nucleo import rutas
        ruta = filedialog.askopenfilename(
            title="Importar configuración",
            filetypes=[("Backup Linamp", "*.zip *.json"), ("Todos", "*.*")],
            parent=self._ventana or self.ctx.raiz,
        )
        if not ruta:
            return
        if not messagebox.askyesno("Configuración", "Esto importará configuración desde el backup.\nSe aplicará al pulsar Aceptar/Aplicar después de revisar, excepto el archivo de config que se cargará ahora.\n\n¿Continuar?", parent=self._ventana or self.ctx.raiz):
            return
        try:
            config_data = None
            if ruta.lower().endswith(".json"):
                with open(ruta, "r", encoding="utf-8") as f:
                    config_data = json.load(f)
            else:
                with zipfile.ZipFile(ruta, "r") as z:
                    names = z.namelist()
                    if "config.json" in names:
                        config_data = json.loads(z.read("config.json").decode("utf-8"))
                    base = os.path.dirname(rutas.RUTA_CONFIG)
                    os.makedirs(base, exist_ok=True)
                    for nombre in ("letras_offsets.json", "podcast_progreso.json", "podcast_descargas.json"):
                        if nombre in names:
                            with open(os.path.join(base, nombre), "wb") as f:
                                f.write(z.read(nombre))
            if isinstance(config_data, dict):
                # guardar config y recargar en memoria
                os.makedirs(os.path.dirname(rutas.RUTA_CONFIG), exist_ok=True)
                with open(rutas.RUTA_CONFIG, "w", encoding="utf-8") as f:
                    json.dump(config_data, f, ensure_ascii=False, indent=2)
                try:
                    self.ctx.config.cargar()
                except Exception:
                    pass
                # refrescar UI de ajustes
                self._cerrar()
                self._construir()
                self.ctx.bus.emitir("tema_cambiado", self.ctx.config.obtener("tema"))
                self.ctx.bus.emitir("letras_apariencia_cambiada")
            messagebox.showinfo("Configuración", "Backup importado. Revisa y pulsa Aplicar/Aceptar si deseas confirmar cambios.", parent=self._ventana or self.ctx.raiz)
        except Exception as e:
            messagebox.showerror("Configuración", f"No se pudo importar: {e}", parent=self._ventana or self.ctx.raiz)

    def _aplicar_todo(self):
        config = self.ctx.config
        # tema app
        config.establecer("tema", self._tema.get())
        self.ctx.bus.emitir("tema_cambiado", self._tema.get())
        # carpeta (solo al aplicar/aceptar)
        if self._carpeta is not None:
            val = self._carpeta.get()
            if val and val != "(ninguna)":
                anterior = config.obtener("carpeta_musica")
                config.establecer("carpeta_musica", val)
                if val != anterior:
                    log.info("Carpeta de música: %s", val)
                    self.ctx.bus.emitir("carpeta_cambiada")
        # vigilancia/intervalo/normalizar
        config.establecer("vigilar_carpeta", bool(self._vigilar.get()))
        try:
            config.establecer("intervalo_vigilancia_s", int(float(self._intervalo.get())))
        except Exception:
            pass
        modo_rg = self._rg_modos.get(self._rg_modo.get(), "apagado")
        try:
            preamp_rg = max(-12.0, min(12.0, float(self._rg_preamp.get().replace(",", "."))))
        except Exception:
            preamp_rg = 0.0
        config.establecer_varios({
            "replaygain_modo": modo_rg,
            "replaygain_preamp_db": preamp_rg,
            "normalizar_volumen": modo_rg != "apagado",
        })
        # fuente info
        config.establecer("info_fuente", self._fuentes_info.get(self._fuente_info.get(), "auto"))
        # letras
        self._cambiar_letras()
        # reproduccion
        config.establecer("reanudar_sesion", bool(self._reanudar.get()))
        self._guardar_crossfade()
        self._guardar_salida_audio()
        self._guardar_stream()
        self._guardar_podcasts_cfg()
        # refrescar URL mostrada
        try:
            self._actualizar_url_stream()
        except Exception:
            pass

    def _aceptar(self):
        self._aplicar_todo()
        self._cerrar()

    def _cambiar_tema(self):
        self.ctx.config.establecer("tema", self._tema.get())
        self.ctx.bus.emitir("tema_cambiado", self._tema.get())

    def _cambiar_letras(self):
        try:
            tam = max(8, min(48, int(float(self._letras_tamano.get() or 12))))
        except Exception:
            tam = 12
        panel = "visualizacion" if (self._letras_panel.get() == "Visualización") else "caratula"
        mapa_viz = {"Aleatorio": "aleatorio", "Barras": "barras", "Ondas": "ondas", "Mixto": "mixto"}
        viz_tipo = mapa_viz.get(getattr(self, "_viz_tipo", None).get() if getattr(self, "_viz_tipo", None) else "Aleatorio", "aleatorio")
        try:
            tam_info = max(8, min(48, int(float(self._info_texto_tamano.get() or 11))))
        except Exception:
            tam_info = 11
        self.ctx.config.establecer_varios({
            "letras_fuente": (self._letras_fuente.get() or "Sans"),
            "letras_tamano": tam,
            "letras_tema": (self._letras_tema.get() or "claro"),
            "letras_centrado": bool(self._letras_centrado.get()),
            "letras_panel_derecho": panel,
            "visualizacion_tipo": viz_tipo,
            "info_texto_fuente": (self._info_texto_fuente.get() or "Sans"),
            "info_texto_tamano": tam_info,
            "info_tema": (self._info_tema.get() or "claro"),
        })
        self.ctx.bus.emitir("letras_apariencia_cambiada")

    def _guardar_crossfade(self):
        try:
            v = max(0, min(15, int(float(self._crossfade.get() or 0))))
        except Exception:
            v = 0
        self.ctx.config.establecer("crossfade_seg", v)

    def _cargar_salidas_audio(self):
        guardada = str(self.ctx.config.obtener("salida_audio") or "")
        actual = self._salida_audio.get() if hasattr(self, "_salida_audio") else ""
        # Si el usuario ya eligió algo en el combo, preservarlo.
        seleccion = actual or guardada
        dispositivos = [{"id": "", "nombre": "Automática (predeterminada)"}]
        try:
            for d in self.ctx.motor.listar_salidas_audio():
                dev_id = str(d.get("id") or "")
                nombre = str(d.get("nombre") or dev_id)
                if dev_id:
                    dispositivos.append({"id": dev_id, "nombre": nombre})
        except Exception:
            pass
        # Si la salida guardada no está presente, mostrarla igual para no perderla.
        ids = {d["id"] for d in dispositivos}
        if seleccion and seleccion not in ids:
            dispositivos.append({"id": seleccion, "nombre": seleccion + " (no disponible)"})
        self._salidas_audio = dispositivos
        self._mapa_salida_nombre_a_id = {d["nombre"]: d["id"] for d in dispositivos}
        nombres = [d["nombre"] for d in dispositivos]
        self._combo_salida["values"] = nombres
        nombre_sel = next((d["nombre"] for d in dispositivos if d["id"] == seleccion), nombres[0])
        self._salida_audio.set(nombre_sel)

    def _id_salida_seleccionada(self):
        nombre = self._salida_audio.get()
        mapa = getattr(self, "_mapa_salida_nombre_a_id", {})
        if nombre in mapa:
            return str(mapa[nombre] or "")
        # fallback: si ya es un id
        for d in getattr(self, "_salidas_audio", []):
            if d.get("id") == nombre:
                return str(d.get("id") or "")
        return ""

    def _guardar_salida_audio(self):
        salida = self._id_salida_seleccionada()
        actual = str(self.ctx.config.obtener("salida_audio") or "")
        if salida == actual:
            return
        self.ctx.config.establecer("salida_audio", salida)
        try:
            self.ctx.motor.establecer_salida_audio(salida)
        except Exception:
            pass

    def _actualizar_url_stream(self):
        try:
            import socket
            p = max(1024, min(65535, int(float(self._stream_puerto.get() or 8000))))
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
        except Exception:
            ip = "127.0.0.1"
            try:
                p = int(float(self._stream_puerto.get() or 8000))
            except Exception:
                p = 8000
        self._stream_url.set(f"URL: http://{ip}:{p}/stream.mp3")

    def _guardar_stream(self):
        try:
            puerto = max(1024, min(65535, int(float(self._stream_puerto.get() or 8000))))
        except Exception:
            puerto = 8000
        activo = bool(self._stream_activo.get())
        self.ctx.config.establecer_varios({"stream_lan_activo": activo, "stream_lan_puerto": puerto})
        try:
            self.ctx.motor.configurar_stream(activo, puerto)
        except Exception:
            pass
        self._actualizar_url_stream()

    def _guardar_podcasts_cfg(self):
        try:
            maxn = max(1, min(200, int(float(self._pod_max.get() or 20))))
        except Exception:
            maxn = 20
        self.ctx.config.establecer_varios({
            "podcast_auto_descargar": bool(self._pod_auto.get()),
            "podcast_max_descargas": maxn,
        })

    def elegir_carpeta(self):
        actual = self._carpeta.get() if self._carpeta is not None else (self.ctx.config.obtener("carpeta_musica") or "")
        if actual == "(ninguna)":
            actual = ""
        inicial = actual if actual and os.path.isdir(actual) else os.path.expanduser("~")
        padre = self._ventana if self._ventana is not None else self.ctx.raiz
        ruta = filedialog.askdirectory(parent=padre, initialdir=inicial,
                                       title="Carpeta de música")
        if not ruta:
            return
        # solo se aplica al pulsar Aplicar/Aceptar
        if self._carpeta is not None:
            self._carpeta.set(ruta)
