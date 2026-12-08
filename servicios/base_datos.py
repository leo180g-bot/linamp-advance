"""Base de datos SQLite de la biblioteca (un archivo local, sin servidor)."""
import os
import sqlite3
from contextlib import closing

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pistas (
    ruta TEXT PRIMARY KEY,
    titulo TEXT, artista TEXT, album TEXT, genero TEXT,
    duracion REAL, mtime REAL, agregado REAL,
    leidas INTEGER DEFAULT 0,
    pista INTEGER DEFAULT 0, anio INTEGER DEFAULT 0,
    bitrate INTEGER DEFAULT 0, frecuencia INTEGER DEFAULT 0,
    canales INTEGER DEFAULT 0, tamano INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pistas_agregado ON pistas(agregado);
"""
COLUMNAS_CATEGORIA = ("artista", "album", "genero")
COLUMNAS_TEXTO = ("titulo", "artista", "album", "genero")
COLUMNAS_NUMERICAS_VACIAS_AL_FINAL = ("pista", "anio")
LIMITE_RECIENTES = 100
COLUMNAS_SELECT = ("ruta, titulo, artista, album, genero, duracion, agregado, pista, anio, "
                   "bitrate, frecuencia, canales, tamano")
SIN_DATO = "\x00"  # filtro: «sin artista» / «sin álbum» / «sin género»
DESEMPATE = ("(artista IS NULL OR artista = ''), artista COLLATE NOCASE, "
             "(album IS NULL OR album = ''), album COLLATE NOCASE, "
             "(pista IS NULL OR pista = 0), pista, titulo COLLATE NOCASE")


def _escapar(texto):
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _clausula_orden(orden, ascendente=True):
    """ORDER BY para una columna visible (siempre con valores vacíos al final)."""
    sentido = "ASC" if ascendente else "DESC"
    if orden in COLUMNAS_TEXTO:
        principal = "(%s IS NULL OR %s = ''), %s COLLATE NOCASE %s, " % (orden, orden, orden, sentido)
    elif orden in COLUMNAS_NUMERICAS_VACIAS_AL_FINAL:
        principal = "(%s IS NULL OR %s = 0), %s %s, " % (orden, orden, orden, sentido)
    elif orden == "duracion":
        principal = "duracion %s, " % sentido
    else:
        principal = ""
    return " ORDER BY " + principal + DESEMPATE


class BaseDatos:
    def __init__(self, ruta):
        self.ruta = ruta
        directorio = os.path.dirname(ruta)
        if directorio:
            os.makedirs(directorio, exist_ok=True)
        with closing(self._conectar()) as con:
            con.executescript(ESQUEMA)
        self._migrar()

    def _migrar(self):
        """Bases de versiones anteriores: añade columnas nuevas y relee las pistas una vez."""
        with closing(self._conectar()) as con:
            columnas = [f["name"] for f in con.execute("PRAGMA table_info(pistas)")]
            faltan = [(n, d) for n, d in (("leidas", "INTEGER DEFAULT 0"),
                                          ("pista", "INTEGER DEFAULT 0"),
                                          ("anio", "INTEGER DEFAULT 0"),
                                          ("bitrate", "INTEGER DEFAULT 0"),
                                          ("frecuencia", "INTEGER DEFAULT 0"),
                                          ("canales", "INTEGER DEFAULT 0"),
                                          ("tamano", "INTEGER DEFAULT 0")) if n not in columnas]
            if faltan:
                with con:
                    for nombre, definicion in faltan:
                        con.execute("ALTER TABLE pistas ADD COLUMN %s %s" % (nombre, definicion))
                    con.execute("UPDATE pistas SET leidas = 0")

    def marcar_para_relectura(self):
        with closing(self._conectar()) as con:
            with con:
                con.execute("UPDATE pistas SET leidas = 0")

    def _conectar(self):
        con = sqlite3.connect(self.ruta, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def contar(self):
        with closing(self._conectar()) as con:
            return con.execute("SELECT COUNT(*) FROM pistas").fetchone()[0]

    def mtimes_conocidos(self):
        with closing(self._conectar()) as con:
            return {f["ruta"]: (f["mtime"], bool(f["leidas"]))
                    for f in con.execute("SELECT ruta, mtime, leidas FROM pistas")}

    def guardar_pistas(self, pistas):
        """Inserta las nuevas y actualiza las existentes (conserva 'agregado')."""
        pistas = [dict(p, pista=p.get("pista", 0), anio=p.get("anio", 0), bitrate=p.get("bitrate", 0),
                       frecuencia=p.get("frecuencia", 0), canales=p.get("canales", 0),
                       tamano=p.get("tamano", 0)) for p in pistas]
        with closing(self._conectar()) as con:
            with con:
                con.executemany(
                    "INSERT OR IGNORE INTO pistas "
                    "(ruta, titulo, artista, album, genero, duracion, mtime, agregado, "
                    "leidas, pista, anio, bitrate, frecuencia, canales, tamano) "
                    "VALUES (:ruta, :titulo, :artista, :album, :genero, "
                    ":duracion, :mtime, :agregado, :leidas, :pista, :anio, "
                    ":bitrate, :frecuencia, :canales, :tamano)", pistas)
                con.executemany(
                    "UPDATE pistas SET titulo=:titulo, artista=:artista, "
                    "album=:album, genero=:genero, duracion=:duracion, "
                    "mtime=:mtime, leidas=:leidas, pista=:pista, anio=:anio, "
                    "bitrate=:bitrate, frecuencia=:frecuencia, canales=:canales, tamano=:tamano "
                    "WHERE ruta=:ruta", pistas)

    def actualizar_pista(self, ruta, datos):
        if not ruta or not isinstance(datos, dict):
            return
        campos = ["titulo", "artista", "album", "genero", "anio", "pista", "duracion"]
        sets = []
        vals = []
        for c in campos:
            if c in datos:
                sets.append(f"{c} = ?")
                vals.append(datos.get(c))
        if not sets:
            return
        vals.append(ruta)
        with closing(self._conectar()) as con:
            with con:
                con.execute("UPDATE pistas SET %s WHERE ruta = ?" % ", ".join(sets), vals)

    def eliminar(self, rutas):
        with closing(self._conectar()) as con:
            with con:
                con.executemany("DELETE FROM pistas WHERE ruta=?",
                                [(r,) for r in rutas])

    def valores_distintos(self, columna):
        if columna not in COLUMNAS_CATEGORIA:
            raise ValueError("Columna no permitida: %s" % columna)
        with closing(self._conectar()) as con:
            filas = con.execute(
                "SELECT DISTINCT %s AS v FROM pistas WHERE %s != '' "
                "ORDER BY v COLLATE NOCASE" % (columna, columna))
            return [f["v"] for f in filas]

    def carpetas(self):
        """Carpetas que contienen pistas, ordenadas sin distinguir mayúsculas."""
        with closing(self._conectar()) as con:
            rutas = [f[0] for f in con.execute("SELECT ruta FROM pistas")]
        return sorted({os.path.dirname(r) for r in rutas}, key=lambda s: s.lower())

    def _condicion_filtros(self, filtros, texto=""):
        condiciones, parametros = [], []
        for columna, valor in (filtros or {}).items():
            if columna not in COLUMNAS_CATEGORIA or not valor:
                continue
            if valor == SIN_DATO:
                condiciones.append("(%s IS NULL OR %s = '')" % (columna, columna))
            else:
                condiciones.append("%s = ?" % columna)
                parametros.append(valor)
        if texto:
            patron = "%" + _escapar(texto) + "%"
            condiciones.append("(titulo LIKE ? ESCAPE '\\' OR artista LIKE ? ESCAPE '\\' "
                               "OR album LIKE ? ESCAPE '\\')")
            parametros.extend([patron] * 3)
        return condiciones, parametros

    def resumen_artistas(self, columna="artista", filtros=None, texto=""):
        """[(valor, álbumes, pistas)] de una columna (artista o género), con los filtros dados."""
        if columna not in COLUMNAS_CATEGORIA:
            raise ValueError("Columna no permitida: %s" % columna)
        condiciones, parametros = self._condicion_filtros(filtros, texto)
        donde = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""
        sql = ("SELECT %s AS v, COUNT(DISTINCT album) AS albumes, COUNT(*) AS pistas FROM pistas%s "
               "GROUP BY v ORDER BY (v IS NULL OR v = ''), v COLLATE NOCASE" % (columna, donde))
        with closing(self._conectar()) as con:
            return [(f["v"] or SIN_DATO, f["albumes"], f["pistas"]) for f in con.execute(sql, parametros)]

    def resumen_albumes(self, filtros=None, texto=""):
        """[(álbum, año, pistas)] con los filtros dados (por ejemplo, de un artista)."""
        condiciones, parametros = self._condicion_filtros(filtros, texto)
        donde = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""
        sql = ("SELECT album AS v, MIN(NULLIF(anio, 0)) AS anio, COUNT(*) AS pistas FROM pistas%s "
               "GROUP BY v ORDER BY (v IS NULL OR v = ''), v COLLATE NOCASE" % donde)
        with closing(self._conectar()) as con:
            return [(f["v"] or SIN_DATO, f["anio"] or 0, f["pistas"]) for f in con.execute(sql, parametros)]

    def generar_lista(self, genero="", artista="", album="", anio="", ruta_contiene="", texto="", limite=20, aleatorio=True):
        # Genera una lista de pistas según criterios (para generador automático).
        where = []
        params = []
        def add_like(col, val):
            v = (val or "").strip()
            if v:
                where.append(f"{col} LIKE ? ESCAPE '\\'")
                params.append("%" + _escapar(v) + "%")
        add_like("genero", genero)
        add_like("artista", artista)
        add_like("album", album)
        add_like("ruta", ruta_contiene)
        if str(anio or "").strip():
            a = str(anio).strip()
            # soporta 1990 o 1990-1999
            if "-" in a:
                p1, p2 = a.split("-", 1)
                try:
                    y1 = int(p1.strip()); y2 = int(p2.strip())
                    where.append("anio >= ? AND anio <= ?")
                    params.extend([min(y1,y2), max(y1,y2)])
                except Exception:
                    pass
            else:
                try:
                    where.append("anio = ?")
                    params.append(int(a))
                except Exception:
                    pass
        t = (texto or "").strip()
        if t:
            like = "%" + _escapar(t) + "%"
            where.append("(titulo LIKE ? ESCAPE '\\' OR artista LIKE ? ESCAPE '\\' OR album LIKE ? ESCAPE '\\' OR genero LIKE ? ESCAPE '\\' OR ruta LIKE ? ESCAPE '\\')")
            params.extend([like, like, like, like, like])
        sql = "SELECT " + COLUMNAS_SELECT + " FROM pistas"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY RANDOM()" if aleatorio else " ORDER BY artista COLLATE NOCASE, album COLLATE NOCASE, pista, titulo COLLATE NOCASE"
        try:
            lim = max(1, min(500, int(limite)))
        except Exception:
            lim = 20
        sql += " LIMIT ?"
        params.append(lim)
        with closing(self._conectar()) as con:
            con.row_factory = sqlite3.Row
            return [dict(f) for f in con.execute(sql, params).fetchall()]

    def buscar_duplicados(self, limite=20000):
        # Devuelve grupos de posibles duplicados: [{criterio, pistas:[...]}, ...]
        with closing(self._conectar()) as con:
            filas = [dict(r) for r in con.execute(
                "SELECT ruta, titulo, artista, album, duracion, tamano FROM pistas "
                "ORDER BY artista COLLATE NOCASE, titulo COLLATE NOCASE, duracion")]
        grupos = []

        # Mismo artista + título + duración similar (tolerancia de 2 s).
        # Nota: "misma ruta" no puede ocurrir porque 'ruta' es PRIMARY KEY.
        def norm(s):
            return " ".join((s or "").lower().split())

        por_clave = {}
        for p in filas:
            a = norm(p.get("artista"))
            t = norm(p.get("titulo"))
            if not t:
                continue
            d = int(round(float(p.get("duracion") or 0)))
            # bucket por 2 segundos para tolerancia
            clave = (a, t, d // 2)
            por_clave.setdefault(clave, []).append(p)

        vistos = set()
        for (_a, _t, _d), items in por_clave.items():
            if len(items) < 2:
                continue
            # dedupe por ruta (identificador real de la tabla)
            uniq = []
            seen = set()
            for it in items:
                ruta = it.get("ruta")
                if ruta in seen:
                    continue
                seen.add(ruta)
                uniq.append(it)
            if len(uniq) < 2:
                continue
            # separar si duraciones difieren mucho
            uniq.sort(key=lambda x: float(x.get("duracion") or 0))
            cluster = [uniq[0]]
            for it in uniq[1:]:
                if abs(float(it.get("duracion") or 0) - float(cluster[-1].get("duracion") or 0)) <= 2.0:
                    cluster.append(it)
                else:
                    if len(cluster) > 1:
                        key = tuple(sorted(x["ruta"] for x in cluster))
                        if key not in vistos:
                            vistos.add(key)
                            grupos.append({"criterio": "Mismo artista/título/duración", "pistas": list(cluster)})
                    cluster = [it]
            if len(cluster) > 1:
                key = tuple(sorted(x["ruta"] for x in cluster))
                if key not in vistos:
                    vistos.add(key)
                    grupos.append({"criterio": "Mismo artista/título/duración", "pistas": list(cluster)})
        # limitar
        return grupos[:limite]

    def consultar_inteligente(self, filtro=None, limite=5000):
        f = filtro or {}
        condiciones, parametros = [], []
        mapa = {
            "texto": ("(titulo LIKE ? ESCAPE '\\' OR artista LIKE ? ESCAPE '\\' OR album LIKE ? ESCAPE '\\')", lambda v: ["%" + _escapar(v) + "%"] * 3),
            "artista": ("artista LIKE ? ESCAPE '\\'", lambda v: ["%" + _escapar(v) + "%"]),
            "album": ("album LIKE ? ESCAPE '\\'", lambda v: ["%" + _escapar(v) + "%"]),
            "genero": ("genero LIKE ? ESCAPE '\\'", lambda v: ["%" + _escapar(v) + "%"]),
        }
        for clave, (sql, fn) in mapa.items():
            val = str(f.get(clave) or "").strip()
            if val:
                condiciones.append(sql)
                parametros.extend(fn(val))
        anio = str(f.get("anio") or "").strip()
        if anio.isdigit():
            condiciones.append("anio = ?")
            parametros.append(int(anio))
        donde = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""
        sql = "SELECT %s FROM pistas%s ORDER BY artista COLLATE NOCASE, album COLLATE NOCASE, pista, titulo COLLATE NOCASE" % (COLUMNAS_SELECT, donde)
        if limite:
            sql += " LIMIT %d" % int(limite)
        with closing(self._conectar()) as con:
            return [dict(r) for r in con.execute(sql, parametros)]

    def consultar(self, texto="", vista="todo", valor=None, limite=None,
                  orden=None, ascendente=True, carpeta=None, recursivo=True, filtros=None):
        """Devuelve pistas como diccionarios.

        vista: todo | recientes | artista | album | genero (con 'valor'). 'carpeta'
        limita a una carpeta (con sus subcarpetas si 'recursivo').
        orden: columna visible por la que ordenar (titulo, artista, album, genero,
        pista, anio, duracion) o None para el orden natural.
        """
        condiciones, parametros = [], []
        if vista in COLUMNAS_CATEGORIA and valor:
            condiciones.append("%s = ?" % vista)
            parametros.append(valor)
        extra, extra_parametros = self._condicion_filtros(filtros)
        condiciones.extend(extra)
        parametros.extend(extra_parametros)
        if carpeta:
            prefijo = carpeta.rstrip("/") + "/"
            condiciones.append("substr(ruta, 1, ?) = ?")
            parametros.extend([len(prefijo), prefijo])
            if not recursivo:  # sin más "/" después de la carpeta = archivo directo
                condiciones.append("instr(substr(ruta, ?), '/') = 0")
                parametros.append(len(prefijo) + 1)
        if texto:
            patron = "%" + _escapar(texto) + "%"
            condiciones.append(
                "(titulo LIKE ? ESCAPE '\\' OR artista LIKE ? ESCAPE '\\' "
                "OR album LIKE ? ESCAPE '\\')")
            parametros.extend([patron] * 3)
        donde = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""

        if vista == "recientes":
            # Se toman las 100 más recientes y, si se pidió, SE ORDENAN esas.
            sql = ("SELECT %s FROM pistas%s ORDER BY agregado DESC, "
                   "titulo COLLATE NOCASE LIMIT %d" % (COLUMNAS_SELECT, donde, LIMITE_RECIENTES))
            if orden:
                sql = "SELECT * FROM (%s)%s" % (sql, _clausula_orden(orden, ascendente))
        else:
            sql = "SELECT %s FROM pistas%s%s" % (COLUMNAS_SELECT, donde,
                                                _clausula_orden(orden, ascendente))
            if limite:
                sql += " LIMIT %d" % int(limite)
        with closing(self._conectar()) as con:
            return [dict(f) for f in con.execute(sql, parametros)]
