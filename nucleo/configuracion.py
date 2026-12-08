"""Configuración del usuario guardada en un archivo JSON."""
import copy
import json
import os

from nucleo import registro_errores, rutas

log = registro_errores.obtener("configuracion")


def _carpeta_musica_por_defecto():
    casa = os.path.expanduser("~")
    for nombre in ("Música", "Music"):
        ruta = os.path.join(casa, nombre)
        if os.path.isdir(ruta):
            return ruta
    return ""  # el usuario la elige en Ajustes


VALORES_POR_DEFECTO = {
    "carpeta_musica": _carpeta_musica_por_defecto(),
    "tema": "winamp",
    "ui_version": 2,  # 2 = distribución y aspecto tipo Winamp
    "volumen": 70,
    "vigilar_carpeta": True,
    "intervalo_vigilancia_s": 30,
    "aleatorio": False,
    "orden_columna": "",  # columna de la biblioteca por la que se ordena
    "orden_ascendente": True,
    "repetir": "no",  # "no", "lista" o "pista"
    "paneles_visibles": {"reproductor": True, "biblioteca": True,
                         "lista": True, "letras": True, "registro": False, "ecualizador": True},
    "geometria_ventana": "",
    "red_usuario": "",  # usuario y dominio de la red local (la contraseña NO se guarda)
    "red_dominio": "",
    "red_direccion": "",
    "biblioteca_vista": "carpetas",
    "biblioteca_filtro": "",
    "biblioteca_carpeta": "",
    "biblioteca_subcarpetas": True,
    "eq_activo": False,
    "eq_preamp": 0.0,
    "eq_bandas": [0.0] * 10,
    "eq_preset": "Plano",
    "eq_presets_usuario": {},  # nombre -> {"preamp": x, "bandas": [10 valores]}
    "orden_paneles": ["biblioteca", "lista"],
    "letras_fuente": "Sans",
    "letras_tamano": 12,
    "letras_tema": "claro",
    "letras_centrado": False,
    "letras_modo": "letras",
    "info_fuente": "auto",
    "info_texto_fuente": "Sans",
    "info_texto_tamano": 11,
    "info_tema": "claro",
    "radios_fuentes": [],
    "podcasts_fuentes": [],
    "podcast_orden": "nuevos",
    "favoritos": [],
    "normalizar_volumen": False,
    "replaygain_modo": "apagado",
    "replaygain_preamp_db": 0.0,
    "control_web_activo": False,
    "control_web_puerto": 8765,
    "panel_top_sash": 0,
    "reanudar_sesion": False,
    "ultima_pista_ruta": "",
    "ultima_pista_indice": -1,
    "ultima_pos_ms": 0,
    "crossfade_seg": 0,
    "historial_reproduccion": [],
    "stream_lan_activo": False,
    "stream_lan_puerto": 8000,
    "salida_audio": "",
    "listas_inteligentes": [],
    "podcast_auto_descargar": False,
    "podcast_max_descargas": 20,
    "letras_panel_derecho": "caratula",
    "visualizacion_tipo": "aleatorio",
}


class Configuracion:
    def __init__(self, ruta=rutas.RUTA_CONFIG):
        self._ruta = ruta
        self._datos = copy.deepcopy(VALORES_POR_DEFECTO)

    def cargar(self):
        try:
            with open(self._ruta, "r", encoding="utf-8") as archivo:
                leido = json.load(archivo)
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            log.exception("Configuración ilegible; se usan los valores por defecto")
            return
        if isinstance(leido, dict):
            for clave, valor in leido.items():
                if clave in VALORES_POR_DEFECTO:
                    self._datos[clave] = valor
            if leido.get("ui_version", 1) < 2:
                # primera vez con el aspecto tipo Winamp: se estrena su tema y su distribución de ventanas
                self._datos["tema"] = VALORES_POR_DEFECTO["tema"]
                self._datos["paneles_visibles"] = copy.deepcopy(VALORES_POR_DEFECTO["paneles_visibles"])
                self._datos["geometria_ventana"] = ""
                self._datos["ui_version"] = 2

    def obtener(self, clave):
        return self._datos.get(clave, VALORES_POR_DEFECTO.get(clave))

    def establecer(self, clave, valor):
        self._datos[clave] = valor
        self.guardar()

    def establecer_varios(self, valores):
        """Cambia varias claves y escribe el archivo una sola vez."""
        self._datos.update(valores)
        self.guardar()

    def guardar(self):
        try:
            os.makedirs(os.path.dirname(self._ruta), exist_ok=True)
            temporal = self._ruta + ".tmp"
            with open(temporal, "w", encoding="utf-8") as archivo:
                json.dump(self._datos, archivo, ensure_ascii=False, indent=2)
            os.replace(temporal, self._ruta)
        except OSError:
            log.exception("No se pudo guardar la configuración")
