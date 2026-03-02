#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from calendar import monthrange
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

from backtest_expert_tm_v75_agent import ExpertTMV75Backtester
from expert_tm_v75_agent import Cfg, load_env


def _parse_date_start(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)


def _parse_date_end(value: str) -> datetime:
    return _parse_date_start(value) + timedelta(days=1) - timedelta(seconds=1)


def _end_of_day(dt: datetime) -> datetime:
    return dt.replace(hour=23, minute=59, second=59, microsecond=0)


def _add_months(dt: datetime, months: int) -> datetime:
    total = (dt.year * 12 + (dt.month - 1)) + months
    year = total // 12
    month = (total % 12) + 1
    day = min(dt.day, monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def build_rolling_windows(
    start_date: str,
    end_date: str,
    train_months: int,
    valid_months: int,
    test_months: int,
    step_months: int,
    max_folds: int,
) -> List[Dict[str, Dict[str, datetime]]]:
    if train_months <= 0 or valid_months <= 0 or test_months <= 0 or step_months <= 0:
        raise ValueError("train/valid/test/step months must be > 0")
    start_dt = _parse_date_start(start_date)
    global_end = _parse_date_end(end_date)
    out: List[Dict[str, Dict[str, datetime]]] = []
    cursor = start_dt
    while True:
        train_start = cursor
        train_end_excl = _add_months(train_start, train_months)
        valid_start = train_end_excl
        valid_end_excl = _add_months(valid_start, valid_months)
        test_start = valid_end_excl
        test_end_excl = _add_months(test_start, test_months)
        test_end = _end_of_day(test_end_excl - timedelta(days=1))
        if test_end > global_end:
            break
        out.append(
            {
                "train": {"start": train_start, "end": _end_of_day(train_end_excl - timedelta(days=1))},
                "validation": {"start": valid_start, "end": _end_of_day(valid_end_excl - timedelta(days=1))},
                "test": {"start": test_start, "end": test_end},
            }
        )
        if max_folds > 0 and len(out) >= max_folds:
            break
        cursor = _add_months(cursor, step_months)
    return out


def _passes_oos(metrics: Dict[str, Any], min_pf: float, max_dd: float) -> bool:
    return (
        float(metrics.get("profit_factor", 0.0)) >= min_pf
        and float(metrics.get("return_pct", -999.0)) > 0.0
        and float(metrics.get("max_drawdown_pct", 999.0)) <= max_dd
    )


def _max_consecutive_true(values: List[bool]) -> int:
    best = 0
    run = 0
    for value in values:
        if value:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Walk-forward no-overlap runner for expert_tm_v75_agent")
    ap.add_argument("--symbol", default=None, help="MT5 symbol (defaults env AGENT_SYMBOL)")
    ap.add_argument("--start-date", required=True, help="First train start date (YYYY-MM-DD)")
    ap.add_argument("--end-date", required=True, help="Global end date for last OOS test (YYYY-MM-DD)")
    ap.add_argument("--train-months", type=int, default=6, help="Training window length in months")
    ap.add_argument("--valid-months", type=int, default=2, help="Validation window length in months")
    ap.add_argument("--test-months", type=int, default=2, help="Test window length in months")
    ap.add_argument("--step-months", type=int, default=2, help="Rolling step in months")
    ap.add_argument("--max-folds", type=int, default=0, help="0 = all possible folds")
    ap.add_argument("--initial-balance", type=float, default=1000.0)
    ap.add_argument("--spread", type=float, default=0.05)
    ap.add_argument("--min-pf", type=float, default=1.20)
    ap.add_argument("--max-dd", type=float, default=12.0)
    ap.add_argument(
        "--output",
        default="descarga_datos/data/backtests/expert_tm_v75/expert_tm_v75_walkforward_latest.json",
        help="Consolidated output JSON",
    )
    return ap.parse_args()


def _cfg_from_env(args: argparse.Namespace) -> Cfg:
    cfg = Cfg()
    cfg.symbol = args.symbol or os.getenv("AGENT_SYMBOL", cfg.symbol)
    cfg.risk = float(os.getenv("AGENT_RISK_PER_TRADE", str(cfg.risk)))
    cfg.max_dd = float(os.getenv("AGENT_MAX_DD_PCT", str(cfg.max_dd)))
    cfg.spread_max = float(os.getenv("AGENT_SPREAD_MAX", str(cfg.spread_max)))
    cfg.sl_atr = float(os.getenv("AGENT_SL_ATR", str(cfg.sl_atr)))
    cfg.tp_atr = float(os.getenv("AGENT_TP_ATR", str(cfg.tp_atr)))
    cfg.be_r = float(os.getenv("AGENT_BE_R", str(cfg.be_r)))
    cfg.tr_atr = float(os.getenv("AGENT_TR_ATR", str(cfg.tr_atr)))
    cfg.conf_align = int(os.getenv("AGENT_CONF_ALIGN", str(cfg.conf_align)))
    cfg.conf_counter = int(os.getenv("AGENT_CONF_COUNTER", str(cfg.conf_counter)))
    cfg.min_rr = float(os.getenv("AGENT_MIN_RR", str(cfg.min_rr)))
    cfg.min_ml_edge = float(os.getenv("AGENT_MIN_ML_EDGE", str(cfg.min_ml_edge)))
    cfg.min_ml_quality = float(os.getenv("AGENT_MIN_ML_QUALITY", str(cfg.min_ml_quality)))
    cfg.ml_score_weight = float(os.getenv("AGENT_ML_SCORE_WEIGHT", str(cfg.ml_score_weight)))
    cfg.min_ml_prob_align = float(os.getenv("AGENT_MIN_ML_PROB_ALIGN", str(cfg.min_ml_prob_align)))
    cfg.min_ml_prob_counter = float(os.getenv("AGENT_MIN_ML_PROB_COUNTER", str(cfg.min_ml_prob_counter)))
    cfg.ml_unqualified_conf_penalty = int(os.getenv("AGENT_ML_UNQUALIFIED_CONF_PENALTY", str(cfg.ml_unqualified_conf_penalty)))
    cfg.require_ml_for_entry = os.getenv(
        "AGENT_REQUIRE_ML_FOR_ENTRY",
        "1" if cfg.require_ml_for_entry else "0",
    ).strip().lower() not in ("0", "false", "no")
    cfg.min_trend_votes = int(os.getenv("AGENT_MIN_TREND_VOTES", str(cfg.min_trend_votes)))
    cfg.ha_impulse_mult = float(os.getenv("AGENT_HA_IMPULSE_MULT", str(cfg.ha_impulse_mult)))
    cfg.max_bars_since_ha_flip = int(os.getenv("AGENT_MAX_BARS_SINCE_HA_FLIP", str(cfg.max_bars_since_ha_flip)))
    cfg.min_range20_atr = float(os.getenv("AGENT_MIN_RANGE20_ATR", str(cfg.min_range20_atr)))
    cfg.rsi_sideways_band = float(os.getenv("AGENT_RSI_SIDEWAYS_BAND", str(cfg.rsi_sideways_band)))
    cfg.require_h4_alignment = os.getenv(
        "AGENT_REQUIRE_H4_ALIGNMENT",
        "1" if cfg.require_h4_alignment else "0",
    ).strip().lower() not in ("0", "false", "no")
    cfg.require_m15_ema200_alignment = os.getenv(
        "AGENT_REQUIRE_M15_EMA200_ALIGNMENT",
        "1" if cfg.require_m15_ema200_alignment else "0",
    ).strip().lower() not in ("0", "false", "no")
    cfg.max_rsi_buy = float(os.getenv("AGENT_MAX_RSI_BUY", str(cfg.max_rsi_buy)))
    cfg.min_rsi_sell = float(os.getenv("AGENT_MIN_RSI_SELL", str(cfg.min_rsi_sell)))
    cfg.min_ema_gap = float(os.getenv("AGENT_MIN_EMA_GAP", str(cfg.min_ema_gap)))
    cfg.min_atr_ratio = float(os.getenv("AGENT_MIN_ATR_RATIO", str(cfg.min_atr_ratio)))
    cfg.max_atr_ratio = float(os.getenv("AGENT_MAX_ATR_RATIO", str(cfg.max_atr_ratio)))
    cfg.max_spread_atr_ratio = float(os.getenv("AGENT_MAX_SPREAD_ATR_RATIO", str(cfg.max_spread_atr_ratio)))
    cfg.trail_usd_trigger = float(os.getenv("AGENT_TRAIL_USD_TRIGGER", str(cfg.trail_usd_trigger)))
    cfg.trail_usd_step = float(os.getenv("AGENT_TRAIL_USD_STEP", str(cfg.trail_usd_step)))
    cfg.pattern_min_samples = int(os.getenv("AGENT_PATTERN_MIN_SAMPLES", str(cfg.pattern_min_samples)))
    cfg.allowed_hours_utc = os.getenv("AGENT_ALLOWED_HOURS_UTC", str(cfg.allowed_hours_utc))
    return cfg


def main() -> int:
    args = parse_args()
    base = Path(__file__).resolve().parents[2]
    load_env(base)
    cfg = _cfg_from_env(args)
    windows = build_rolling_windows(
        start_date=args.start_date,
        end_date=args.end_date,
        train_months=int(args.train_months),
        valid_months=int(args.valid_months),
        test_months=int(args.test_months),
        step_months=int(args.step_months),
        max_folds=int(args.max_folds),
    )
    if not windows:
        raise RuntimeError("No walk-forward folds were generated with the provided date/window settings")

    output_path = (base / args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fold_dir = output_path.parent / f"{output_path.stem}_folds"
    fold_dir.mkdir(parents=True, exist_ok=True)

    fold_summaries: List[Dict[str, Any]] = []
    pass_flags: List[bool] = []
    for idx, w in enumerate(windows, start=1):
        fold_output = fold_dir / f"fold_{idx:02d}.json"
        bt = ExpertTMV75Backtester(
            base=base,
            cfg=cfg,
            train_start_dt=w["train"]["start"],
            train_end_dt=w["train"]["end"],
            valid_start_dt=w["validation"]["start"],
            valid_end_dt=w["validation"]["end"],
            test_start_dt=w["test"]["start"],
            test_end_dt=w["test"]["end"],
            initial_balance=float(args.initial_balance),
            spread=float(args.spread),
            output_path=fold_output,
        )
        result = bt.run()
        valid_metrics = result["validation"]["metrics"]
        test_metrics = result["metrics"]
        fold_pass = _passes_oos(test_metrics, min_pf=float(args.min_pf), max_dd=float(args.max_dd))
        pass_flags.append(fold_pass)
        fold_summaries.append(
            {
                "fold": idx,
                "windows": {
                    "train": result["training_period"],
                    "validation": result["validation_period"],
                    "test": result["period"],
                },
                "validation_metrics": valid_metrics,
                "test_metrics": test_metrics,
                "oos_pass": fold_pass,
                "fold_output": str(fold_output),
            }
        )
        print(
            "Fold {idx}: test trades={trades} pf={pf:.2f} ret={ret:.2f}% dd={dd:.2f}% pass={passed}".format(
                idx=idx,
                trades=int(test_metrics.get("total_trades", 0)),
                pf=float(test_metrics.get("profit_factor", 0.0)),
                ret=float(test_metrics.get("return_pct", 0.0)),
                dd=float(test_metrics.get("max_drawdown_pct", 0.0)),
                passed=fold_pass,
            )
        )

    summary = {
        "folds_total": len(fold_summaries),
        "folds_passed": int(sum(1 for x in pass_flags if x)),
        "best_consecutive_passes": int(_max_consecutive_true(pass_flags)),
        "go_live": bool(_max_consecutive_true(pass_flags) >= 3),
        "acceptance_thresholds": {
            "profit_factor_min": float(args.min_pf),
            "return_pct_min": 0.0,
            "max_drawdown_pct_max": float(args.max_dd),
            "min_consecutive_oos_passes": 3,
        },
        "avg_test_profit_factor": float(sum(float(f["test_metrics"]["profit_factor"]) for f in fold_summaries) / len(fold_summaries)),
        "avg_test_return_pct": float(sum(float(f["test_metrics"]["return_pct"]) for f in fold_summaries) / len(fold_summaries)),
        "avg_test_max_dd_pct": float(sum(float(f["test_metrics"]["max_drawdown_pct"]) for f in fold_summaries) / len(fold_summaries)),
    }

    payload = {
        "strategy": "expert_tm_v75_agent",
        "symbol": cfg.symbol,
        "generated_at": datetime.now(UTC).isoformat(),
        "config": asdict(cfg),
        "walk_forward": {
            "start_date": args.start_date,
            "end_date": args.end_date,
            "train_months": int(args.train_months),
            "valid_months": int(args.valid_months),
            "test_months": int(args.test_months),
            "step_months": int(args.step_months),
        },
        "summary": summary,
        "folds": fold_summaries,
    }
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Walk-forward completed. Output: {output_path}")
    print(
        "Summary: folds={folds} passed={passed} best_streak={streak} go_live={go}".format(
            folds=summary["folds_total"],
            passed=summary["folds_passed"],
            streak=summary["best_consecutive_passes"],
            go=summary["go_live"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
