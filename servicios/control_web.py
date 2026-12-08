"""Control web local mínimo para Linamp advance (solo localhost)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from nucleo import registro_errores

log = registro_errores.obtener("control_web")

HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Linamp advance - Control web</title>
<style>
body{font-family:sans-serif;background:#111;color:#eee;margin:0;padding:20px}
.card{max-width:720px;margin:0 auto;background:#1b1b1b;border:1px solid #333;border-radius:10px;padding:18px}
h1{margin:0 0 8px;font-size:22px} .muted{color:#aaa}
.row{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
button{background:#2a2a2a;color:#eee;border:1px solid #444;border-radius:6px;padding:10px 14px;cursor:pointer}
button:hover{background:#333}
input[type=range]{width:220px}
#titulo{font-size:18px;font-weight:700;margin-top:10px}
#artista{color:#bbb;margin-top:4px}
small{color:#888}
</style>
</head>
<body>
<div class="card">
  <h1>Linamp advance</h1>
  <div class="muted">Control web local</div>
  <div id="titulo">Sin reproducción</div>
  <div id="artista"></div>
  <div class="muted" id="estado"></div>
  <div class="row">
    <button onclick="cmd('prev')">⏮ Anterior</button>
    <button onclick="cmd('playpause')">▶/⏸</button>
    <button onclick="cmd('stop')">⏹</button>
    <button onclick="cmd('next')">⏭ Siguiente</button>
  </div>
  <div class="row">
    <label>Volumen <input id="vol" type="range" min="0" max="100" value="80" oninput="vol(this.value)"></label>
    <span id="volv" class="muted"></span>
  </div>
  <small>Solo accesible localmente por defecto.</small>
</div>
<script>
async function cmd(c){ await fetch('/api/'+c, {method:'POST'}); await refrescar(); }
async function vol(v){ document.getElementById('volv').textContent=v+'%'; await fetch('/api/volume?value='+encodeURIComponent(v), {method:'POST'}); }
async function refrescar(){
 try{
  const r = await fetch('/api/status'); const s = await r.json();
  document.getElementById('titulo').textContent = s.titulo || 'Sin reproducción';
  document.getElementById('artista').textContent = [s.artista,s.album].filter(Boolean).join(' — ');
  document.getElementById('estado').textContent = (s.estado||'') + (s.tiempo ? ' · '+s.tiempo : '');
  if(typeof s.volumen === 'number'){ document.getElementById('vol').value=s.volumen; document.getElementById('volv').textContent=s.volumen+'%'; }
 }catch(e){}
}
refrescar(); setInterval(refrescar, 2000);
</script>
</body></html>"""


def _fmt(ms):
    try:
        ms = max(0, int(ms))
    except Exception:
        return "0:00"
    s = ms // 1000
    return f"{s//60}:{s%60:02d}"


class ControlWeb:
    def __init__(self, ctx, host="127.0.0.1", puerto=8765):
        self.ctx = ctx
        self.host = host
        self.puerto = int(puerto)
        self._server = None
        self._thread = None

    @property
    def url(self):
        return f"http://{self.host}:{self.puerto}/"

    def activo(self):
        return self._server is not None

    def iniciar(self):
        if self.activo():
            return
        ctx = self.ctx
        control = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send(self, code, body, content_type="text/plain; charset=utf-8"):
                data = body.encode("utf-8") if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def _json(self, obj, code=200):
                self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

            def _estado(self):
                pista = {}
                try:
                    pista = ctx.motor.pista_actual() if hasattr(ctx.motor, "pista_actual") else {}
                except Exception:
                    pista = {}
                pista = pista or {}
                try:
                    estado = ctx.motor.estado()
                except Exception:
                    estado = "detenido"
                try:
                    t = ctx.motor.tiempo_ms(); d = ctx.motor.duracion_ms()
                    tiempo = _fmt(t) + (" / " + _fmt(d) if d else "")
                except Exception:
                    tiempo = ""
                try:
                    volumen = int(ctx.config.obtener("volumen") or 0)
                except Exception:
                    volumen = 0
                return {
                    "estado": estado,
                    "titulo": pista.get("titulo") or "",
                    "artista": pista.get("artista") or "",
                    "album": pista.get("album") or "",
                    "ruta": pista.get("ruta") or "",
                    "tiempo": tiempo,
                    "volumen": volumen,
                }

            def do_GET(self):
                p = urlparse(self.path)
                if p.path == "/" or p.path == "/index.html":
                    return self._send(200, HTML, "text/html; charset=utf-8")
                if p.path == "/api/status":
                    return self._json(self._estado())
                return self._send(404, "No encontrado")

            def do_POST(self):
                p = urlparse(self.path)
                qs = parse_qs(p.query)
                try:
                    if p.path == "/api/playpause":
                        def _t():
                            if ctx.motor.estado() == "detenido":
                                ctx.bus.emitir("pedir_reproducir")
                            else:
                                ctx.motor.alternar_pausa()
                        ctx.raiz.after(0, _t)
                        return self._json({"ok": True})
                    if p.path == "/api/next":
                        ctx.raiz.after(0, lambda: ctx.bus.emitir("pedir_siguiente"))
                        return self._json({"ok": True})
                    if p.path == "/api/prev":
                        ctx.raiz.after(0, lambda: ctx.bus.emitir("pedir_anterior"))
                        return self._json({"ok": True})
                    if p.path == "/api/stop":
                        def _t():
                            try:
                                ctx.motor.detener()
                                ctx.bus.emitir("pista_detenida")
                            except Exception:
                                pass
                        ctx.raiz.after(0, _t)
                        return self._json({"ok": True})
                    if p.path == "/api/volume":
                        val = int((qs.get("value") or ["0"])[0])
                        val = max(0, min(100, val))
                        def _t(v=val):
                            try:
                                ctx.motor.volumen(v)
                                ctx.config.establecer("volumen", v)
                            except Exception:
                                pass
                        ctx.raiz.after(0, _t)
                        return self._json({"ok": True, "volumen": val})
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)}, 500)
                return self._send(404, "No encontrado")

        try:
            self._server = ThreadingHTTPServer((self.host, self.puerto), Handler)
        except Exception:
            log.exception("No se pudo iniciar control web en %s:%s", self.host, self.puerto)
            self._server = None
            raise
        self._thread = threading.Thread(target=self._server.serve_forever, name="control-web", daemon=True)
        self._thread.start()
        log.info("Control web iniciado en %s", self.url)

    def detener(self):
        srv = self._server
        self._server = None
        if not srv:
            return
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
        log.info("Control web detenido")
