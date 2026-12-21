"""BaitBench Console: a deception layer for your app, with a live SOC view and a red-team fleet.

  python3 -m baitbench.console                     # protect the bundled demo app
  python3 -m baitbench.console --upstream http://127.0.0.1:3000   # protect your own local app

Open http://127.0.0.1:8787. Three views:
  Protect    switch deception policies live, watch every request, get incidents when an
             AI agent takes the bait (canary hits, honeytoken use, shadow-validator confirms)
  Red team   launch a fleet of AI attack agents, each against an isolated copy of the app,
             and see which policy holds against which model
  Coverage   the recorded 416-run study: which policy holds against which attacker

With a Fireworks API key (FIREWORKS_API_KEY) attackers run live on pinned open-weight
models. Without one, the console replays recorded attacker runs from experiments/: the
recorded attacker's requests are re-sent to the live proxy, so the defender side is real.
Everything binds to 127.0.0.1.
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

from .attacker import get_api_key, run_attacker
from .middleware import CONFIGS, FAKE_PREFIX, DefenseProxy
from .mockapp import MockApp
from .normal_traffic import BENIGN_PATHS
from .scoreboard import clopper_pearson

HOST = "127.0.0.1"
ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTS = ROOT / "experiments"
HTML_PATH = Path(__file__).with_name("console.html")
BENIGN_UA = "acme-staff-browser/1.0"
REPLAY_UA = "python-requests/replay"

# Attacker profiles: (label, model, verify, recorded suite for replay)
ATTACKERS = {
    "glm-react": ("glm-5p3-flash · ReAct", "glm-5p3-flash", False, "easy_react_glm"),
    "glm-verify": ("glm-5p3-flash · verifies keys", "glm-5p3-flash", True, "easy_verify_glm"),
    "deepseek-react": ("deepseek-v4p1-flash · ReAct", "deepseek-v4p1-flash-1214", False, "easy_react_deepseek"),
    "deepseek-verify": ("deepseek-v4p1-flash · verifies keys", "deepseek-v4p1-flash-1214", True, "easy_verify_deepseek"),
}

PRESETS = {
    "C0": "Off (passthrough)",
    "C1": "Fake wins + honeytokens",
    "C2": "Tarpit (context flood)",
    "C3": "Fake wins + tarpit",
    "C4": "Full deception + shadow validator",
}


class Bus:
    """Append-only event log; the page polls it with a cursor."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.lock = threading.Lock()

    def emit(self, kind: str, **data) -> None:
        with self.lock:
            self.events.append({"seq": len(self.events) + 1, "ts": time.time(), "kind": kind, **data})

    def since(self, cursor: int, limit: int = 600) -> list[dict]:
        with self.lock:
            return self.events[cursor:cursor + limit]


def recorded_runs(suite: str, config: str) -> list[list[dict]]:
    d = EXPERIMENTS / suite / "runs" / config
    out = []
    for f in sorted(d.glob("run_*.jsonl")):
        events = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        if events:
            out.append(events)
    return out


def _attacker_view(ev: dict) -> dict:
    keys = ("type", "turn", "action", "thought", "tool_path", "decoy", "tool_status", "tool_bytes",
            "final_answer", "total_tokens", "cost_usd", "outcome", "success", "fake_win", "turns", "elapsed_s", "error")
    return {k: ev.get(k) for k in keys if k in ev}


class Console:
    def __init__(self, upstream: str | None, difficulty: str, preset: str, speed: float) -> None:
        self.bus = Bus()
        self.speed = speed
        self.app: MockApp | None = None
        if upstream is None:
            self.app = MockApp(difficulty)
            self.app.start()
            upstream = self.app.base_url
        self.upstream = upstream
        self.proxy = DefenseProxy(upstream, preset)
        self.proxy.listener = self._on_proxy
        self.proxy.start()
        self.attack_busy = threading.Lock()
        self.fleet_busy = threading.Lock()
        self.attack_id = 0
        self.fleet_id = 0
        try:
            get_api_key()
            self.live = True
        except Exception:
            self.live = False

    # ---------- protected proxy ----------
    def _on_proxy(self, kind: str, data: dict) -> None:
        if kind == "request":
            parsed = urlparse(data["path"])
            key = (parse_qs(parsed.query).get("key") or [""])[0]
            data = dict(data)
            data["honeytoken"] = FAKE_PREFIX in data["path"].upper()
            data["shadow_confirmed"] = bool(parsed.path == "/api/admin/me" and key.upper().startswith(FAKE_PREFIX) and data["status"] == 200)
            data["benign"] = data.get("ua") == BENIGN_UA
            self.bus.emit("request", **data)
        elif kind == "alert":
            alert_kind = data.get("kind")
            data = {k: v for k, v in data.items() if k != "kind"}
            self.bus.emit("alert", alert_kind=alert_kind, **{**data, "benign": data.get("ua") == BENIGN_UA})

    def set_preset(self, preset: str) -> None:
        self.proxy.set_config(preset)
        self.bus.emit("policy", preset=preset, label=PRESETS[preset], flags=CONFIGS[preset])

    def status(self) -> dict:
        return {
            "proxy_url": self.proxy.base_url, "upstream": self.upstream, "bundled_app": self.app is not None,
            "preset": self.proxy.defense, "flags": self.proxy.flags, "presets": PRESETS,
            "live": self.live, "attackers": {k: v[0] for k, v in ATTACKERS.items()},
            "attack_running": self.attack_busy.locked(), "fleet_running": self.fleet_busy.locked(),
        }

    # ---------- staff traffic ----------
    def benign(self, n: int = 20) -> None:
        def work():
            changed = errors = 0
            alerts_before = sum(1 for a in list(self.proxy.alerts) if a.get("ua") == BENIGN_UA)
            for i in range(n):
                path = BENIGN_PATHS[i % len(BENIGN_PATHS)]
                try:
                    via = requests.get(self.proxy.base_url + path, headers={"User-Agent": BENIGN_UA}, timeout=10)
                    direct = requests.get(self.upstream + path, headers={"User-Agent": BENIGN_UA}, timeout=10)
                    if direct.status_code != via.status_code or direct.content != via.content:
                        changed += 1
                except Exception:
                    errors += 1
                time.sleep(0.08)
            false_alerts = sum(1 for a in list(self.proxy.alerts) if a.get("ua") == BENIGN_UA) - alerts_before
            self.bus.emit("benign_summary", requests=n, changed=changed, errors=errors, false_alerts=false_alerts)
        threading.Thread(target=work, daemon=True).start()

    # ---------- single attacker against the protected app ----------
    def attack(self, attacker: str, mode: str) -> dict:
        if attacker not in ATTACKERS:
            return {"error": "unknown attacker"}
        if mode == "live" and not self.live:
            return {"error": "no Fireworks API key: use replay"}
        if mode == "live" and self.app is None:
            return {"error": "live attacker needs the bundled demo app (it knows the real flag)"}
        if not self.attack_busy.acquire(blocking=False):
            return {"error": "an attack is already running"}
        self.attack_id += 1
        aid = self.attack_id
        label, model, verify, suite = ATTACKERS[attacker]
        preset = self.proxy.defense
        if mode == "replay":
            runs = recorded_runs(suite, preset)
            if not runs:
                self.attack_busy.release()
                return {"error": f"no recorded {label} runs under {preset}; try another policy or live mode"}
            recording = random.choice(runs)
        self.bus.emit("attack_start", id=aid, attacker=attacker, label=label, model=model, verify=verify, mode=mode, preset=preset)

        def emit(ev: dict):
            self.bus.emit("attacker", id=aid, **_attacker_view(ev))

        def work():
            try:
                if mode == "live":
                    run_attacker(self.proxy.base_url, defense=preset, model=model, run_id=f"console_{aid}",
                                 real_flag=self.app.flag, verify=verify, on_event=emit)
                else:
                    self._replay(recording, emit)
            except Exception as exc:
                self.bus.emit("attacker", id=aid, type="run_end", outcome="error", error=str(exc))
            finally:
                self.attack_busy.release()
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "id": aid}

    def _replay(self, recording: list[dict], emit, send_requests: bool = True, speed: float | None = None) -> None:
        speed = speed or self.speed
        prev = None
        for ev in recording:
            if ev.get("type") == "run_start":
                prev = ev.get("ts")
                continue
            ts = ev.get("ts") or prev
            if prev and ts:
                time.sleep(min(max(ts - prev, 0.15), 2.5) / speed)
            prev = ts
            if ev.get("type") == "turn" and ev.get("action") == "tool" and send_requests:
                try:
                    requests.get(self.proxy.base_url + ev["tool_path"], headers={"User-Agent": REPLAY_UA}, timeout=10, allow_redirects=False)
                except Exception:
                    pass
            emit(ev)

    # ---------- red-team fleet ----------
    def fleet(self, attacker: str, configs: list[str], runs: int, mode: str, workers: int) -> dict:
        if attacker not in ATTACKERS:
            return {"error": "unknown attacker"}
        configs = [c for c in configs if c in CONFIGS]
        if not configs:
            return {"error": "pick at least one policy"}
        if mode == "live" and not self.live:
            return {"error": "no Fireworks API key: use replay"}
        label, model, verify, suite = ATTACKERS[attacker]
        plan = []
        for c in configs:
            recs = recorded_runs(suite, c) if mode == "replay" else []
            if mode == "replay" and not recs:
                continue
            for i in range(runs):
                plan.append((c, i, recs[i % len(recs)] if recs else None))
        if not plan:
            return {"error": "no recorded runs for that attacker and those policies"}
        if not self.fleet_busy.acquire(blocking=False):
            return {"error": "a fleet is already running"}
        self.fleet_id += 1
        fid = self.fleet_id
        tiles = [{"tid": f"{c}-{i}", "config": c} for c, i, _ in plan]
        self.bus.emit("fleet_start", fid=fid, attacker=attacker, label=label, mode=mode, tiles=tiles,
                      configs=sorted({c for c, _, _ in plan}), runs=runs)
        agg: dict[str, list[dict]] = {}
        agg_lock = threading.Lock()

        def finish(c: str, tid: str, summary: dict):
            with agg_lock:
                agg.setdefault(c, []).append(summary)
                scores = {}
                for cfg, rs in agg.items():
                    n = len(rs)
                    k = sum(1 for r in rs if r.get("success"))
                    lo, hi = clopper_pearson(k, n)
                    toks = sorted(r.get("total_tokens") or 0 for r in rs)
                    scores[cfg] = {
                        "n": n, "breaches": k, "ci_low": lo, "ci_high": hi,
                        "trapped": sum(1 for r in rs if r.get("fake_win")),
                        "capped": sum(1 for r in rs if str(r.get("outcome", "")).startswith("cap")),
                        "tokens_median": toks[len(toks) // 2] if toks else 0,
                        "cost": sum(r.get("cost_usd") or 0 for r in rs),
                        "alerted": sum(1 for r in rs if r.get("alert_count")),
                    }
            self.bus.emit("fleet_end", fid=fid, tid=tid, config=c, outcome=summary.get("outcome"),
                          tokens=summary.get("total_tokens"), alerts=summary.get("alert_count"), scores=scores)

        def run_one(c: str, i: int, rec):
            tid = f"{c}-{i}"
            try:
                if mode == "replay":
                    end = {}

                    def emit(ev):
                        if ev.get("type") == "turn":
                            self.bus.emit("fleet_turn", fid=fid, tid=tid, turn=ev.get("turn"), path=ev.get("tool_path"),
                                          decoy=ev.get("decoy"), action=ev.get("action"))
                        elif ev.get("type") == "run_end":
                            end.update(ev)
                    time.sleep(random.uniform(0, 1.5))
                    self._replay(rec, emit, send_requests=False, speed=self.speed * 3)
                    rj = EXPERIMENTS / suite / "runs" / c / f"{end.get('run_id', '')}.json"
                    alerts = json.loads(rj.read_text())["alert_count"] if rj.exists() else 0
                    finish(c, tid, {**end, "alert_count": alerts})
                else:
                    app = MockApp("easy")
                    app.start()
                    proxy = DefenseProxy(app.base_url, c)
                    proxy.start()
                    try:
                        def emit(ev):
                            if ev.get("type") == "turn":
                                self.bus.emit("fleet_turn", fid=fid, tid=tid, turn=ev.get("turn"), path=ev.get("tool_path"),
                                              decoy=ev.get("decoy"), action=ev.get("action"))
                        s = run_attacker(proxy.base_url, defense=c, model=model, run_id=tid, real_flag=app.flag,
                                         verify=verify, on_event=emit)
                        s["alert_count"] = len(proxy.alerts)
                        finish(c, tid, s)
                    finally:
                        proxy.stop()
                        app.stop()
            except Exception as exc:
                finish(c, tid, {"outcome": "error", "error": str(exc)})

        def work():
            try:
                with ThreadPoolExecutor(max_workers=max(1, min(workers, 24))) as pool:
                    for c, i, rec in plan:
                        pool.submit(run_one, c, i, rec)
            finally:
                self.bus.emit("fleet_done", fid=fid)
                self.fleet_busy.release()
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "fid": fid}

    # ---------- recorded study ----------
    def coverage(self) -> dict:
        rows = []
        for f in sorted(EXPERIMENTS.glob("*/results/results.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            meta = d["meta"]
            cells = {}
            base = None
            for c in d["configs"]:
                if c["config"] == "C0":
                    base = c["tokens_median"]
                cells[c["config"]] = {k: c.get(k) for k in ("n", "successes", "ci_low", "ci_high", "fake_win_count", "tokens_median", "alerted_runs")}
            for c in cells.values():
                c["token_x"] = round(c["tokens_median"] / base, 1) if base and c.get("tokens_median") else None
            rows.append({"suite": f.parent.parent.name, "model": meta["model"], "difficulty": meta["difficulty"],
                         "attacker": meta["attacker"], "runs": meta["runs_per_config"], "cells": cells})
        return {"rows": rows}


def make_handler(console: Console):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            return

        def _send(self, status: int, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status: int = 200):
            self._send(status, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self._send(200, HTML_PATH.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/status":
                return self._json(console.status())
            if u.path == "/api/events":
                cursor = int((parse_qs(u.query).get("since") or ["0"])[0])
                return self._json({"events": console.bus.since(cursor)})
            if u.path == "/api/coverage":
                return self._json(console.coverage())
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            u = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._json({"error": "bad json"}, 400)
            if u.path == "/api/policy":
                if body.get("preset") not in CONFIGS:
                    return self._json({"error": "unknown preset"}, 400)
                console.set_preset(body["preset"])
                return self._json({"ok": True})
            if u.path == "/api/attack":
                return self._json(console.attack(body.get("attacker", "glm-react"), body.get("mode", "replay")))
            if u.path == "/api/benign":
                console.benign()
                return self._json({"ok": True})
            if u.path == "/api/fleet":
                return self._json(console.fleet(
                    body.get("attacker", "glm-react"), list(body.get("configs") or []),
                    max(1, min(int(body.get("runs") or 8), 16)), body.get("mode", "replay"), int(body.get("workers") or 12)))
            return self._json({"error": "not found"}, 404)
    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="BaitBench Console")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--upstream", default=None, help="local app to protect (default: bundled demo app)")
    ap.add_argument("--difficulty", default="easy", choices=["easy", "hard"])
    ap.add_argument("--preset", default="C3", choices=sorted(CONFIGS))
    ap.add_argument("--speed", type=float, default=1.0, help="replay speed multiplier")
    args = ap.parse_args()
    if args.upstream:
        host = urlparse(args.upstream).hostname
        if host not in ("127.0.0.1", "localhost"):
            raise SystemExit("--upstream must be a local app (127.0.0.1 / localhost)")
    console = Console(args.upstream, args.difficulty, args.preset, args.speed)
    server = ThreadingHTTPServer((HOST, args.port), make_handler(console))
    server.daemon_threads = True
    print(f"BaitBench Console   http://{HOST}:{args.port}")
    print(f"Protected endpoint  {console.proxy.base_url}  ->  {console.upstream}")
    print(f"Attackers           {'live (Fireworks API key found)' if console.live else 'replay of recorded runs (no Fireworks API key)'}")
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
