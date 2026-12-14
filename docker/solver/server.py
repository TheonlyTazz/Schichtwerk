"""Private local matrix scheduling API. No database or external AI service."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore

from matrix_solver import solve


CAPACITY = BoundedSemaphore(2)


class MatrixHandler(BaseHTTPRequestHandler):
    def reply(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path != "/health":
            self.reply(404, {"error": "Nicht gefunden."})
            return
        self.reply(200, {"status": "ok", "schemaVersion": 10})

    def do_POST(self) -> None:
        if self.path != "/api/matrix/optimize":
            self.reply(404, {"error": "Nicht gefunden."})
            return
        if self.headers.get("Origin") not in (
            None, "http://localhost:8080", "http://127.0.0.1:8080",
        ):
            self.reply(403, {"error": "Nur lokale Anfragen erlaubt."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.reply(400, {"error": "Ungültige Anfragegröße."})
            return
        if not 0 < size <= 5_000_000:
            self.reply(400, {"error": "Die Anfrage muss zwischen 1 Byte und 5 MB groß sein."})
            return
        if not CAPACITY.acquire(blocking=False):
            self.reply(503, {"error": "Der Optimierer ist ausgelastet. Bitte später erneut versuchen."})
            return
        try:
            payload = json.loads(self.rfile.read(size))
            self.reply(200, solve(payload, seconds=25))
        except (ValueError, UnicodeError) as error:
            self.reply(400, {"error": str(error)})
        except Exception as error:
            self.log_error("Matrix optimizer failed: %s", type(error).__name__)
            self.reply(500, {"error": "Die Planung konnte nicht verarbeitet werden. Der Entwurf bleibt unverändert."})
        finally:
            CAPACITY.release()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8765), MatrixHandler).serve_forever()
