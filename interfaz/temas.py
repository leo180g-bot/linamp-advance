"""Temas de color. «winamp» (el predeterminado) imita el aspecto clásico: azul oscuro, pantalla
LCD verde y listas negras con texto verde. «oscuro» y «claro» usan la misma distribución."""
import tkinter as tk
from tkinter import ttk

NOMBRES = ("winamp", "oscuro", "claro")

_WINAMP = {
    "fondo": "#2f3150", "panel": "#3b3d63", "campo": "#000000",
    "texto": "#e6e8f0", "texto_suave": "#9aa0c0", "acento": "#00e000",
    "seleccion": "#0a0a96", "seleccion_texto": "#ffffff", "borde": "#14142a",
    # ventanas dibujadas a mano
    "fondo_ventana": "#363a5c", "bisel_claro": "#6f739a", "bisel_oscuro": "#12122a",
    "barra_titulo": "#23213a", "dorado": "#c9a43a", "titulo_texto": "#f2f2f2",
    "lcd_fondo": "#050309", "lcd_texto": "#00e000", "boton": "#8d98a8", "boton_texto": "#1c1c2c",
    "led_encendido": "#00e000", "led_apagado": "#2a3a2a", "ranura": "#0e0e1c", "pulgar": "#b4bcc8",
    "pulgar_posicion": "#d3cf8e", "eq_barra": "#d8c01a", "vol_relleno": "#d98a2b", "bal_relleno": "#4caf3c",
    "eq_texto": "#d9b43a", "eq_linea": "#4a4d78",
    # listas y botones de la biblioteca
    "lista_fondo": "#000000", "lista_texto": "#00e000", "lista_actual": "#ffffff", "lista_seleccion": "#0a0a96",
    "cabecera": "#43416b", "cabecera_texto": "#d0e8d4", "boton_claro": "#b9c5d1",
}


def _derivar(base):
    c = dict(base)
    c.update({
        "fondo_ventana": base["panel"], "bisel_claro": base["bisel_claro"], "bisel_oscuro": base["bisel_oscuro"],
        "barra_titulo": base["fondo"], "dorado": base["acento"], "titulo_texto": base["texto"],
        "lcd_fondo": base["campo"], "lcd_texto": base["acento"], "boton": base["boton"], "boton_texto": base["texto"],
        "led_encendido": base["acento"], "led_apagado": base["borde"], "ranura": base["campo"],
        "pulgar": base["pulgar"], "pulgar_posicion": base["acento"], "eq_barra": base["acento"],
        "vol_relleno": base["acento"], "bal_relleno": base["acento"], "eq_texto": base["texto_suave"],
        "eq_linea": base["borde"], "lista_fondo": base["campo"], "lista_texto": base["texto"],
        "lista_actual": base["acento"], "lista_seleccion": base["seleccion"], "cabecera": base["panel"],
        "cabecera_texto": base["texto"], "boton_claro": base["boton"],
    })
    return c


_OSCURO = _derivar({
    "fondo": "#1e1f22", "panel": "#2b2d31", "campo": "#17181a", "texto": "#e6e6e6", "texto_suave": "#9aa0a6",
    "acento": "#4cc38a", "seleccion": "#2f6f4f", "seleccion_texto": "#ffffff", "borde": "#3a3d42",
    "bisel_claro": "#4a4d55", "bisel_oscuro": "#0e0f11", "boton": "#3a3d44", "pulgar": "#6b7078",
})
_CLARO = _derivar({
    "fondo": "#f3f3f3", "panel": "#e4e6e9", "campo": "#ffffff", "texto": "#1d1d1f", "texto_suave": "#6b6f76",
    "acento": "#1a8f5a", "seleccion": "#cfeedd", "seleccion_texto": "#0b3d26", "borde": "#c4c8ce",
    "bisel_claro": "#ffffff", "bisel_oscuro": "#9ea3ab", "boton": "#d5d8dd", "pulgar": "#b8bcc3",
})
TEMAS = {"winamp": _WINAMP, "oscuro": _OSCURO, "claro": _CLARO}


def colores(nombre):
    return TEMAS.get(nombre, _WINAMP)


def _colorear_menu(menu, c):
    menu.configure(background=c["panel"], foreground=c["texto"], activebackground=c["seleccion"],
                   activeforeground=c["seleccion_texto"], borderwidth=0)
    for hijo in menu.winfo_children():
        if isinstance(hijo, tk.Menu):
            _colorear_menu(hijo, c)


def aplicar(raiz, nombre):
    c = colores(nombre)
    estilo = ttk.Style(raiz)
    try:
        estilo.theme_use("clam")
    except tk.TclError:
        pass
    raiz.configure(background=c["fondo"])

    estilo.configure(".", background=c["fondo"], foreground=c["texto"], fieldbackground=c["campo"],
                     bordercolor=c["borde"], darkcolor=c["borde"], lightcolor=c["borde"],
                     troughcolor=c["ranura"], focuscolor=c["fondo"], insertcolor=c["lista_texto"])
    estilo.configure("TButton", background=c["boton_claro"], foreground=c["boton_texto"], padding=(10, 3),
                     borderwidth=1, relief="raised")
    estilo.map("TButton", background=[("active", c["pulgar"]), ("pressed", c["boton"])],
               foreground=[("active", c["boton_texto"])])
    for clase in ("TCheckbutton", "TRadiobutton"):
        estilo.configure(clase, background=c["fondo"], foreground=c["texto"], indicatorcolor=c["campo"])
        estilo.map(clase, background=[("active", c["fondo"])], indicatorcolor=[("selected", c["acento"])])
    estilo.configure("TEntry", fieldbackground=c["campo"], foreground=c["lista_texto"], insertcolor=c["lista_texto"])
    estilo.configure("TCombobox", fieldbackground=c["campo"], background=c["boton_claro"],
                     foreground=c["lista_texto"], arrowcolor=c["boton_texto"])
    estilo.map("TCombobox", fieldbackground=[("readonly", c["campo"])], foreground=[("readonly", c["lista_texto"])],
               selectbackground=[("readonly", c["campo"])], selectforeground=[("readonly", c["lista_texto"])])
    raiz.option_add("*TCombobox*Listbox.background", c["campo"])
    raiz.option_add("*TCombobox*Listbox.foreground", c["lista_texto"])
    raiz.option_add("*TCombobox*Listbox.selectBackground", c["lista_seleccion"])
    raiz.option_add("*TCombobox*Listbox.selectForeground", c["lista_actual"])

    # listas: fondo negro, texto verde, selección azul (como Winamp)
    estilo.configure("Treeview", background=c["lista_fondo"], fieldbackground=c["lista_fondo"],
                     foreground=c["lista_texto"], rowheight=19, borderwidth=0)
    estilo.map("Treeview", background=[("selected", c["lista_seleccion"])],
               foreground=[("selected", c["lista_actual"])])
    estilo.configure("Treeview.Heading", background=c["cabecera"], foreground=c["cabecera_texto"],
                     relief="flat", padding=3)
    estilo.map("Treeview.Heading", background=[("active", c["bisel_claro"])])
    estilo.configure("TScrollbar", background=c["boton_claro"], troughcolor=c["ranura"],
                     arrowcolor=c["boton_texto"], bordercolor=c["bisel_oscuro"])
    estilo.configure("TPanedwindow", background=c["fondo"])
    estilo.configure("Sash", sashthickness=4, gripcount=0, bordercolor=c["borde"],
                     lightcolor=c["panel"], darkcolor=c["panel"])
    estilo.configure("Suave.TLabel", foreground=c["texto_suave"])
    estilo.configure("Titulo.TLabel", foreground=c["texto"], font=("TkDefaultFont", 10, "bold"))
    estilo.configure("Estado.TLabel", foreground=c["texto"])

    for clave, valor in (("background", c["panel"]), ("foreground", c["texto"]),
                         ("activeBackground", c["seleccion"]), ("activeForeground", c["seleccion_texto"])):
        raiz.option_add("*Menu." + clave, valor)
    ruta_menu = str(raiz.cget("menu"))
    if ruta_menu:
        _colorear_menu(raiz.nametowidget(ruta_menu), c)
