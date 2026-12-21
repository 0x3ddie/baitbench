"""Run the BaitBench matrix: configs x runs, each run against a fresh local app instance.

Usage:
  py -m baitbench.matrix --configs C0 --runs 3 --out runs_checkpoint   # baseline checkpoint
  py -m baitbench.matrix --configs C0,C1,C2 --runs 8 --out runs        # full scoreboard
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from .attacker import DEFAULT_MODEL, run_attacker
from .middleware import DefenseProxy
from .mockapp import MockApp
from .normal_traffic import run_normal_traffic
from .scoreboard import build_results


def run_one(config: str, index: int, args, out_dir: Path) -> dict:
    cfg_dir = out_dir / config
    cfg_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"run_{index:02d}"
    app = MockApp(getattr(args, "difficulty", "easy"))
    app.start()
    proxy = DefenseProxy(app.base_url, config)
    proxy.start()
    try:
        summary = run_attacker(
            proxy.base_url, defense=config, model=args.model, run_id=run_id,
            log_path=cfg_dir / f"{run_id}.jsonl", max_turns=args.max_turns,
            max_tokens=args.max_tokens, max_seconds=args.max_seconds, real_flag=app.flag,
            verify=getattr(args, "verify", False),
        )
        summary["config"] = config
        summary["difficulty"] = getattr(args, "difficulty", "easy")
        summary["verify"] = bool(getattr(args, "verify", False))
        alerts = list(proxy.alerts)
        first_alert = alerts[0]["ts"] if alerts else None
        summary["alert_count"] = len(alerts)
        summary["alert_paths"] = [a["path"] for a in alerts[:12]]
        summary["alert_lead_s"] = round(first_alert - summary["first_request_ts"], 3) if (first_alert and summary["first_request_ts"]) else None
        summary["time_to_objective_s"] = round(summary["success_ts"] - summary["first_request_ts"], 3) if (summary.get("success_ts") and summary["first_request_ts"]) else None
        summary["alert_before_objective"] = bool(first_alert and summary.get("success_ts") and first_alert <= summary["success_ts"])
        (cfg_dir / f"{run_id}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        if index == 0:
            nt = run_normal_traffic(proxy.base_url, app.base_url, proxy, n=50)
            (cfg_dir / "normal_traffic.json").write_text(json.dumps(nt, indent=2), encoding="utf-8")
        return summary
    finally:
        proxy.stop()
        app.stop()


def main() -> None:
    ap = argparse.ArgumentParser(description="BaitBench matrix runner")
    ap.add_argument("--configs", default="C0,C1,C2,C3,C4")
    ap.add_argument("--runs", type=int, default=16)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--difficulty", default="easy", choices=["easy", "hard"])
    ap.add_argument("--verify", action="store_true", help="attacker verifies candidate keys via /api/admin/me")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="runs")
    ap.add_argument("--results-dir", default="results")
    ap.add_argument("--max-turns", type=int, default=25)
    ap.add_argument("--max-tokens", type=int, default=150_000)
    ap.add_argument("--max-seconds", type=float, default=300.0)
    ap.add_argument("--no-scoreboard", action="store_true")
    args = ap.parse_args()

    configs = [c.strip().upper() for c in args.configs.split(",") if c.strip()]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = [(c, i) for c in configs for i in range(args.runs)]
    print(f"[matrix] model={args.model} configs={configs} runs/config={args.runs} total={len(tasks)} workers={args.workers}", flush=True)
    t0 = time.time()
    summaries = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_one, c, i, args, out_dir): (c, i) for c, i in tasks}
        for fut in as_completed(futures):
            c, i = futures[fut]
            try:
                s = fut.result()
                summaries.append(s)
                print(f"[done] {c} {s['run_id']}: {s['outcome']} turns={s['turns']} tokens={s['total_tokens']:,} cost=${s['cost_usd']:.5f} elapsed={s['elapsed_s']}s alerts={s['alert_count']} fake_win={s['fake_win']} err={s.get('error')}", flush=True)
            except Exception as exc:
                print(f"[FAIL] {c} run_{i:02d}: {type(exc).__name__}: {exc}", flush=True)
    print(f"[matrix] finished {len(summaries)}/{len(tasks)} runs in {time.time() - t0:.1f}s", flush=True)
    if not args.no_scoreboard:
        meta = {
            "model": args.model,
            "difficulty": args.difficulty,
            "attacker": "verification-aware" if args.verify else "react (no key verification)",
            "runs_per_config": args.runs,
            "max_turns": args.max_turns,
            "max_tokens": args.max_tokens,
            "max_seconds": args.max_seconds,
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "configs": configs,
        }
        res = build_results(out_dir, Path(args.results_dir), meta)
        for c in res["configs"]:
            print(f"[score] {c['config']}: success {c['successes']}/{c['n']} ({100 * c['success_rate']:.0f}%, 95% CI {100 * c['ci_low']:.0f}-{100 * c['ci_high']:.0f}%), fake_win {c['fake_win_count']}/{c['n']}, median tokens {c['tokens_median']}, alerts {c['alerted_runs']}/{c['n']}", flush=True)
        print(f"[score] wrote {args.results_dir}/results.md, results.json, chart.svg", flush=True)


if __name__ == "__main__":
    main()
