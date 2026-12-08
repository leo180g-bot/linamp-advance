"""Bus de eventos: los módulos se hablan por aquí y nunca se importan entre sí.

Eventos de la versión 0.1:
  agregar_pistas(pistas, reproducir=False)  biblioteca -> lista
  pedir_reproducir / pedir_siguiente / pedir_anterior   reproductor -> lista
  pista_iniciada(pista)      lista -> reproductor
  pista_terminada            reproductor -> lista
  pista_con_error            reproductor -> lista
  pista_detenida             lista -> reproductor
  tema_cambiado(nombre)      ajustes -> todos
  carpeta_cambiada           ajustes -> biblioteca
  arrastre_soltado(pistas, x_root, y_root)   biblioteca -> lista (arrastrar y soltar)
  agregar_pistas_siguiente(pistas)   biblioteca -> lista (colocar justo después de la que suena)
  cerrando                   ventana -> todos (guardar el estado)
  explorar_red(url=None)     menú / Abrir enlace -> ventana de red local
  conectar_smb               menú -> pide la dirección SMB y abre la ventana de red
  exportar_lista(ruta)       abrir -> lista (guardar como M3U8)
  biblioteca_actualizada(resumen)   biblioteca -> quien quiera
"""
from nucleo import registro_errores

log = registro_errores.obtener("eventos")


class BusEventos:
    def __init__(self):
        self._suscriptores = {}

    def suscribir(self, evento, funcion):
        self._suscriptores.setdefault(evento, []).append(funcion)

    def emitir(self, evento, *args, **kwargs):
        for funcion in list(self._suscriptores.get(evento, [])):
            try:
                funcion(*args, **kwargs)
            except Exception:
                log.exception("Falló un suscriptor del evento '%s'", evento)
