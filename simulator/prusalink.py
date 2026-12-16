"""Fake PrusaLink printer for tests and the demo.

Serves the read-only subset Spulenheld uses: /api/version, /api/v1/info,
/api/v1/status, /api/v1/job and /api/v1/files/<path>. Logins: HTTP Digest
with user "maker" and password "demo-only" (no qop, like the Buddy
firmware), or the header X-Api-Key "demo-key". The test access is public
and meant for the demo only.

    python prusalink.py serve [port]          # default 8080
    python prusalink.py print <grams>         # start a print
    python prusalink.py progress <percent>
    python prusalink.py finish | stop | error | vanish | idle
"""

import hashlib
import json
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

USER, PASSWORD, API_KEY = "maker", "demo-only", "demo-key"
REALM = "Printer API"
STATE_FILE = Path("/tmp/prusalink-state.json")


def idle() -> dict:
    return {"state": "IDLE", "job": None, "files": {}}


def md5(text: str) -> str:
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def fields(header: str) -> dict:
    result = {}
    for part in header.removeprefix("Digest ").split(","):
        key, _, value = part.strip().partition("=")
        result[key] = value.strip('"')
    return result


class Printer:
    """Printer state; the demo keeps it in a file shared with the CLI."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.memory = idle()
        self.nonces: set[str] = set()
        self.lock = threading.Lock()
        self.requests: list[str] = []

    def load(self) -> dict:
        if self.path and self.path.exists():
            return json.loads(self.path.read_text())
        return self.memory

    def save(self, state: dict) -> None:
        if self.path:
            self.path.write_text(json.dumps(state))
        else:
            self.memory = state

    def allowed(self, headers) -> bool:
        if headers.get("X-Api-Key") == API_KEY:
            return True
        given = fields(headers.get("Authorization", ""))
        if given.get("username") != USER or given.get("nonce") not in self.nonces:
            return False
        ha1 = md5(f"{USER}:{REALM}:{PASSWORD}")
        ha2 = md5(f"GET:{given.get('uri', '')}")
        return secrets.compare_digest(
            given.get("response", ""), md5(f"{ha1}:{given['nonce']}:{ha2}")
        )

    def challenge(self) -> str:
        nonce = secrets.token_hex(8)
        with self.lock:
            self.nonces.add(nonce)
        return f'Digest realm="{REALM}", nonce="{nonce}"'

    def answer(self, path: str) -> tuple[int, dict | None]:
        state = self.load()
        job = state["job"]
        if path == "/api/version":
            return 200, {"api": "2.0.0", "printer": "MK4S", "firmware": "6.2.0"}
        if path == "/api/v1/info":
            return 200, {"name": "Demo MK4S", "serial": "DEMO-MK4S", "mmu": False}
        if path == "/api/v1/status":
            status: dict = {
                "printer": {
                    "state": state["state"],
                    "temp_nozzle": 215.0 if job else 25.0,
                    "temp_bed": 60.0 if job else 24.0,
                }
            }
            if job:
                status["job"] = {"id": job["id"], "progress": job["progress"]}
            return 200, status
        if path == "/api/v1/job":
            if not job:
                return 204, None
            file = job["file"]
            return 200, {
                "id": job["id"],
                "state": state["state"],
                "progress": job["progress"],
                "file": {
                    "name": file.rsplit("/", 1)[1],
                    "display_name": job["name"],
                    "path": file.rsplit("/", 1)[0],
                },
            }
        if path.startswith("/api/v1/files/"):
            meta = state["files"].get(unquote(path.removeprefix("/api/v1/files")))
            if meta is None:
                return 404, {"title": "Not found"}
            return 200, {"type": "PRINT_FILE", "meta": meta}
        return 404, {"title": "Not found"}


def handler(printer: Printer):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            printer.requests.append(self.path)
            if not printer.allowed(self.headers):
                self.send_response(401)
                self.send_header("WWW-Authenticate", printer.challenge())
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code, body = printer.answer(self.path)
            data = json.dumps(body).encode() if body is not None else b""
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return Handler


def serve(printer: Printer, port: int = 0) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("0.0.0.0", port), handler(printer))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def start(state: dict, grams: float, number: int, name: str = "Benchy") -> dict:
    file = f"/usb/{name.upper()[:8]}.BGC"
    files = {
        **state["files"],
        file: {"filament used [g]": grams, "filament_type": "PLA"},
    }
    job = {"id": number, "progress": 0, "file": file, "name": f"{name}.bgcode"}
    return {"state": "PRINTING", "job": job, "files": files}


def command(state: dict, args: list[str]) -> dict:
    action = args[0]
    job = state["job"]
    if action == "print":
        number = (job["id"] if job else state.get("last", 0)) + 1
        return {**start(state, float(args[1]), number), "last": number}
    if action == "progress" and job:
        progress = max(0, min(100, int(args[1])))
        return {**state, "job": {**job, "progress": progress}}
    ended = {"finish": "FINISHED", "stop": "STOPPED", "error": "ERROR"}
    if action in ended and job:
        progress = 100 if action == "finish" else job["progress"]
        return {**state, "state": ended[action], "job": {**job, "progress": progress}}
    if action == "vanish":
        return {**state, "state": "IDLE", "job": None}
    if action == "idle":
        return {**idle(), "files": state["files"], "last": state.get("last", 0)}
    raise SystemExit(f"Unknown or impossible command: {' '.join(args)}")


if __name__ == "__main__":
    args = sys.argv[1:] or ["serve"]
    printer = Printer(STATE_FILE)
    if args[0] == "serve":
        if not STATE_FILE.exists():
            printer.save(idle())
        server = serve(printer, int(args[1]) if len(args) > 1 else 8080)
        threading.Event().wait()
    else:
        printer.save(command(printer.load(), args))
