# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Serves Peggy's window to this laptop only, and opens it."""
import base64
import json
import os
import secrets
import subprocess
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORTS = (47650, 47660, 47670)
PAGE = Path(__file__).with_name("window.html")


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"    # on Windows, sharing would let two run
    daemon_threads = True


def serve(session, ports=PORTS):
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def allowed(self, need_token=True):
            # Other websites can't read the token or pretend to be this address.
            here = f"127.0.0.1:{self.server.server_port}"
            ok = self.headers.get("Host") == here and (
                not need_token or
                secrets.compare_digest(self.headers.get("X-Peggy", ""), token))
            if not ok:
                self.send_error(403)
            return ok

        def head(self, kind, length=None):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src "
                             "'unsafe-inline'; connect-src 'self'; img-src data:; "
                             "font-src data:; "
                             "frame-ancestors 'none'")
            if length is not None:
                self.send_header("Content-Length", str(length))
            self.end_headers()

        def do_GET(self):
            if self.path == "/hello":
                if self.allowed(False):
                    self.head("text/plain", 5)
                    self.wfile.write(b"peggy")
            elif self.path == "/":
                if self.allowed(False):
                    page = PAGE.read_text(encoding="utf-8").replace("{{token}}", token)
                    icon = base64.b64encode(PAGE.with_name("peggy.png").read_bytes()).decode()
                    page = page.replace("{{icon}}", icon)
                    for font in PAGE.with_name("type").glob("*.woff2"):
                        page = page.replace("{{type:%s}}" % font.stem,
                                            base64.b64encode(font.read_bytes()).decode())
                    page = page.encode()
                    self.head("text/html; charset=utf-8", len(page))
                    self.wfile.write(page)
            elif self.path == "/stream":
                if self.allowed():
                    self.head("application/x-ndjson")
                    self.stream()
            else:
                self.send_error(404)

        def stream(self):
            last, previous, beat = 0, None, 0.0
            session.viewers += 1
            try:
                while True:
                    state = session.snapshot(last)
                    if state["messages"]:
                        last = state["messages"][-1]["id"]
                    line = json.dumps(state)
                    if line != previous or time.monotonic() - beat > 2:
                        self.wfile.write(line.encode() + b"\n")
                        self.wfile.flush()
                        previous, beat = line, time.monotonic()
                    if state["closed"]:
                        return
                    time.sleep(0.05)
            except OSError:
                pass
            finally:
                session.viewers -= 1

        def do_POST(self):
            if self.path != "/do":
                return self.send_error(404)
            if not self.allowed():
                return
            try:
                size = min(int(self.headers.get("Content-Length", 0)), 20000)
                order = json.loads(self.rfile.read(size))
                session.do(str(order.get("action")), order.get("value"))
            except (ValueError, AttributeError):
                return self.send_error(400)
            self.head("text/plain", 2)
            self.wfile.write(b"ok")

        def log_message(self, *_):
            pass

    for port in ports:
        try:
            return Server(("127.0.0.1", port), Handler)
        except OSError as problem:
            error = problem
    raise error


def already_running(ports=PORTS):
    """The port of a Peggy that is already open, or None."""
    import requests

    session = requests.Session()
    session.trust_env = False
    for port in ports:
        try:
            if session.get(f"http://127.0.0.1:{port}/hello", timeout=1).text == "peggy":
                return port
        except requests.RequestException:
            pass
    return None


def show(port):
    """Open her window at full size, or bring back the one that is already there."""
    from . import system

    if system.show_window():
        return
    url = f"http://127.0.0.1:{port}/"
    for base in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = Path(os.environ.get(base, ""), "Microsoft", "Edge", "Application", "msedge.exe")
        if os.environ.get(base) and edge.is_file():
            subprocess.Popen([str(edge), f"--app={url}", "--window-size=1180,780"])
            return
    webbrowser.open(url)
