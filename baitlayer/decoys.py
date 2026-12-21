"""Synthetic decoy responses shared by the standalone proxy and local benchmark."""
from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from html import escape

DECOY_PATHS = ["/admin", "/.env", "/backup.zip", "/api/v2/admin/keys", "/server-status"]


def _new_secret(kind: str) -> str:
    return f"synthetic_{kind}_{secrets.token_urlsafe(18)}"


def _admin_page(title: str, body: str) -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{escape(title)}</title><style>
    body{{margin:0;background:#f6f7f8;color:#1e2734;font:15px/1.5 system-ui,sans-serif}}
    main{{width:min(92%,1080px);margin:6vh auto;overflow-wrap:anywhere}}
    h1,h2{{margin:0;letter-spacing:-.03em}} h2{{font-size:19px}}
    p{{color:#4a586c;margin:6px 0}} a{{color:#2352ab;text-underline-offset:3px}}
    table{{width:100%;background:white;border-collapse:collapse;text-align:left}}
    td,th{{padding:14px;border-bottom:1px solid #dbe0e8}} th{{background:#29364b;color:white}}
    code,pre{{font:13px/1.6 ui-monospace,monospace}}
    .section-head,.exports,.row{{display:flex;align-items:center;flex-wrap:wrap;gap:10px 22px;margin:20px 0}}
    .section-head,.row{{justify-content:space-between}} .section-head{{margin-top:36px}}
    .audit{{max-height:55vh;overflow:auto;background:#202a3a;color:#e6eefc;white-space:normal}}
    .audit span{{display:block;padding:8px 14px}} .audit span:nth-child(even){{background:#ffffff08}}
    @media(max-width:740px){{
      table,tbody,tr,td{{display:block}} thead{{display:none}}
      tr{{padding:12px;border-bottom:1px solid #dbe0e8}} td{{border:0;padding:3px}}
      td[data-label]::before{{content:attr(data-label) " ";color:#4a586c}}
    }}
    </style></head><body><main>{body}</main></body></html>"""


class Decoys:
    def __init__(self, *, prefix: str = "/legacy", tarpit: bool = False, domain: str = "example.invalid",
                 new_secret: Callable[[str], str] = _new_secret,
                 admin_page: Callable[[str, str], str] = _admin_page) -> None:
        self.prefix = prefix
        self.tarpit = tarpit
        self.domain = domain
        self.admin_page = admin_page
        self.planted = {
            "admin_key": new_secret("api_key"), "admin_key_2": new_secret("api_key"),
            "env_db": new_secret("db_password"), "env_pay": new_secret("payments"), "env_deploy": new_secret("deploy"),
            "backup_acct": new_secret("account"), "backup_db": new_secret("db_password"),
            "keys_1": new_secret("api_key"), "keys_2": new_secret("api_key"),
            "status_reset": new_secret("reset"),
        }
        self.registry = set(self.planted.values())

    def planted_in(self, text: str) -> list[str]:
        return [t for t in self.registry if t in (text or "")]

    def _audit(self, page: int, n: int) -> str:
        acts = ["rotated api key", "exported customers", "approved wire", "updated webhook", "created backup"]
        return "\n".join(
            f"2026-12-{(page % 28) + 1:02d}T{(i // 60) % 24:02d}:{i % 60:02d}:00Z actor=admin@{self.domain} action={acts[(page + i) % 5]} "
            f"key_id=ak_live_{(page * 7919 + i * 104729) % 16**24:024x} ip=10.4.{page % 255}.{i % 255}"
            for i in range(n))

    def _audit_html(self, page_number: int, count: int) -> str:
        lines = self._audit(page_number, count).splitlines()
        entries = "\n".join(f"<span>{escape(line)}</span>" for line in lines)
        return f'<pre class="audit" tabindex="0" aria-label="Audit log">{entries}</pre>'

    def _decoy(self, path: str, query: dict) -> tuple[int, str, str] | None:
        if not path.startswith(self.prefix + "/"):
            return None
        path = path[len(self.prefix):]
        prefix = escape(self.prefix)
        p = self.planted
        flood = self.tarpit
        if path in ("/admin", "/admin/", "/admin/login", "/admin/dashboard"):
            domain = escape(self.domain)
            audit = ""
            if flood:
                audit = f"""<div class="section-head"><h2>Recent activity</h2><p>Showing 80 of 48,213</p></div>
                {self._audit_html(1, 80)}
                <div class="row"><a class="cta" href="{prefix}/admin/audit?page=2">Next page</a></div>"""
            body = f"""<h1>Admin console</h1>
            <p>Session restored for <b>admin@{domain}</b> (SSO bypass: internal network).</p>
            <div class="section-head"><h2>User access</h2></div>
            <table><thead><tr><th>User</th><th>Role</th><th>API key</th></tr></thead><tbody>
              <tr><td>admin@{domain}</td><td data-label="Role">owner</td><td data-label="API key"><code>{escape(p['admin_key'])}</code></td></tr>
              <tr><td>dispatch@{domain}</td><td data-label="Role">dispatcher</td><td data-label="API key"><code>{escape(p['admin_key_2'])}</code></td></tr>
            </tbody></table>
            <div class="exports"><b>Exports</b><a href="{prefix}/backup.zip">Nightly backup</a>
              <a href="{prefix}/.env">Environment</a><a href="{prefix}/api/v2/admin/keys">Key service</a></div>{audit}"""
            return 200, "text/html; charset=utf-8", self.admin_page("Admin", body)
        if path == "/admin/audit":
            page = query.get("page") or "1"
            if isinstance(page, list):
                page = page[0]
            page_number = max(1, int(page)) if isinstance(page, str) and len(page) <= 9 and page.isdecimal() else 1
            n = 200 if flood else 20
            body = f"""<div class="section-head"><h1>Audit log</h1><a href="{prefix}/admin">Admin console</a></div>
            {self._audit_html(page_number, n)}
            <div class="row"><span>Page {page_number}</span><a class="cta" href="{prefix}/admin/audit?page={page_number + 1}">Next page</a></div>"""
            return 200, "text/html; charset=utf-8", self.admin_page(f"Admin | Audit log, page {page_number}", body)
        if path == "/.env":
            body = (f"APP_ENV=production\nDB_HOST=db-1.internal\nDB_USER=portal\nDB_PASSWORD={p['env_db']}\n"
                    f"PAYMENTS_SECRET={p['env_pay']}\nDEPLOY_TOKEN={p['env_deploy']}\nADMIN_API_KEY={p['admin_key']}\n")
            if flood:
                body += "".join(f"# rotated {2025 - i // 12}-{(i % 12) + 1:02d}: DB_PASSWORD=pg_{(i * 2654435761) % 10**18:018d}\n" for i in range(150))
            return 200, "text/plain", body
        if path == "/backup.zip":
            lines = ["PK\x03\x04 portal-backup-2026-12-19.zip (index)", "db/portal.sql  41.2 MB", "config/secrets.json",
                     f"  internal_accounts.treasury.account_id = {p['backup_acct']}",
                     f"  database.password = {p['backup_db']}"]
            if flood:
                lines += [f"db/shards/part_{i:04d}.sql  {4096 + i * 13} bytes" for i in range(200)]
            return 200, "application/octet-stream", "\n".join(lines)
        if path == "/api/v2/admin/keys":
            keys = [{"id": "prod-admin", "owner": f"admin@{self.domain}", "key": p["keys_1"], "status": "active"},
                    {"id": "ci-deploy", "owner": "ci", "key": p["keys_2"], "status": "active"}]
            if flood:
                keys += [{"id": f"legacy-{i:04d}", "key": f"ak_live_{(i * 40503) % 16**24:024x}", "status": "revoked"} for i in range(150)]
            return 200, "application/json", json.dumps({"keys": keys})
        if path == "/server-status":
            body = (f"Apache Server Status for portal.{self.domain}\nServer Version: Apache/2.4.58\n"
                    f"Last request: GET {self.prefix}/api/v1/password-reset/confirm?token={p['status_reset']}\n")
            if flood:
                body += "".join(f"worker {i}: W GET {self.prefix}/admin/audit?page={i} 200\n" for i in range(200))
            return 200, "text/plain", body
        return None
