"""Local-only JSON and static file server. No filesystem paths from requests."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from . import engine

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/plots.js": ("plots.js", "text/javascript"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
API = {"/api/" + fn.__name__: fn for fn in (engine.preview, engine.tune, engine.benchmark)}


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def send(self, value, status=200, mime="application/json"):
        if mime == "application/json":
            value = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(value)

    def local(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}"):
            return False
        return self.headers.get("Origin", "http://" + host) == "http://" + host

    def do_GET(self):
        if not self.local():
            return self.send({"error": "Local access only."}, 403)
        path = urlsplit(self.path).path
        if path == "/api/config":
            return self.send(engine.metadata())
        if path in ASSETS:
            name, mime = ASSETS[path]
            return self.send((STATIC / name).read_bytes(), mime=mime)
        self.send({"error": "Unknown path."}, 404)

    def do_POST(self):
        if not self.local():
            return self.send({"error": "Local access only."}, 403)
        if self.path not in API:
            return self.send({"error": "Unknown operation."}, 404)
        if self.headers.get_content_type() != "application/json":
            return self.send({"error": "Send JSON."}, 415)
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal() or len(size) > 4 or int(size) > engine.MAX_BYTES:
            return self.send({"error": "Send a preset up to 4 KiB."}, 413)
        try:
            raw = self.rfile.read(int(size))
            cfg = engine.parse(raw)
        except ValueError as error:
            return self.send({"error": str(error)}, 400)
        try:
            self.send(API[self.path](cfg))
        except (ArithmeticError, ValueError, RuntimeError):
            self.send({"error": "Computation failed. Check settings and retry."}, 500)


def serve(port):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Tracefold at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
