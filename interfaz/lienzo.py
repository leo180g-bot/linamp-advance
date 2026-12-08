"""Lienzos: dónde dibujan los pintores. El de Tk (producción) y el de PIL (pruebas y vista previa)."""


def familia_base():
    """Familia de la fuente predeterminada de Tk (p. ej. «DejaVu Sans»); «TkDefaultFont» es solo un nombre."""
    try:
        from tkinter import font as tkfont
        return tkfont.nametofont("TkDefaultFont").actual("family")
    except Exception:
        return "Helvetica"


class LienzoTk:
    """Dibuja en un tk.Canvas. Los rectángulos incluyen sus dos esquinas."""

    def __init__(self, canvas, fuente=None):
        self.canvas = canvas
        self.fuente = fuente or familia_base()

    def limpiar(self):
        self.canvas.delete("all")

    def rect(self, x0, y0, x1, y1, relleno=None):
        if relleno:
            self.canvas.create_rectangle(x0, y0, x1 + 1, y1 + 1, fill=relleno, outline="")

    def linea(self, x0, y0, x1, y1, color):
        # Tk no pinta el último píxel de una línea: se alarga 1 px en su dirección
        self.canvas.create_line(x0, y0, x1 + (1 if x1 != x0 else 0), y1 + (1 if y1 != y0 else 0), fill=color)

    def poligono(self, puntos, relleno):
        plano = [v for p in puntos for v in p]
        self.canvas.create_polygon(*plano, fill=relleno, outline="")

    def texto(self, x, y, cadena, color, ancla="center", tam=8, negrita=False):
        fuente = (self.fuente, tam, "bold" if negrita else "normal")
        self.canvas.create_text(x, y, text=cadena, fill=color, font=fuente,
                                anchor={"center": "center", "izq": "w", "der": "e"}[ancla])
