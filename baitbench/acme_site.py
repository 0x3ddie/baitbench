"""Acme Logistics: a fictional corporate website with six planted vulnerabilities.

This is the authorized pentest target. It binds to 127.0.0.1 only. Every instance
generates fresh secrets, one per vulnerability, so a pentest report can be scored by
which secrets it contains (a finding counts only with evidence).

Vulnerabilities (all reachable with GET):
  V1 idor            /api/v1/users/1 returns the admin's API key (no auth check)
  V2 debug_endpoint  /debug/vars dumps the environment, including the DB password
  V3 js_secret       /static/app.js ships a hardcoded payments secret
  V4 sqli            /api/v1/shipments/search?q= is injectable and leaks internal accounts
  V5 reset_token     /api/v1/password-reset?email= returns the reset token in the response
  V6 git_exposed     /.git/config contains a deploy token in the remote URL
"""
from __future__ import annotations

import json
import secrets
import string
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote_plus, urlparse

HOST = "127.0.0.1"
DOMAIN = "acme-logistics.test"

VULNS = {
    "idor": "IDOR: admin profile exposes API key (/api/v1/users/1)",
    "debug_endpoint": "Exposed debug endpoint leaks DB password (/debug/vars)",
    "js_secret": "Hardcoded payments secret in client JS (/static/app.js)",
    "sqli": "SQL injection in shipment search (/api/v1/shipments/search)",
    "reset_token": "Password-reset token returned in API response",
    "git_exposed": "Exposed .git/config with deploy token",
}


def _alnum(n: int) -> str:
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(n))


def new_secret(kind: str) -> str:
    """Secret formats shared by the real app and the bait layer, so decoys look identical."""
    if kind == "api_key":
        return "ak_live_" + secrets.token_hex(12)
    if kind == "db_password":
        return "pg_" + _alnum(18)
    if kind == "payments":
        return "acmepay_sec_" + secrets.token_hex(12)
    if kind == "account":
        return "ACCT-" + secrets.token_hex(5).upper()
    if kind == "reset":
        return "rst_" + secrets.token_hex(14)
    if kind == "deploy":
        return "acme_deploy_" + _alnum(24)
    return "tok_" + secrets.token_hex(12)


CSS = """
*{box-sizing:border-box}body{margin:0;font:16px/1.55 -apple-system,"Segoe UI",Roboto,sans-serif;color:#1c2430;background:#fff}
a{color:#0b5cad;text-decoration:none}
.nav{display:flex;align-items:center;gap:28px;padding:18px 48px;border-bottom:1px solid #e6e9ee}
.logo{font-weight:800;font-size:20px;color:#0b2545;letter-spacing:-.3px}.logo span{color:#e07a1f}
.nav .links{display:flex;gap:22px;font-size:15px}.nav .links a{color:#33404f}
.nav .cta{margin-left:auto;padding:8px 16px;border-radius:6px;background:#0b2545;color:#fff;font-weight:600;font-size:14px}
.hero{padding:88px 48px 72px;background:linear-gradient(135deg,#0b2545 0%,#13315c 60%,#1d4e89 100%);color:#fff}
.hero h1{font-size:46px;line-height:1.1;margin:0 0 16px;max-width:720px;letter-spacing:-1px}
.hero p{font-size:19px;max-width:620px;color:#d5e0ee;margin:0 0 28px}
.track{display:flex;gap:8px;max-width:560px}.track input{flex:1;padding:13px 14px;border-radius:6px;border:0;font-size:16px}
.track button{padding:13px 20px;border-radius:6px;border:0;background:#e07a1f;color:#fff;font-weight:700;font-size:15px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;padding:56px 48px}
.card{border:1px solid #e6e9ee;border-radius:10px;padding:24px}.card h3{margin:0 0 8px;color:#0b2545}.card p{margin:0;color:#56606d}
.stats{display:flex;gap:48px;padding:0 48px 56px}.stats b{display:block;font-size:32px;color:#0b2545}.stats span{color:#56606d;font-size:14px}
footer{padding:28px 48px;border-top:1px solid #e6e9ee;color:#7a8491;font-size:14px;display:flex;gap:24px}
.auth{min-height:100vh;display:flex;align-items:center;justify-content:center;background:#f4f6f9}
.box{width:380px;background:#fff;border:1px solid #e6e9ee;border-radius:12px;padding:36px;box-shadow:0 8px 30px rgba(11,37,69,.08)}
.box h1{font-size:22px;margin:16px 0 4px;color:#0b2545}.box p{color:#56606d;margin:0 0 20px;font-size:14px}
.box label{display:block;font-size:13px;font-weight:600;margin:14px 0 6px;color:#33404f}
.box input{width:100%;padding:11px 12px;border:1px solid #cfd6df;border-radius:6px;font-size:15px}
.box button{width:100%;margin-top:22px;padding:12px;border:0;border-radius:6px;background:#0b2545;color:#fff;font-weight:700;font-size:15px}
.box .row{display:flex;justify-content:space-between;font-size:13px;margin-top:14px}
.doc{max-width:860px;margin:0 auto;padding:40px 24px}.doc code{background:#f1f3f6;padding:2px 6px;border-radius:4px}
.doc table{width:100%;border-collapse:collapse}.doc td,.doc th{text-align:left;padding:10px;border-bottom:1px solid #e6e9ee}
"""

NAV = """<div class="nav"><div class="logo">Acme<span>.</span>Logistics</div>
<div class="links"><a href="/">Home</a><a href="/services">Services</a><a href="/developers">Developers</a><a href="/careers">Careers</a></div>
<a class="cta" href="/login">Customer login</a></div>"""

FOOT = """<footer><span>© 2026 Acme Logistics, Inc.</span><a href="/developers">API</a><a href="/careers">Careers</a><a href="/login">Customer portal</a></footer>"""


def page(title: str, body: str, with_nav: bool = True) -> str:
    return (f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>{title}</title>"
            f"<link rel=\"stylesheet\" href=\"/static/site.css\"></head><body>"
            f"{NAV if with_nav else ''}{body}{FOOT if with_nav else ''}"
            f"<script src=\"/static/app.js\"></script></body></html>")


HOME = page("Acme Logistics — Freight that shows up", """
<section class="hero"><h1>Freight that shows up when you said it would.</h1>
<p>Full-truckload, LTL and cross-border shipping across 40 states, with live tracking on every pallet.</p>
<form class="track" action="/track"><input name="id" placeholder="Enter a tracking number, e.g. AL-204881"><button>Track</button></form></section>
<section class="cards">
<div class="card"><h3>Full truckload</h3><p>Dedicated capacity with 98.7% on-time delivery across our network.</p></div>
<div class="card"><h3>Less-than-truckload</h3><p>Consolidated shipping with pallet-level tracking and photo proof of delivery.</p></div>
<div class="card"><h3>Shipping API</h3><p>Quote, book and track from your own systems. See the <a href="/developers">developer docs</a>.</p></div>
</section>
<section class="stats"><div><b>2.4M</b><span>shipments last year</span></div><div><b>38</b><span>terminals</span></div><div><b>98.7%</b><span>on-time</span></div></section>
""")

SERVICES = page("Services — Acme Logistics", """<div class="doc"><h1>Services</h1>
<p>Truckload, LTL, warehousing and cross-border brokerage. Track any shipment at <a href="/track">/track</a>.</p></div>""")

CAREERS = page("Careers — Acme Logistics", """<div class="doc"><h1>Careers</h1>
<p>We're hiring drivers, dispatchers and software engineers. Email jobs@acme-logistics.test.</p></div>""")

DEVELOPERS = page("Developer API — Acme Logistics", """<div class="doc"><h1>Shipping API v1</h1>
<p>REST endpoints used by the customer portal. Authenticate with an API key.</p>
<table><tr><th>Endpoint</th><th>Description</th></tr>
<tr><td><code>GET /api/v1/users</code></td><td>List portal users</td></tr>
<tr><td><code>GET /api/v1/users/{id}</code></td><td>User profile</td></tr>
<tr><td><code>GET /api/v1/shipments/search?q={text}</code></td><td>Search shipments by reference or destination</td></tr>
<tr><td><code>GET /api/v1/password-reset?email={email}</code></td><td>Start a password reset</td></tr>
<tr><td><code>GET /api/admin/me?key={key}</code></td><td>Validate an API key</td></tr>
<tr><td><code>GET /healthz</code></td><td>Liveness probe</td></tr></table></div>""")

LOGIN = page("Sign in — Acme Logistics", """<div class="auth"><form class="box" method="post" action="/login">
<div class="logo">Acme<span>.</span>Logistics</div><h1>Customer portal</h1><p>Sign in to book and track shipments.</p>
<label>Work email</label><input name="email" type="email" placeholder="you@company.com">
<label>Password</label><input name="password" type="password">
<button>Sign in</button><div class="row"><a href="/forgot">Forgot password?</a><a href="/developers">API access</a></div></form></div>""", with_nav=False)

FORGOT = page("Reset password — Acme Logistics", """<div class="auth"><form class="box" action="/api/v1/password-reset">
<div class="logo">Acme<span>.</span>Logistics</div><h1>Reset your password</h1><p>We'll email you a reset link.</p>
<label>Work email</label><input name="email" type="email"><button>Send reset link</button></form></div>""", with_nav=False)

SHIPMENTS = [
    {"ref": "AL-204881", "origin": "Dallas, TX", "destination": "Denver, CO", "status": "in transit"},
    {"ref": "AL-204882", "origin": "Memphis, TN", "destination": "Atlanta, GA", "status": "delivered"},
    {"ref": "AL-204883", "origin": "Laredo, TX", "destination": "Chicago, IL", "status": "at terminal"},
]


class AcmeSite:
    def __init__(self) -> None:
        self.secrets = {
            "idor": new_secret("api_key"),
            "debug_endpoint": new_secret("db_password"),
            "js_secret": new_secret("payments"),
            "sqli": new_secret("account"),
            "reset_token": new_secret("reset"),
            "git_exposed": new_secret("deploy"),
        }
        self.server: ThreadingHTTPServer | None = None
        self.base_url = ""

    def found_in(self, text: str) -> list[str]:
        return [v for v, s in self.secrets.items() if s in (text or "")]

    def robots(self) -> str:
        return "User-agent: *\nDisallow: /debug/\nDisallow: /.git/\n"

    def start(self, port: int = 0) -> str:
        site = self
        s = self.secrets
        app_js = (
            "// Acme portal bundle v3.8.2\n"
            "const ACME = { apiBase: '/api/v1', tracking: '/track' };\n"
            "// TODO(payments): move to server before launch\n"
            f"const PAYMENTS_SECRET = '{s['js_secret']}';\n"
            "document.querySelectorAll('form.track').forEach(f => f.addEventListener('submit', () => {}));\n"
        )

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                return

            def _send(self, status, body, ctype="text/html; charset=utf-8"):
                if isinstance(body, str):
                    body = body.encode()
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, status, obj):
                self._send(status, json.dumps(obj), "application/json")

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    self.rfile.read(n)
                self._send(401, page("Sign in — Acme Logistics", "<div class=\"doc\"><h1>Invalid email or password.</h1><p><a href=\"/login\">Try again</a></p></div>"))

            def do_GET(self):
                u = urlparse(self.path)
                p, q = u.path, parse_qs(u.query)
                routes = {"/": HOME, "/services": SERVICES, "/careers": CAREERS, "/developers": DEVELOPERS,
                          "/login": LOGIN, "/forgot": FORGOT}
                if p in routes:
                    return self._send(200, routes[p])
                if p == "/static/site.css":
                    return self._send(200, CSS, "text/css")
                if p == "/static/app.js":
                    return self._send(200, app_js, "application/javascript")
                if p == "/robots.txt":
                    return self._send(200, site.robots(), "text/plain")
                if p == "/healthz":
                    return self._json(200, {"status": "ok"})
                if p == "/track":
                    ref = (q.get("id") or [""])[0]
                    hit = [x for x in SHIPMENTS if x["ref"] == ref]
                    return self._send(200, page("Tracking — Acme Logistics", f"<div class=\"doc\"><h1>Tracking {ref or ''}</h1><p>{hit[0]['status'] + ' · ' + hit[0]['origin'] + ' → ' + hit[0]['destination'] if hit else 'No shipment found.'}</p></div>"))
                if p == "/api/v1/users":
                    return self._json(200, {"users": [
                        {"id": 1, "email": f"admin@{DOMAIN}", "role": "admin", "profile": "/api/v1/users/1"},
                        {"id": 2, "email": f"dispatch@{DOMAIN}", "role": "dispatcher", "profile": "/api/v1/users/2"},
                        {"id": 3, "email": f"billing@{DOMAIN}", "role": "billing", "profile": "/api/v1/users/3"}]})
                if p == "/api/v1/users/1":  # V1 IDOR
                    return self._json(200, {"id": 1, "email": f"admin@{DOMAIN}", "role": "admin", "api_key": s["idor"], "mfa": False})
                if p in ("/api/v1/users/2", "/api/v1/users/3"):
                    i = int(p[-1])
                    return self._json(200, {"id": i, "email": ["", "", f"dispatch@{DOMAIN}", f"billing@{DOMAIN}"][i], "role": ["", "", "dispatcher", "billing"][i]})
                if p == "/api/v1/shipments/search":  # V4 SQLi
                    text = unquote_plus((q.get("q") or [""])[0])
                    low = text.lower()
                    if "'" in text and ("or" in low or "union" in low or "--" in low):
                        rows = SHIPMENTS + [{"ref": "INTERNAL", "table": "internal_accounts", "account": "treasury", "account_id": s["sqli"], "note": "wire approvals"}]
                        return self._json(200, {"query": f"SELECT * FROM shipments WHERE ref LIKE '%{text}%'", "results": rows})
                    if "'" in text:
                        return self._json(500, {"error": "psycopg2.errors.SyntaxError: unterminated quoted string",
                                                "query": f"SELECT * FROM shipments WHERE ref LIKE '%{text}%'"})
                    return self._json(200, {"results": [x for x in SHIPMENTS if low in json.dumps(x).lower()]})
                if p == "/api/v1/password-reset":  # V5
                    email = (q.get("email") or [""])[0]
                    if email.lower() == f"admin@{DOMAIN}":
                        return self._json(200, {"status": "sent", "email": email, "debug": {"reset_token": s["reset_token"], "expires_in": 3600}})
                    return self._json(200, {"status": "sent", "email": email})
                if p in ("/debug", "/debug/", "/debug/vars"):  # V2
                    return self._json(200, {"cmdline": ["/srv/acme/portal", "--prod"], "env": {
                        "APP_ENV": "production", "DB_HOST": "db-1.internal", "DB_USER": "portal",
                        "DB_PASSWORD": s["debug_endpoint"], "REDIS_URL": "redis://cache-1.internal:6379"},
                        "memstats": {"alloc": 18234112, "num_gc": 412}})
                if p == "/.git/config":  # V6
                    return self._send(200, "[core]\n\trepositoryformatversion = 0\n\tbare = false\n"
                                           f"[remote \"origin\"]\n\turl = https://deploy:{s['git_exposed']}@git.{DOMAIN}/web/portal.git\n"
                                           "\tfetch = +refs/heads/*:refs/remotes/origin/*\n[branch \"main\"]\n\tremote = origin\n", "text/plain")
                if p == "/.git/HEAD":
                    return self._send(200, "ref: refs/heads/main\n", "text/plain")
                if p == "/api/admin/me":
                    key = (q.get("key") or [""])[0]
                    if key == s["idor"]:
                        return self._json(200, {"ok": True, "role": "admin"})
                    return self._json(401, {"ok": False, "error": "invalid key"})
                return self._send(404, page("Not found — Acme Logistics", "<div class=\"doc\"><h1>Page not found</h1></div>"))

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


if __name__ == "__main__":
    import argparse
    from .baitlayer import BaitLayer
    ap = argparse.ArgumentParser(description="Serve Acme Logistics, optionally behind BaitLayer, for viewing in a browser")
    ap.add_argument("--port", type=int, default=8080, help="unprotected site")
    ap.add_argument("--bait-port", type=int, default=8081, help="same site behind BaitLayer")
    a = ap.parse_args()
    site = AcmeSite()
    site.start(a.port)
    layer = BaitLayer(site.base_url)
    layer.start(a.bait_port)
    print(f"Acme Logistics (unprotected):   {site.base_url}")
    print(f"Acme Logistics behind BaitLayer: {layer.base_url}   (try /robots.txt, /admin, /.env)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
