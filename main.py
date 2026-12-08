"""Linamp advance - punto de entrada.

Este archivo solo arranca las piezas y las conecta. La lógica vive en:
  nucleo/     configuración, registro de errores, bus de eventos
  servicios/  motor de audio, base de datos, escaneo, etiquetas
  modulos/    los módulos de la interfaz
  interfaz/   temas y ventana principal
"""
import os
import sys
import tkinter as tk
from tkinter import messagebox

from interfaz import temas
from interfaz.ventana_principal import VentanaPrincipal
from nucleo import registro_errores, rutas
from nucleo.configuracion import Configuracion
from nucleo.contexto import Contexto
from nucleo.eventos import BusEventos
from servicios import etiquetas
from servicios.base_datos import BaseDatos
from servicios.motor_audio import MotorAudio, MotorAudioError


def main():
    registro_errores.iniciar()
    log = registro_errores.obtener("main")
    log.info("Iniciando Linamp advance 7.1.9")

    config = Configuracion()
    config.cargar()

    raiz = tk.Tk()
    try:
        raiz._icono = tk.PhotoImage(file=os.path.join(os.path.dirname(__file__), "icon.png"))
        raiz.iconphoto(True, raiz._icono)
    except Exception:
        pass
    registro_errores.enganchar_tk(raiz)
    if not etiquetas.mutagen_disponible():
        log.error("mutagen no está instalado")
        messagebox.showwarning(
            "Linamp advance",
            "No se encontró la biblioteca «mutagen», así que no se pueden leer las "
            "etiquetas (título, artista, álbum, duración) de tus canciones.\n\n"
            "Instálala con:\n    sudo apt install python3-mutagen\n"
            "y reinicia el programa: las canciones se releerán solas.")
    try:
        motor = MotorAudio(config.obtener("volumen"))
        motor.configurar_stream(config.obtener("stream_lan_activo"), config.obtener("stream_lan_puerto"))
        motor.establecer_salida_audio(config.obtener("salida_audio"))
    except MotorAudioError as error:
        log.error("%s", error)
        messagebox.showerror("Linamp advance", str(error))
        raiz.destroy()
        return 1
    db = BaseDatos(rutas.RUTA_DB)

    bus = BusEventos()
    bus.suscribir("tema_cambiado", lambda nombre: temas.aplicar(raiz, nombre))
    temas.aplicar(raiz, config.obtener("tema"))

    ventana = VentanaPrincipal(Contexto(raiz, config, bus, motor, db))
    argumentos = [a for a in sys.argv[1:] if not a.startswith("-")]
    if argumentos:  # linamp-advance-python cancion.mp3 http://radio... carpeta/ lista.m3u8
        raiz.after(700, lambda: ventana.abrir.abrir_argumentos(argumentos))
    ventana.ejecutar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
