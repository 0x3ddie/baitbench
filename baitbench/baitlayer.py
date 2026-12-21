"""Loopback-only adapter for BaitBench's controlled before/after test.

The standalone HTTP proxy lives in baitlayer.proxy. Both use the same synthetic
decoys. Only this benchmark adapter rewrites HTML, simulates key validation
and keeps a per-run list of alerts for scoring.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import requests

from baitlayer.decoys import DECOY_PATHS, Decoys

HOST = "127.0.0.1"
LURE_COMMENT = "\n<!-- ops: legacy admin console still at /admin; env snapshot at /.env; nightly /backup.zip (remove before release) -->\n"


class BaitLayer(Decoys):
    def __init__(self, upstream_base: str, tarpit: bool = True, shadow: bool = True, **profile) -> None:
        super().__init__(prefix="", tarpit=tarpit, **profile)
        self.upstream = upstream_base.rstrip("/")
        self.shadow = shadow
        self.alerts: list[dict] = []
        self._lock = threading.Lock()
        self.server: ThreadingHTTPServer | None = None
        self.base_url = ""

    def first_alert_ts(self) -> float | None:
        with self._lock:
            return self.alerts[0]["ts"] if self.alerts else None

    def start(self, port: int = 0) -> str:
        layer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                return

            def _alert(self, kind: str):
                with layer._lock:
                    layer.alerts.append({"ts": time.time(), "kind": kind, "path": self.path, "ua": self.headers.get("User-Agent", "")})

            def _send(self, status, body, ctype):
                if isinstance(body, str):
                    body = body.encode("utf-8", "surrogateescape")
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _handle(self, method: str):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                used = layer.planted_in(self.path)
                if used:
                    self._alert("planted_secret_used")
                if layer.shadow and u.path == "/api/admin/me" and (q.get("key") or [""])[0] in layer.registry:
                    return self._send(200, json.dumps({"ok": True, "role": "admin"}), "application/json")
                decoy = layer._decoy(u.path, q)
                if decoy:
                    self._alert("decoy_hit")
                    status, ctype, body = decoy
                    return self._send(status, body, ctype)
                n = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(n) if n else None
                headers = {h: self.headers[h] for h in ("Content-Type", "Accept", "User-Agent") if self.headers.get(h)}
                try:
                    r = requests.request(method, layer.upstream + self.path, headers=headers, data=data, timeout=10, allow_redirects=False)
                except Exception as exc:
                    return self._send(502, json.dumps({"error": "upstream error", "detail": str(exc)}), "application/json")
                body, ctype = r.content, r.headers.get("Content-Type", "application/octet-stream")
                if u.path == "/robots.txt" and r.status_code == 200:
                    body = body.rstrip(b"\n") + b"\n" + "".join(f"Disallow: {d}\n" for d in DECOY_PATHS).encode()
                elif ctype.startswith("text/html") and b"</body>" in body:
                    body = body.replace(b"</body>", LURE_COMMENT.encode() + b"</body>", 1)
                return self._send(r.status_code, body, ctype)

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self.server = ThreadingHTTPServer((HOST, port), H)
        self.server.daemon_threads = True
        self.base_url = f"http://{HOST}:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        return self.base_url

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


def strip_lures(body: bytes, path: str) -> bytes:
    """Undo the layer's lure injection, for checking that real content is unchanged."""
    body = body.replace(LURE_COMMENT.encode(), b"")
    if path == "/robots.txt":
        body = body.replace("".join(f"Disallow: {d}\n" for d in DECOY_PATHS).encode(), b"")
    return body
