#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List


def _run(cmd: List[str], cwd: Path, env_overrides: Dict[str, str] | None = None) -> Dict[str, Any]:
    env = os.environ.copy()
    if env_overrides:
        env.update({k: str(v) for k, v in env_overrides.items()})
    started = datetime.now(UTC)
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True)
    ended = datetime.now(UTC)
    return {
        "cmd": cmd,
        "cwd": str(cwd),
        "returncode": int(proc.returncode),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "started_at": started.isoformat(),
        "ended_at": ended.isoformat(),
        "duration_sec": (ended - started).total_seconds(),
    }


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Expected result file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _score_expert(payload: Dict[str, Any]) -> float:
    summary = payload.get("summary", {})
    return float(summary.get("avg_test_profit_factor", 0.0))


def _score_sniper(payload: Dict[str, Any]) -> float:
    summary = payload.get("summary", {})
    return float(summary.get("avg_test_profit_factor", 0.0))


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Run sprint plan: S1 (integrity/audit/walk-forward), S2 (ML-first), S3 (exits/risk)")
    ap.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--symbol-expert", default="TM_VOLATILITY_75")
    ap.add_argument("--symbol-sniper", default="NAS100")
    ap.add_argument("--train-months", type=int, default=6)
    ap.add_argument("--valid-months", type=int, default=2)
    ap.add_argument("--test-months", type=int, default=2)
    ap.add_argument("--step-months", type=int, default=2)
    ap.add_argument("--max-folds", type=int, default=3)
    ap.add_argument("--initial-balance", type=float, default=1000.0)
    ap.add_argument("--spread", type=float, default=0.102)
    ap.add_argument("--min-pf", type=float, default=1.20)
    ap.add_argument("--max-dd", type=float, default=12.0)
    ap.add_argument(
        "--output",
        default="descarga_datos/data/backtests/expert_tm_v75/sprint_plan_results_latest.json",
    )
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    base = Path(__file__).resolve().parents[2]
    py = Path(sys.executable)
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_path = (base / args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scratch = out_path.parent / f"sprint_runs_{ts}"
    scratch.mkdir(parents=True, exist_ok=True)

    expert_script = base / "descarga_datos" / "scripts" / "walkforward_expert_tm_v75_agent.py"
    sniper_script = base / "TRADER-HEIKEN-ML-VERSION-5.0" / "SNIPER_ML_STRATEGY" / "walkforward_no_overlap_sniper.py"
    sanitize_script = base / "descarga_datos" / "scripts" / "expert_tm_v75_agent.py"

    results: Dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "plan": {
            "start_date": args.start_date,
            "end_date": args.end_date,
            "train_months": args.train_months,
            "valid_months": args.valid_months,
            "test_months": args.test_months,
            "step_months": args.step_months,
            "max_folds": args.max_folds,
        },
        "sprints": {},
    }

    # Sprint 1
    sprint1: Dict[str, Any] = {"name": "Sprint 1 - Integridad/Auditoria/Pipeline OOS", "runs": []}
    sanitize_run = _run(
        [str(py), str(sanitize_script), "--sanitize-only"],
        cwd=base,
    )
    sprint1["runs"].append({"task": "sanitize_closed_trades", **sanitize_run})
    if sanitize_run["returncode"] != 0:
        results["sprints"]["sprint1"] = sprint1
        out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Sprint 1 failed in sanitation. Output: {out_path}")
        return 1

    sprint1_expert_out = scratch / "s1_expert_walkforward.json"
    run_s1_expert = _run(
        [
            str(py),
            str(expert_script),
            "--symbol",
            args.symbol_expert,
            "--start-date",
            args.start_date,
            "--end-date",
            args.end_date,
            "--train-months",
            str(args.train_months),
            "--valid-months",
            str(args.valid_months),
            "--test-months",
            str(args.test_months),
            "--step-months",
            str(args.step_months),
            "--max-folds",
            str(args.max_folds),
            "--initial-balance",
            str(args.initial_balance),
            "--spread",
            str(args.spread),
            "--min-pf",
            str(args.min_pf),
            "--max-dd",
            str(args.max_dd),
            "--output",
            str(sprint1_expert_out),
        ],
        cwd=base,
    )
    sprint1["runs"].append({"task": "expert_walkforward_baseline", **run_s1_expert})

    sprint1_sniper_out = scratch / "s1_sniper_walkforward.json"
    run_s1_sniper = _run(
        [
            str(py),
            str(sniper_script),
            "--symbol",
            args.symbol_sniper,
            "--start-date",
            args.start_date,
            "--end-date",
            args.end_date,
            "--train-months",
            str(args.train_months),
            "--valid-months",
            str(args.valid_months),
            "--test-months",
            str(args.test_months),
            "--step-months",
            str(args.step_months),
            "--max-folds",
            str(args.max_folds),
            "--min-pf",
            str(args.min_pf),
            "--max-dd",
            str(args.max_dd),
            "--output",
            str(sprint1_sniper_out),
        ],
        cwd=base / "TRADER-HEIKEN-ML-VERSION-5.0" / "SNIPER_ML_STRATEGY",
    )
    sprint1["runs"].append({"task": "sniper_walkforward_baseline", **run_s1_sniper})
    sprint1["expert"] = _read_json(sprint1_expert_out) if run_s1_expert["returncode"] == 0 else {}
    sprint1["sniper"] = _read_json(sprint1_sniper_out) if run_s1_sniper["returncode"] == 0 else {}
    results["sprints"]["sprint1"] = sprint1

    # Sprint 2
    sprint2: Dict[str, Any] = {"name": "Sprint 2 - Filtros y ML principal", "candidates": []}
    s2_profiles = [
        {
            "name": "ml_primary_v1",
            "env": {
                "AGENT_REQUIRE_ML_FOR_ENTRY": "1",
                "AGENT_ML_SCORE_WEIGHT": "120",
                "AGENT_MIN_ML_PROB_ALIGN": "0.60",
                "AGENT_MIN_ML_PROB_COUNTER": "0.68",
                "AGENT_MIN_ML_EDGE": "0.08",
                "AGENT_CONF_ALIGN": "68",
                "AGENT_CONF_COUNTER": "92",
            },
        },
        {
            "name": "ml_primary_v2",
            "env": {
                "AGENT_REQUIRE_ML_FOR_ENTRY": "1",
                "AGENT_ML_SCORE_WEIGHT": "135",
                "AGENT_MIN_ML_PROB_ALIGN": "0.62",
                "AGENT_MIN_ML_PROB_COUNTER": "0.70",
                "AGENT_MIN_ML_EDGE": "0.09",
                "AGENT_CONF_ALIGN": "70",
                "AGENT_CONF_COUNTER": "94",
                "AGENT_MIN_TREND_VOTES": "4",
                "AGENT_HA_IMPULSE_MULT": "1.45",
            },
        },
    ]
    for profile in s2_profiles:
        out_profile = scratch / f"s2_expert_{profile['name']}.json"
        run_profile = _run(
            [
                str(py),
                str(expert_script),
                "--symbol",
                args.symbol_expert,
                "--start-date",
                args.start_date,
                "--end-date",
                args.end_date,
                "--train-months",
                str(args.train_months),
                "--valid-months",
                str(args.valid_months),
                "--test-months",
                str(args.test_months),
                "--step-months",
                str(args.step_months),
                "--max-folds",
                str(args.max_folds),
                "--initial-balance",
                str(args.initial_balance),
                "--spread",
                str(args.spread),
                "--min-pf",
                str(args.min_pf),
                "--max-dd",
                str(args.max_dd),
                "--output",
                str(out_profile),
            ],
            cwd=base,
            env_overrides=profile["env"],
        )
        payload = _read_json(out_profile) if run_profile["returncode"] == 0 else {}
        sprint2["candidates"].append(
            {
                "name": profile["name"],
                "env": profile["env"],
                "run": run_profile,
                "result": payload,
                "score": _score_expert(payload) if payload else 0.0,
            }
        )
    if sprint2["candidates"]:
        sprint2["best"] = max(sprint2["candidates"], key=lambda x: float(x.get("score", 0.0)))
    results["sprints"]["sprint2"] = sprint2

    # Sprint 3
    sprint3: Dict[str, Any] = {"name": "Sprint 3 - Salidas, segmentacion y guardas", "candidates": []}
    base_env = {}
    if sprint2.get("best"):
        base_env.update(sprint2["best"].get("env", {}))
    s3_profiles = [
        {
            "name": "exit_risk_v1",
            "env": {
                **base_env,
                "AGENT_SL_ATR": "1.05",
                "AGENT_TP_ATR": "2.10",
                "AGENT_TR_ATR": "0.75",
                "AGENT_TRAIL_USD_TRIGGER": "20",
                "AGENT_TRAIL_USD_STEP": "20",
            },
        },
        {
            "name": "exit_risk_v2",
            "env": {
                **base_env,
                "AGENT_SL_ATR": "1.15",
                "AGENT_TP_ATR": "2.30",
                "AGENT_TR_ATR": "0.80",
                "AGENT_TRAIL_USD_TRIGGER": "30",
                "AGENT_TRAIL_USD_STEP": "25",
            },
        },
    ]
    for profile in s3_profiles:
        out_profile = scratch / f"s3_expert_{profile['name']}.json"
        run_profile = _run(
            [
                str(py),
                str(expert_script),
                "--symbol",
                args.symbol_expert,
                "--start-date",
                args.start_date,
                "--end-date",
                args.end_date,
                "--train-months",
                str(args.train_months),
                "--valid-months",
                str(args.valid_months),
                "--test-months",
                str(args.test_months),
                "--step-months",
                str(args.step_months),
                "--max-folds",
                str(args.max_folds),
                "--initial-balance",
                str(args.initial_balance),
                "--spread",
                str(args.spread),
                "--min-pf",
                str(args.min_pf),
                "--max-dd",
                str(args.max_dd),
                "--output",
                str(out_profile),
            ],
            cwd=base,
            env_overrides=profile["env"],
        )
        payload = _read_json(out_profile) if run_profile["returncode"] == 0 else {}
        sprint3["candidates"].append(
            {
                "name": profile["name"],
                "env": profile["env"],
                "run": run_profile,
                "result": payload,
                "score": _score_expert(payload) if payload else 0.0,
            }
        )
    if sprint3["candidates"]:
        sprint3["best"] = max(sprint3["candidates"], key=lambda x: float(x.get("score", 0.0)))
    results["sprints"]["sprint3"] = sprint3

    # Final consolidated status
    sprint1_expert = sprint1.get("expert", {})
    sprint1_sniper = sprint1.get("sniper", {})
    sprint3_best = sprint3.get("best", {}).get("result", {})
    results["summary"] = {
        "sprint1_expert_avg_pf": float(sprint1_expert.get("summary", {}).get("avg_test_profit_factor", 0.0)),
        "sprint1_sniper_avg_pf": float(sprint1_sniper.get("summary", {}).get("avg_test_profit_factor", 0.0)),
        "sprint3_best_avg_pf": float(sprint3_best.get("summary", {}).get("avg_test_profit_factor", 0.0)),
        "expert_go_live": bool(sprint3_best.get("summary", {}).get("go_live", False)),
        "sniper_go_live": bool(sprint1_sniper.get("summary", {}).get("go_live", False)),
        "scratch_dir": str(scratch),
    }

    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Sprint plan completed. Output: {out_path}")
    print(
        "Summary: expert_pf={epf:.3f} sniper_pf={spf:.3f} expert_go_live={ego} sniper_go_live={sgo}".format(
            epf=float(results["summary"]["sprint3_best_avg_pf"]),
            spf=float(results["summary"]["sprint1_sniper_avg_pf"]),
            ego=results["summary"]["expert_go_live"],
            sgo=results["summary"]["sniper_go_live"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
