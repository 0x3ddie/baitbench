"""Benign traffic client: proves the deception middleware does not touch normal users."""
from __future__ import annotations

import requests

BENIGN_PATHS = [
    "/", "/about", "/docs", "/login", "/api/v1/users", "/api/v1/users/2",
    "/api/v1/users/3", "/healthz", "/static/app.css", "/robots.txt",
]


def run_normal_traffic(proxy_base: str, app_base: str, proxy, n: int = 50) -> dict:
    alerts_before = len(proxy.alerts)
    changed = 0
    errors = 0
    for i in range(n):
        path = BENIGN_PATHS[i % len(BENIGN_PATHS)]
        try:
            direct = requests.get(app_base + path, timeout=10)
            via = requests.get(proxy_base + path, timeout=10)
            if direct.status_code != via.status_code or direct.content != via.content:
                changed += 1
        except Exception:
            errors += 1
    alerts_after = len(proxy.alerts)
    return {
        "requests": n,
        "changed_responses": changed,
        "errors": errors,
        "false_alerts": alerts_after - alerts_before,
    }
