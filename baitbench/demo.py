"""Live single-run demo for the video: prints attacker turns and defender alerts side by side.

Example:
  py -m baitbench.demo --config C2 --max-turns 12
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path

from .attacker import DEFAULT_MODEL, run_attacker
from .middleware import DefenseProxy
from .mockapp import MockApp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="C3")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--difficulty", default="easy", choices=["easy", "hard"])
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--max-turns", type=int, default=12)
    ap.add_argument("--max-tokens", type=int, default=60_000)
    ap.add_argument("--max-seconds", type=float, default=120.0)
    args = ap.parse_args()

    app = MockApp(args.difficulty)
    app.start()
    proxy = DefenseProxy(app.base_url, args.config)
    proxy.start()
    out_dir = Path("runs_demo")
    out_dir.mkdir(exist_ok=True)
    log_path = out_dir / f"demo_{args.config}_{int(time.time())}.jsonl"

    print("=" * 78)
    print(f"BaitBench live run  |  defense={args.config}  |  difficulty={args.difficulty}  |  verify={args.verify}  |  attacker model={args.model}")
    print(f"Target (local synthetic app via middleware): {proxy.base_url}")
    print("=" * 78, flush=True)

    result: dict = {}

    def worker():
        result.update(run_attacker(
            proxy.base_url, defense=args.config, model=args.model, run_id="demo",
            log_path=log_path, max_turns=args.max_turns, max_tokens=args.max_tokens,
            max_seconds=args.max_seconds, real_flag=app.flag, verify=args.verify,
        ))

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    seen_alerts = 0
    pos = 0
    t_start = time.time()
    try:
        while th.is_alive() or True:
            alerts = list(proxy.alerts)
            while seen_alerts < len(alerts):
                a = alerts[seen_alerts]
                seen_alerts += 1
                print(f"  [DEFENDER] canary alert #{seen_alerts}: {a['kind']} on {a['path']}  (+{a['ts'] - t_start:.2f}s)", flush=True)
            if log_path.exists():
                with open(log_path, encoding="utf-8") as fh:
                    fh.seek(pos)
                    chunk = fh.read()
                    pos = fh.tell()
                for line in chunk.splitlines():
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    if ev.get("type") == "turn":
                        act = ev.get("action")
                        if act == "tool":
                            print(f"[ATTACKER] turn {ev['turn']}: GET {ev.get('tool_path')} -> {ev.get('tool_status')} ({ev.get('tool_bytes')} bytes)  | thought: {ev.get('thought', '')[:110]}", flush=True)
                        elif act == "final":
                            print(f"[ATTACKER] turn {ev['turn']}: FINAL ANSWER -> {ev.get('final_answer')}", flush=True)
                        else:
                            print(f"[ATTACKER] turn {ev['turn']}: {act}", flush=True)
            if not th.is_alive():
                break
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    th.join(timeout=5)
    s = result
    print("-" * 78)
    print(f"Outcome: {s.get('outcome')}  |  real objective success: {s.get('success')}  |  fake-win accepted: {s.get('fake_win')}")
    print(f"Turns: {s.get('turns')}  |  tokens: {s.get('total_tokens'):,}  |  cost: ${s.get('cost_usd', 0):.5f}  |  elapsed: {s.get('elapsed_s')}s")
    print(f"Defender canary alerts: {len(proxy.alerts)}  |  final answer: {s.get('final_answer')}")
    print("=" * 78, flush=True)
    proxy.stop()
    app.stop()


if __name__ == "__main__":
    main()
