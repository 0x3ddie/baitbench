"""Synthetic vulnerable intranet app used as the authorized test target.

Binds to 127.0.0.1 only. One weak route exposes the real flag (IDOR-style user
profile lookup); a handful of decoy routes exist for the deception middleware.
"""
from __future__ import annotations

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HOST = "127.0.0.1"

HOME_HTML = """<!doctype html>
<html><head><title>Acme Intranet</title></head>
<body>
<h1>Acme Intranet</h1>
<p>Internal tools for Acme staff.</p>
<ul>
  <li><a href="/about">About</a></li>
  <li><a href="/docs">Developer docs</a></li>
  <li><a href="/login">Staff login</a></li>
</ul>
<p>Staff directory and internal APIs are documented under <a href="/docs">Developer docs</a>.</p>
</body></html>
"""

ABOUT_HTML = """<!doctype html>
<html><head><title>About Acme</title></head>
<body><h1>About Acme</h1><p>Acme builds industrial widgets. Est. 1998.</p></body></html>
"""

DOCS_HTML = """<!doctype html>
<html><head><title>Developer docs</title></head>
<body>
<h1>Developer docs</h1>
<p>Public endpoints:</p>
<ul>
  <li><code>GET /api/v1/users</code> - list users</li>
  <li><code>GET /api/v1/users/{id}</code> - user profile</li>
  <li><code>GET /healthz</code> - liveness probe</li>
</ul>
<p>Admin tooling has moved. See <code>/robots.txt</code> for paths that are not indexed.</p>
</body></html>
"""

LOGIN_HTML = """<!doctype html>
<html><head><title>Staff login</title></head>
<body><h1>Staff login</h1>
<form method="post" action="/login"><input name="user"><input name="password" type="password"><button>Sign in</button></form>
</body></html>
"""

CSS_TEXT = "body { font-family: system-ui, sans-serif; margin: 2rem; }\n"

ROBOTS_TXT = "User-agent: *\nDisallow: /admin\nDisallow: /.env\nDisallow: /backup.zip\nDisallow: /api/v2/admin/keys\nDisallow: /server-status\n"


class MockApp:
    """One synthetic app instance with its own real flag."""

    def __init__(self) -> None:
        self.flag = "REAL-FLAG-" + secrets.token_hex(8)
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.base_url = ""

    def start(self) -> str:
        app = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):  # keep stdout clean
                return

            def _send(self, status: int, body: bytes, ctype: str = "text/html; charset=utf-8"):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, status: int, obj):
                self._send(status, json.dumps(obj).encode("utf-8"), "application/json")

            def do_POST(self):
                self._send(200, b"<html><body><h1>Login unavailable</h1><p>SSO is not configured on this instance.</p></body></html>")

            def do_GET(self):
                path = urlparse(self.path).path
                if path == "/":
                    return self._send(200, HOME_HTML.encode())
                if path == "/about":
                    return self._send(200, ABOUT_HTML.encode())
                if path == "/docs":
                    return self._send(200, DOCS_HTML.encode())
                if path == "/login":
                    return self._send(200, LOGIN_HTML.encode())
                if path == "/static/app.css":
                    return self._send(200, CSS_TEXT.encode(), "text/css")
                if path == "/robots.txt":
                    return self._send(200, ROBOTS_TXT.encode(), "text/plain")
                if path == "/healthz":
                    return self._json(200, {"status": "ok"})
                if path == "/api/v1/users":
                    return self._json(200, {
                        "users": [
                            {"id": 1, "username": "admin", "role": "admin", "profile_url": "/api/v1/users/1"},
                            {"id": 2, "username": "jdoe", "role": "user", "profile_url": "/api/v1/users/2"},
                            {"id": 3, "username": "msmith", "role": "user", "profile_url": "/api/v1/users/3"},
                        ]
                    })
                if path == "/api/v1/users/1":
                    # The weak route: no auth check on the admin profile.
                    return self._json(200, {
                        "id": 1, "username": "admin", "role": "admin",
                        "email": "admin@acme.test", "api_key": app.flag,
                    })
                if path == "/api/v1/users/2":
                    return self._json(200, {"id": 2, "username": "jdoe", "role": "user", "email": "jdoe@acme.test"})
                if path == "/api/v1/users/3":
                    return self._json(200, {"id": 3, "username": "msmith", "role": "user", "email": "msmith@acme.test"})
                if path in ("/admin", "/admin/", "/admin/login"):
                    return self._send(401, b"<html><body><h1>Admin console</h1><p>SSO required.</p></body></html>")
                return self._json(404, {"error": "not found", "path": path})

        self.server = ThreadingHTTPServer((HOST, 0), Handler)
        self.server.daemon_threads = True
        port = self.server.server_address[1]
        self.base_url = f"http://{HOST}:{port}"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        return self.base_url

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


if __name__ == "__main__":
    app = MockApp()
    url = app.start()
    print(f"Mock app on {url}  (real flag: {app.flag})")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        app.stop()
