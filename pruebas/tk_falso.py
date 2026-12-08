"""tkinter falso para probar la lógica de los módulos SIN pantalla.

Las piezas de la interfaz aceptan cualquier llamada y no hacen nada, salvo las que la
lógica necesita de verdad (variables, listas de filas, paneles). No sustituye una
prueba con la ventana real.
"""
import sys
import types


class Widget:
    def __init__(self, *args, **kwargs):
        self.opciones = dict(kwargs)

    def configure(self, **kw):
        self.opciones.update(kw)

    config = configure

    def winfo_width(self):
        return 100

    def winfo_height(self):
        return 100

    def winfo_rootx(self):
        return 0

    def winfo_rooty(self):
        return 0

    def __getattr__(self, nombre):
        if nombre.startswith("__"):
            raise AttributeError(nombre)
        return lambda *a, **k: None  # grid, bind, after, heading, column...


class Variable:
    vacio = ""

    def __init__(self, value=None, **kw):
        self._v = self.vacio if value is None else value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


class VariableBool(Variable):
    vacio = False


class VariableDoble(Variable):
    vacio = 0.0


class Treeview(Widget):
    ALTO_FILA = 20

    def __init__(self, *a, **k):
        super().__init__()
        self.items, self.orden, self._sel = {}, [], ()

    def insert(self, padre, indice, iid=None, text="", values=(), **kw):
        if iid is None:
            iid = "I%d" % (len(self.items) + 1)
        self.items[iid] = {"padre": padre, "text": text, "values": values, "tags": kw.get("tags", ())}
        self.orden.append(iid)
        return iid

    def get_children(self, item=""):
        return tuple(i for i in self.orden if self.items[i]["padre"] == item)

    def delete(self, *iids):
        pendientes = list(iids)
        while pendientes:
            i = pendientes.pop()
            pendientes.extend(self.get_children(i))
            if i in self.items:
                del self.items[i]
                self.orden.remove(i)

    def selection(self):
        return self._sel

    def selection_set(self, iid):
        self._sel = (iid,) if isinstance(iid, str) else tuple(iid)

    def identify_row(self, y):
        hijos = self.get_children()
        i = int(y // self.ALTO_FILA)
        return hijos[i] if 0 <= i < len(hijos) else ""


class Canvas(Widget):
    """Canvas que registra lo que se dibuja y rechaza opciones que Tk no tiene."""
    VALIDAS = {"create_rectangle": {"fill", "outline", "width", "tags"}, "create_line": {"fill", "width", "tags"},
               "create_polygon": {"fill", "outline", "width", "tags"},
               "create_text": {"text", "fill", "font", "anchor", "tags"}}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.dibujado = []

    def _crear(self, nombre, args, kw):
        extra = set(kw) - self.VALIDAS[nombre]
        if extra:
            raise TypeError("%s no admite %s" % (nombre, sorted(extra)))
        self.dibujado.append((nombre, args, kw))

    def create_rectangle(self, *a, **k): self._crear("create_rectangle", a, k)
    def create_line(self, *a, **k): self._crear("create_line", a, k)
    def create_polygon(self, *a, **k): self._crear("create_polygon", a, k)
    def create_text(self, *a, **k): self._crear("create_text", a, k)
    def delete(self, *a): self.dibujado = []
    def winfo_width(self): return 100
    def winfo_height(self): return 14


class Menu(Widget):
    """Menú que registra sus entradas para poder probarlas: (tipo, etiqueta, comando, estado)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.entradas, self.emergente = [], None

    def add_command(self, label="", command=None, state="normal", **k):
        self.entradas.append(("comando", label, command, state))

    def add_checkbutton(self, label="", command=None, **k):
        self.entradas.append(("marca", label, command, "normal"))

    def add_radiobutton(self, label="", command=None, **k):
        self.entradas.append(("radio", label, command, "normal"))

    def add_separator(self, **k):
        self.entradas.append(("separador", "", None, "normal"))

    def etiquetas(self):
        return [e[1] for e in self.entradas if e[0] != "separador"]

    def invocar(self, etiqueta):
        e = [x for x in self.entradas if x[1] == etiqueta][0]
        assert e[3] != "disabled", etiqueta
        return e[2]()

    def tk_popup(self, x, y): self.emergente = (x, y)
    def grab_release(self): pass


class Fuente:
    def __init__(self, *a, **k): pass
    def measure(self, texto): return 6 * len(texto)


class PanedWindow(Widget):
    def __init__(self, *a, **k):
        super().__init__()
        self.paneles = []

    def add(self, hijo, **kw):
        self.paneles.append(hijo)

    def insert(self, pos, hijo, **kw):
        self.paneles.insert(pos, hijo)

    def forget(self, hijo):
        self.paneles.remove(hijo)


def instalar():
    """Sustituye tkinter por la versión falsa (hay que llamarlo antes de importar los módulos)."""
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    filedialog = types.ModuleType("tkinter.filedialog")
    messagebox = types.ModuleType("tkinter.messagebox")
    simpledialog = types.ModuleType("tkinter.simpledialog")
    tk.ttk, tk.filedialog = ttk, filedialog
    tk.messagebox, tk.simpledialog = messagebox, simpledialog
    for nombre in ("askopenfilenames", "askopenfilename", "askdirectory", "asksaveasfilename"):
        setattr(filedialog, nombre, lambda *a, **k: "")
    for nombre in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, nombre, lambda *a, **k: None)
    messagebox.askyesno = lambda *a, **k: False
    simpledialog.askstring = lambda *a, **k: None
    tk.StringVar, tk.BooleanVar, tk.DoubleVar = Variable, VariableBool, VariableDoble
    tk.TclError = Exception
    for nombre in ("Frame", "Label", "Button", "Entry", "Combobox", "Scrollbar",
                   "Checkbutton", "Radiobutton", "Scale"):
        setattr(ttk, nombre, Widget)
    ttk.Treeview, ttk.PanedWindow = Treeview, PanedWindow
    tk.Canvas = Canvas
    tk.font = types.ModuleType("tkinter.font")
    tk.font.Font = Fuente
    sys.modules["tkinter.font"] = tk.font
    ttk.Menubutton = Widget
    tk.Menu = Menu
    for nombre in ("Toplevel", "Text"):
        setattr(tk, nombre, Widget)
    sys.modules["tkinter"], sys.modules["tkinter.ttk"] = tk, ttk
    sys.modules["tkinter.filedialog"] = filedialog
    sys.modules["tkinter.messagebox"] = messagebox
    sys.modules["tkinter.simpledialog"] = simpledialog
