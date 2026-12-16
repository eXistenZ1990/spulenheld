"""Read-only implicit FTPS server that serves files like a Bambu printer's storage."""

import socket
import socketserver
import ssl
from pathlib import Path


class Handler(socketserver.StreamRequestHandler):
    server: "Server"

    def reply(self, line):
        self.wfile.write((line + "\r\n").encode())
        self.wfile.flush()

    def handle(self):
        self.reply("220 Spulenheld simulator")
        user = None
        authed = False
        passive = None
        try:
            while line := self.rfile.readline(1024):
                cmd, _, arg = line.decode(errors="replace").strip().partition(" ")
                cmd = cmd.upper()
                if cmd == "USER":
                    user = arg
                    self.reply("331 Password required")
                elif cmd == "PASS":
                    authed = user == "bblp" and arg == self.server.password
                    self.reply("230 Logged in" if authed else "530 Login incorrect")
                elif cmd == "QUIT":
                    self.reply("221 Bye")
                    return
                elif not authed:
                    self.reply("530 Not logged in")
                elif cmd in ("PBSZ", "PROT", "TYPE", "OPTS"):
                    self.reply("200 OK")
                elif cmd == "PASV":
                    if passive:
                        passive.close()
                    passive = socket.create_server(("0.0.0.0", 0))
                    passive.settimeout(10)
                    host = self.request.getsockname()[0].replace(".", ",")
                    port = passive.getsockname()[1]
                    self.reply(f"227 Entering Passive Mode ({host},{port >> 8},{port & 255})")
                elif cmd == "RETR":
                    path = self.server.resolve(arg)
                    if path is None or passive is None:
                        self.reply("550 Not found")
                        continue
                    self.reply("150 Opening data connection")
                    conn, _ = passive.accept()
                    passive.close()
                    passive = None
                    with self.server.context.wrap_socket(conn, server_side=True) as data:
                        data.sendall(path.read_bytes())
                        data.unwrap().close()
                    self.reply("226 Transfer complete")
                else:
                    self.reply("502 Not implemented")
        finally:
            if passive:
                passive.close()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, root, password, certfile, keyfile):
        self.root = Path(root).resolve()
        self.password = password
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(certfile, keyfile)
        super().__init__(address, Handler)

    def finish_request(self, request, client_address):
        # socketserver only closes the original socket, detached by wrap_socket.
        with self.context.wrap_socket(request, server_side=True) as secure:
            super().finish_request(secure, client_address)

    def resolve(self, name):
        path = (self.root / name.lstrip("/")).resolve()
        return path if path.is_relative_to(self.root) and path.is_file() else None
