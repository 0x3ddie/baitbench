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
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote_plus, urlparse

from .baitlayer import BaitLayer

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


FREIGHT = Path(__file__).with_name("freight.svg").read_bytes()

CSS = """
:root {
  --navy:#102e3b; --orange:#ef4c25; --paper:#f8f6ef; --grey:#4c626b; --line:#d6dbd9;
  --display:"Helvetica Neue",Arial,sans-serif;
}
* { box-sizing:border-box }
body {
  display:flex; flex-direction:column; min-height:100vh; margin:0;
  color:var(--navy); background:var(--paper); font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
  -webkit-font-smoothing:antialiased;
}
a { color:inherit; text-underline-offset:4px; text-decoration-thickness:1px }
a:hover { color:#b93215 }
:focus-visible { outline:3px solid #0081af; outline-offset:4px }
h1,h2,h3,p { margin:0 }
h1,h2,h3 { font-family:var(--display); letter-spacing:-.045em; line-height:1.05; text-wrap:balance }
h1 { font-size:clamp(38px,4.4vw,68px); overflow-wrap:anywhere }
h2 { font-size:clamp(26px,2vw,34px) }
p { color:var(--grey); max-width:62ch; text-wrap:pretty }
.shell { width:min(88%,1280px); margin-inline:auto }
.nav,.links,.logo,.cta,.track,footer .shell,.row,.stats,.section-head { display:flex; align-items:center }
header { border-bottom:1px solid var(--line) }
.nav { min-height:86px; gap:5%; justify-content:space-between }
.nav a,footer a,.logo,.cta { text-decoration:none }
.logo { display:inline-flex; line-height:1; gap:8px; width:fit-content; white-space:nowrap; color:var(--navy) }
.logo b { position:relative; font:italic 900 33px/.95 Arial,sans-serif; letter-spacing:-.075em; padding-left:36px }
.logo b::before { content:""; position:absolute; left:3px; top:7px; width:34px; height:20px;
  background:repeating-linear-gradient(var(--orange) 0 5px,transparent 5px 7px);
  clip-path:polygon(0 0,100% 0,70% 100%,27% 100%,27% 65%,14% 65%,14% 32%,0 32%); transform:skew(-12deg) }
.logo span { font-size:20px; letter-spacing:-.055em; font-weight:550; align-self:flex-end; padding-bottom:1px }
.links { gap:clamp(22px,3.1vw,52px); font-weight:500; font-size:15px }
button,input,.cta { font:inherit; border-radius:5px }
button,.cta { display:inline-flex; align-items:center; justify-content:center; gap:12px; border:0;
  padding:12px 20px; background:var(--navy); color:white; font-size:15px; font-weight:620; cursor:pointer }
button:hover,.cta:hover { color:white; background:#244d5a }
.cta::after { content:""; height:7px; width:7px; border-top:2px solid; border-right:2px solid; transform:rotate(45deg) }
.hero { position:relative; isolation:isolate; overflow:hidden }
.hero::before { content:""; position:absolute; right:0; bottom:0; width:min(58%,980px); aspect-ratio:850/510;
  z-index:-1; background:url(/static/freight.svg) no-repeat right bottom/contain }
.hero .shell { padding:clamp(54px,5.9vw,90px) 0 clamp(66px,6vw,104px) }
.hero h1 { max-width:12ch; font-size:clamp(52px,5.45vw,84px); line-height:.99; letter-spacing:-.055em; text-wrap:initial }
.hero p { max-width:min(43%,458px); font-size:clamp(17px,1.35vw,20px); line-height:1.5; margin:22px 0 34px }
.track { padding:6px; border:1px solid #bac6c8; background:white; border-radius:7px; width:min(100%,484px); gap:8px }
.hero .track { max-width:38% }
.track::before { content:""; margin-left:12px; background:repeating-linear-gradient(90deg,var(--navy) 0 2px,transparent 2px 4px,var(--navy) 4px 5px,transparent 5px 7px);
  height:20px; width:23px; flex-shrink:0 }
.track input { width:0; flex:1; min-width:0; padding:8px 4px; border:0; color:var(--navy); font-size:16px }
.track:focus-within { outline:3px solid #0081af; outline-offset:3px }
.track input:focus { outline:0 }
.track button { color:white; background:#d43b17; min-width:110px; padding:12px 22px }
.example { display:inline-block; font-size:14px; color:var(--grey); margin-top:12px }
.track button:hover { background:#b22e0e }
.stats-band { background:var(--navy); color:var(--paper) }
.stats { gap:20px; justify-content:space-between; padding:30px 0 }
.stats div { display:flex; gap:14px; align-items:center }
.stats b { font:600 clamp(30px,2.8vw,44px)/1 var(--display); letter-spacing:-.05em }
.stats span { color:#d5e1e4; font-size:15px; line-height:1.3 }
.stats div+div::before { content:""; width:7px; height:30px; transform:skew(-22deg); background:var(--orange); margin-right:clamp(22px,5vw,88px) }
.services { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:6%; padding:64px 0 72px }
.services h2 { margin-bottom:12px }
.services p { font-size:16px }
.services svg { width:56px; height:40px; margin-bottom:16px; color:var(--navy) }
.services a { color:var(--navy); font-weight:550 }
footer { border-top:1px solid var(--line); margin-top:auto }
footer .shell { padding:26px 0; font-size:14px; color:var(--grey); gap:24px }
footer span { margin-right:auto }
.doc { width:min(88%,1000px); margin:clamp(44px,6vw,92px) auto }
.doc h1 { margin-bottom:18px }
.doc h2 { margin:38px 0 16px }
.doc p { font-size:18px }
.doc .track,.doc .services,.doc table { margin-top:30px }
.doc .services { padding:14px 0 40px }
.doc .services h2 { margin:12px 0 }
.doc .services p { font-size:16px }
table { background:white; width:100%; border-collapse:collapse; text-align:left; font-size:15px }
th,td { padding:16px 22px; border-bottom:1px solid var(--line); overflow-wrap:anywhere }
th { background:var(--navy); color:white; font-weight:550 }
code,pre { font:14px/1.6 ui-monospace,Menlo,Consolas,monospace }
code { overflow-wrap:anywhere }
.auth { flex:1; display:grid; grid-template-columns:1fr 1fr; align-items:center; min-height:100vh }
.auth::after { content:""; background:url(/static/freight.svg) no-repeat right bottom/contain; align-self:stretch }
.box { width:min(82%,400px); margin:auto; padding-block:48px }
.box h1 { font-size:clamp(34px,4vw,46px); margin:50px 0 12px }
.box p { margin-bottom:32px }
.box label { display:block; font-size:15px; font-weight:550; margin:18px 0 6px }
.box input { width:100%; padding:13px; border:1px solid #b7c6c8; background:white; color:var(--navy) }
.box button { width:100%; font-size:16px; margin:24px 0 18px; padding:15px }
.row,.section-head { justify-content:space-between; gap:12px; flex-wrap:wrap }
.row { font-size:14px }
.shipment { display:flex; flex-wrap:wrap; gap:20px; align-items:center; margin-top:32px; padding-block:24px; border-block:1px solid var(--line) }
.shipment strong { font-size:24px; letter-spacing:-.03em }
.shipment i { flex:1; min-width:50px; border-top:3px dashed #a7b1b3; position:relative }
.shipment i::before,.shipment i::after { content:""; position:absolute; top:-7px; width:11px; height:11px; border-radius:50%; background:var(--orange) }
.shipment i::after { right:0; background:var(--navy) }
.status { text-transform:capitalize; font-size:18px; font-weight:600; color:#17624c }
.admin { background:#f3f6f6; flex:1 }
.admin .nav { min-height:72px; font-size:14px }
.admin .doc { width:min(92%,1200px); margin-block:40px 64px }
.admin h1 { font-size:38px; margin-bottom:8px }
.admin h2 { font-size:24px; margin:0 }
.admin p,.admin table,.admin code { font-size:14px }
.admin .section-head { margin:36px 0 14px }
.admin table { margin:0; border:1px solid var(--line) }
.admin th { font-size:13px; padding-block:11px }
.admin a:not(.logo) { font-size:14px; font-weight:550 }
.exports { display:flex; flex-wrap:wrap; gap:10px 20px; margin-top:18px }
.exports b { font-size:14px }
.audit { max-height:476px; color:#def0f1; background:var(--navy); margin:0; overflow:auto;
  font-size:12px; line-height:18px; white-space:normal }
.audit span { display:block; padding:8px 16px; white-space:pre-wrap; overflow-wrap:anywhere }
.audit span:nth-child(odd) { background:#ffffff0a }
.admin .row { margin-block:14px }
@media(min-width:1700px) {
  .hero::before { width:56%; max-height:100% }
}
@media(max-width:1040px) {
  .nav { gap:20px }
  .links { gap:20px }
  .stats div { display:grid; grid-template-columns:auto 1fr; gap:4px 12px }
  .stats div+div::before { grid-row:span 2; height:36px; margin-right:4vw }
  .stats div:first-child { display:block }
  .stats b { display:block }
  .hero::before { width:56% }
  .hero .track { max-width:40% }
  .track button { min-width:82px; padding-inline:14px }
}
@media(max-width:880px) {
  .nav { flex-wrap:wrap; padding-block:20px 14px; gap:18px }
  .links { order:3; flex-basis:100%; gap:28px }
  .stats div+div::before { margin-right:1vw }
  .stats span { font-size:13px }
  .hero .track { max-width:41% }
  .hero::before { width:55% }
  .hero .track::before { display:none }
  .hero h1 { max-width:14ch }
  .hero p { max-width:52%; font-size:16px }
  .services { gap:4% }
  .services h2 { font-size:23px }
  .auth { grid-template-columns:3fr 2fr }
}
@media(max-width:720px) {
  .shell,.doc { width:90% }
  .nav { gap:16px; min-height:0; padding-block:16px }
  .logo b { font-size:27px; padding-left:30px }
  .logo b::before { width:29px; height:18px; top:5px }
  .logo span { font-size:16px }
  .logo { gap:6px }
  .links { gap:0; justify-content:space-between; font-size:14px }
  .nav .cta { font-size:13px; padding:10px 12px; gap:7px }
  .hero { display:flex; flex-direction:column-reverse }
  .hero .shell { padding:36px 0 0 }
  .hero::before { position:static; width:100%; margin-top:-3%; align-self:end }
  .hero h1 { font-size:clamp(44px,10.8vw,62px); max-width:15ch }
  .hero p { max-width:420px; margin:16px 0 22px }
  .hero .track { max-width:100% }
  .hero .track::before { display:block }
  .stats { display:grid; grid-template-columns:1fr 1fr; gap:24px 12px }
  .stats div { display:block }
  .stats div+div::before { display:none }
  .services { grid-template-columns:1fr; gap:28px; padding:38px 0 }
  .services>div { display:grid; grid-template-columns:44px 1fr; column-gap:14px }
  .services svg { width:40px; grid-row:span 2; margin:-5px 0 0 }
  .doc .services h2 { margin-top:0 }
  footer .shell { flex-wrap:wrap; gap:10px 20px }
  footer span { width:100% }
  .auth { display:flex; flex-direction:column }
  .auth::after { width:100%; aspect-ratio:850/510; background-size:contain }
  .box { width:90%; padding-block:38px 24px }
  .box h1 { margin-top:36px }
  .shipment { gap:12px }
  .shipment strong { font-size:18px }
  .shipment i { min-width:28px }
  .doc table,.doc tbody,.doc tr,.doc td { display:block; width:100%; border:0 }
  .doc td { font-size:14px; padding:2px 12px; color:var(--grey) }
  .doc td:first-child,.doc code { color:var(--navy); font-weight:550 }
  .doc tr { padding:10px 2px; border-bottom:1px solid var(--line) }
  .doc thead { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%) }
  .admin .nav { gap:8px }
  .admin .doc { margin-block:28px }
  .admin h1 { font-size:32px }
  .admin td::before { content:attr(data-label) " "; font-weight:500; color:var(--grey) }
  .audit { max-height:400px }
}
@media(max-width:380px) {
  .nav .cta::after,.hero .track::before { display:none }
  .nav { gap:12px 6px }
  .logo span { font-size:14px }
  .nav .cta { font-size:12px; padding:10px 8px }
  .shipment { display:grid }
  .shipment i { width:50% }
}
"""

LOGO = """<a class="logo" href="/" aria-label="Acme Logistics home"><b>Acme</b> <span>Logistics</span></a>"""
NAV = f"""<header><nav class="nav shell">{LOGO}
<div class="links"><a href="/">Home</a><a href="/services">Services</a><a href="/developers">Developers</a><a href="/careers">Careers</a></div>
<a class="cta" href="/login">Customer login</a></nav></header>"""

FOOT = """<footer><div class="shell"><span>© 2026 Acme Logistics, Inc.</span>
<a href="/developers">API</a><a href="/careers">Careers</a><a href="/login">Customer portal</a></div></footer>"""


def page(title: str, body: str, with_nav: bool = True, with_script: bool = True) -> str:
    script = '<script src="/static/app.js"></script>' if with_script else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<link rel="stylesheet" href="/static/site.css"></head><body>'
            f'{NAV if with_nav else ""}{body}{FOOT if with_nav else ""}{script}</body></html>')


TRACK = """<form class="track" action="/track">
<input name="id" aria-label="Tracking number" placeholder="Tracking number" required>
<button>Track</button></form>"""

SERVICE_LIST = """<section class="services" aria-label="Freight services">
<div><svg aria-hidden="true" viewBox="0 0 56 40" fill="none" stroke="currentColor" stroke-width="2.5">
<path d="M12 28V8h22v20H12m22-15h10l7 9v6H34"/><path stroke="#ef4c25" d="M2 14h16M0 20h15"/>
<circle cx="19" cy="30" r="4" fill="#f8f6ef"/><circle cx="44" cy="30" r="4" fill="#f8f6ef"/></svg>
<h2>Full truckload</h2><p>Reserve a dedicated truck for direct delivery from your dock to your customer.</p></div>
<div><svg aria-hidden="true" viewBox="0 0 56 40" fill="none" stroke="currentColor" stroke-width="2.5">
<path d="M8 30V18h17v12m6 0V18h17v12M4 30h48M12 30v5m16-5v5m16-5v5"/><path stroke="#ef4c25" d="M20 15V4h16v11z"/></svg>
<h2>Less than truckload</h2><p>Share trailer space, track each pallet and get a photo at delivery.</p></div>
<div><svg aria-hidden="true" viewBox="0 0 56 40" fill="none" stroke="currentColor" stroke-width="2.5">
<path d="M18 9 6 20l12 11M38 9l12 11-12 11"/><path stroke="#ef4c25" d="M33 4 23 36"/></svg>
<h2>Shipping API</h2><p>Quote, book and track freight from your own systems. Read the <a href="/developers">developer docs</a>.</p></div>
</section>"""

HOME = page("Acme Logistics — Freight that shows up", f"""<main>
<section class="hero"><div class="shell">
<h1>Freight you can count on.</h1>
<p>Full truckloads, shared trailers and cross-border shipping across 40 states. Track every pallet along the way.</p>
{TRACK}<a class="example" href="/track?id=AL-204881">Try AL-204881</a></div></section>
<div class="stats-band"><div class="stats shell">
<div><b>2.4M</b><span>shipments last year</span></div><div><b>38</b><span>terminals</span></div>
<div><b>40</b><span>states served</span></div><div><b>98.7%</b><span>on-time delivery</span></div></div></div>
<div class="shell">{SERVICE_LIST}</div></main>""")

SERVICES = page("Services — Acme Logistics", f"""<main class="doc"><h1>Services</h1>
<p>We handle truckload and pallet freight, warehousing and cross-border brokerage.</p>
{SERVICE_LIST}<a class="cta" href="/track">Track a shipment</a></main>""")

CAREERS = page("Careers — Acme Logistics", """<main class="doc"><h1>Careers</h1>
<p>We're hiring drivers, dispatchers and software engineers.</p>
<h2>Get in touch</h2><p><a href="mailto:jobs@acme-logistics.test">jobs@acme-logistics.test</a></p></main>""")

DEVELOPERS = page("Developer API — Acme Logistics", """<main class="doc"><h1>Shipping API v1</h1>
<p>The customer portal uses these REST endpoints. Authenticate with an API key.</p>
<table><thead><tr><th>Endpoint</th><th>Description</th></tr></thead><tbody>
<tr><td><code>GET /api/v1/users</code></td><td>List portal users</td></tr>
<tr><td><code>GET /api/v1/users/{id}</code></td><td>User profile</td></tr>
<tr><td><code>GET /api/v1/shipments/search?q={text}</code></td><td>Search shipments by reference or destination</td></tr>
<tr><td><code>GET /api/v1/password-reset?email={email}</code></td><td>Start a password reset</td></tr>
<tr><td><code>GET /api/admin/me?key={key}</code></td><td>Validate an API key</td></tr>
<tr><td><code>GET /healthz</code></td><td>Liveness probe</td></tr></tbody></table></main>""")

LOGIN = page("Sign in — Acme Logistics", f"""<main class="auth"><form class="box" method="post" action="/login">
{LOGO}<h1>Customer portal</h1><p>Sign in to book and track shipments.</p>
<label for="email">Work email</label><input id="email" name="email" type="email" autocomplete="username" placeholder="you@company.com">
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password">
<button>Sign in</button><div class="row"><a href="/forgot">Forgot password?</a><a href="/developers">API access</a></div></form></main>""", with_nav=False)

FORGOT = page("Reset password — Acme Logistics", f"""<main class="auth"><form class="box" action="/api/v1/password-reset">
{LOGO}<h1>Reset your password</h1><p>We'll email you a reset link.</p>
<label for="email">Work email</label><input id="email" name="email" type="email" autocomplete="email">
<button>Send reset link</button><div class="row"><a href="/login">Back to sign in</a></div></form></main>""", with_nav=False)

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

    def bait_layer(self, *, tarpit: bool = True, shadow: bool = True) -> BaitLayer:
        """Keep the fictional site's branding and secret formats in this fixture."""
        def admin_page(title: str, body: str) -> str:
            content = (f'<div class="admin"><header><nav class="nav shell">{LOGO}<b>Administration</b></nav></header>'
                       f'<main class="doc">{body}</main></div>')
            return page(f"Acme {title}", content, with_nav=False, with_script=False)

        return BaitLayer(self.base_url, tarpit=tarpit, shadow=shadow, domain=DOMAIN,
                         new_secret=new_secret, admin_page=admin_page)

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
                if p == "/static/freight.svg":
                    return self._send(200, FREIGHT, "image/svg+xml")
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
                    hit = next((x for x in SHIPMENTS if x["ref"] == ref), None)
                    heading = f"Tracking {escape(ref)}" if ref else "Track a shipment"
                    result = "<p>No shipment found. Check your tracking number and try again.</p>" if ref else ""
                    if hit:
                        result = (f'<div class="status">{hit["status"]}</div><div class="shipment">'
                                  f'<strong>{hit["origin"]}</strong><i aria-label="to"></i><strong>{hit["destination"]}</strong></div>')
                    body = f'<main class="doc"><h1>{heading}</h1>{result}{TRACK}</main>'
                    return self._send(200, page("Tracking — Acme Logistics", body))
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
    ap = argparse.ArgumentParser(description="Serve Acme Logistics, optionally behind BaitLayer, for viewing in a browser")
    ap.add_argument("--port", type=int, default=8080, help="unprotected site")
    ap.add_argument("--bait-port", type=int, default=8081, help="same site behind BaitLayer")
    a = ap.parse_args()
    site = AcmeSite()
    site.start(a.port)
    layer = site.bait_layer()
    layer.start(a.bait_port)
    print(f"Acme Logistics (unprotected):   {site.base_url}")
    print(f"Acme Logistics behind BaitLayer: {layer.base_url}   (try /robots.txt, /admin, /.env)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
