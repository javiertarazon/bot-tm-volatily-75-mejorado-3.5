#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Optuna Multi-Objetivo para ForexHeikinAshiMTBacktester
=======================================================
Objetivos: maximizar trades + PnL + win_rate (Frente de Pareto NSGA-II)

Fases:
  --phase params    → optimiza los 9 parámetros de estrategia
  --phase hyper     → optimiza risk_per_trade con mejores params de fase 1
  --phase both      → ejecuta primero params, luego hyper

Uso:
  python bots/optuna_optimizer_mt.py \
    --symbol GBPUSD \
    --train-start 2024-10-24 --train-end 2025-03-31 \
    --valid-start 2025-04-01 --valid-end 2025-08-31 \
    --test-start  2025-09-01 --test-end   2026-02-27 \
    --n-trials 300 --phase both \
    --output bots/resultados/parametros_aprobados/optuna_GBPUSD.json
"""

import sys, os, json, argparse, logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
import copy

# ── paths ──────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
BOTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(BOTS_DIR))

# ── credenciales (misma lógica que load_env del backtest) ──────────────────
def _load_env(base: Path) -> None:
    for p in [base / ".env", base / "CREDENCIALES_DEMO.local.env", base / "CREDENCIALES_DEMO.env"]:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and v and k not in os.environ:
                os.environ[k] = v

_load_env(ROOT)

# ── optuna ─────────────────────────────────────────────────────────────────
try:
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    OPTUNA_OK = True
except ImportError:
    print("ERROR: optuna no instalado. Ejecutar: pip install optuna")
    sys.exit(1)

# ── MT5 + estrategia ───────────────────────────────────────────────────────
import MetaTrader5 as mt5

from backtest_forex_heikin_ashi_mt import (
    ForexHeikinAshiMTBacktester,
    StrategyCfg,
)

UTC = timezone.utc
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ── rangos de parámetros para la búsqueda ──────────────────────────────────
PARAM_RANGES_M15_M5 = {
    "min_space_pips":   {"type": "float", "low": 0.5,  "high": 20.0,  "step": 0.5},
    "sl_buffer_pips":   {"type": "float", "low": 1.0,  "high": 10.0,  "step": 0.5},
    "rr_target":        {"type": "float", "low": 1.0,  "high": 3.5,   "step": 0.1},
    "min_rr":           {"type": "float", "low": 0.7,  "high": 1.6,   "step": 0.1},
    "sl_lookback_m15":  {"type": "int",   "low": 2,    "high": 6},
    "rsi_long_max":     {"type": "float", "low": 60.0, "high": 85.0,  "step": 5.0},
    "rsi_short_min":    {"type": "float", "low": 15.0, "high": 40.0,  "step": 5.0},
    "max_gap_pips_m5":  {"type": "float", "low": 0.5,  "high": 15.0,  "step": 0.5},
    "max_hold_m5_bars": {"type": "int",   "low": 36,   "high": 288,   "step": 36},
}

HYPER_RANGES = {
    "risk_per_trade":   {"type": "float", "low": 0.002, "high": 0.025, "step": 0.001},
}


def suggest_params(trial: "optuna.Trial", ranges: Dict) -> Dict[str, Any]:
    """Sugiere los valores de parámetros desde el trial."""
    params = {}
    for name, cfg in ranges.items():
        if cfg["type"] == "float":
            kwargs = {"low": cfg["low"], "high": cfg["high"]}
            if "step" in cfg:
                kwargs["step"] = cfg["step"]
            params[name] = trial.suggest_float(name, **kwargs)
        else:
            kwargs = {"low": cfg["low"], "high": cfg["high"]}
            if "step" in cfg:
                kwargs["step"] = cfg["step"]
            params[name] = trial.suggest_int(name, **kwargs)
    return params


def build_backtester(symbol: str, base_cfg_kw: Dict, override: Dict) -> ForexHeikinAshiMTBacktester:
    """Construye un backtester con la config base y parámetros sobreescritos."""
    cfg_kw = {**base_cfg_kw, **override}
    cfg = StrategyCfg(**cfg_kw)
    return ForexHeikinAshiMTBacktester(cfg, initial_balance=base_cfg_kw.get("initial_balance", 10000.0))


class OptunaOptimizer:
    def __init__(
        self,
        symbol: str,
        train_start: datetime,
        train_end: datetime,
        valid_start: datetime,
        valid_end: datetime,
        test_start: datetime,
        test_end: datetime,
        base_cfg_kw: Dict,
        initial_balance: float = 10_000.0,
        n_trials: int = 200,
        min_trades: int = 5,
        seed: int = 42,
    ):
        self.symbol = symbol
        self.train_start = train_start
        self.train_end   = train_end
        self.valid_start = valid_start
        self.valid_end   = valid_end
        self.test_start  = test_start
        self.test_end    = test_end
        self.base_cfg_kw = {**base_cfg_kw, "symbol": symbol}
        self.initial_balance = initial_balance
        self.n_trials = n_trials
        self.min_trades = min_trades
        self.seed = seed

        # cache de backtester (reutiliza los caches de MT5 dentro del proceso)
        self._bt_cache: Dict[str, ForexHeikinAshiMTBacktester] = {}

    def _get_bt(self, override: Dict) -> ForexHeikinAshiMTBacktester:
        key = json.dumps(override, sort_keys=True)
        if key not in self._bt_cache:
            cfg_kw = {k: v for k, v in self.base_cfg_kw.items() if k != "initial_balance"}
            cfg_kw.update(override)
            cfg = StrategyCfg(**cfg_kw)
            self._bt_cache[key] = ForexHeikinAshiMTBacktester(cfg, self.initial_balance)
        return self._bt_cache[key]

    def _eval(self, bt: ForexHeikinAshiMTBacktester, override: Dict, start: datetime, end: datetime) -> Dict:
        return bt._simulate_window(start, end, override)

    # ------------------------------------------------------------------
    # FASE 1: optimización de parámetros de estrategia
    # ------------------------------------------------------------------
    def optimize_params(self) -> Dict[str, Any]:
        log.info(f"[{self.symbol}] Fase 1 - parametros ({self.n_trials} trials)...")

        sampler = optuna.samplers.NSGAIISampler(seed=self.seed)
        study = optuna.create_study(
            study_name=f"params_{self.symbol}",
            directions=["maximize", "maximize", "maximize"],
            sampler=sampler,
        )

        def objective(trial: optuna.Trial):
            params = suggest_params(trial, PARAM_RANGES_M15_M5)
            try:
                bt = self._get_bt(params)
                result_train = self._eval(bt, params, self.train_start, self.train_end)
                m_train = result_train["metrics"]
                n_trades = int(m_train["total_trades"])
                if n_trades < self.min_trades:
                    return 0.0, -9999.0, 0.0
                pnl   = float(m_train["total_pnl"])
                wr    = float(m_train["win_rate"])
                return float(n_trades), pnl, wr
            except Exception as e:
                log.warning(f"Trial {trial.number} error: {e}")
                return 0.0, -9999.0, 0.0

        study.optimize(objective, n_trials=self.n_trials, show_progress_bar=False)

        # extraer frente de Pareto
        pareto = study.best_trials
        log.info(f"  Pareto front: {len(pareto)} soluciones")

        # seleccionar mejor compromise: normalizar + puntuar por suma ponderada
        best_trial = self._pick_best_compromise(pareto)
        best_params = suggest_params(best_trial, PARAM_RANGES_M15_M5)

        # evaluar en validación y test con mejores params
        bt = self._get_bt(best_params)
        r_train = self._eval(bt, best_params, self.train_start, self.train_end)
        r_valid = self._eval(bt, best_params, self.valid_start, self.valid_end)
        r_test  = self._eval(bt, best_params, self.test_start,  self.test_end)

        result = {
            "phase": "params",
            "symbol": self.symbol,
            "n_trials": self.n_trials,
            "pareto_size": len(pareto),
            "best_params": best_params,
            "train_metrics": r_train["metrics"],
            "valid_metrics": r_valid["metrics"],
            "test_metrics":  r_test["metrics"],
            "all_pareto": [
                {
                    "params": {k: t.params[k] for k in PARAM_RANGES_M15_M5},
                    "objectives": {"n_trades": t.values[0], "total_pnl": t.values[1], "win_rate": t.values[2]},
                }
                for t in pareto
            ],
        }
        self._print_summary("Fase 1 — Params", best_params, r_train["metrics"], r_valid["metrics"], r_test["metrics"])
        return result

    # ------------------------------------------------------------------
    # FASE 2: optimización de hyperparámetros (risk_per_trade)
    # ------------------------------------------------------------------
    def optimize_hyper(self, best_params: Dict[str, Any]) -> Dict[str, Any]:
        log.info(f"[{self.symbol}] Fase 2 - hyperparametros ({self.n_trials} trials)...")

        sampler = optuna.samplers.TPESampler(seed=self.seed)
        study = optuna.create_study(
            study_name=f"hyper_{self.symbol}",
            directions=["maximize", "maximize", "maximize"],
            sampler=sampler,
        )

        def objective(trial: optuna.Trial):
            hyper = suggest_params(trial, HYPER_RANGES)
            override = {**best_params, **hyper}
            try:
                bt = self._get_bt(override)
                r_train = self._eval(bt, override, self.train_start, self.train_end)
                r_valid = self._eval(bt, override, self.valid_start, self.valid_end)
                m_t = r_train["metrics"]
                m_v = r_valid["metrics"]
                if int(m_t["total_trades"]) < self.min_trades:
                    return 0.0, -9999.0, 0.0
                # combinamos train+valid
                pnl = float(m_t["total_pnl"]) + float(m_v["total_pnl"])
                n_tr = int(m_t["total_trades"]) + int(m_v["total_trades"])
                wr = (float(m_t["win_rate"]) + float(m_v["win_rate"])) / 2.0
                return float(n_tr), pnl, wr
            except Exception as e:
                log.warning(f"Trial {trial.number} error: {e}")
                return 0.0, -9999.0, 0.0

        study.optimize(objective, n_trials=self.n_trials, show_progress_bar=False)

        pareto = study.best_trials
        best_trial = self._pick_best_compromise(pareto)
        best_hyper = suggest_params(best_trial, HYPER_RANGES)

        final_override = {**best_params, **best_hyper}

        bt = self._get_bt(final_override)
        r_train = self._eval(bt, final_override, self.train_start, self.train_end)
        r_valid = self._eval(bt, final_override, self.valid_start, self.valid_end)
        r_test  = self._eval(bt, final_override, self.test_start,  self.test_end)

        result = {
            "phase": "hyper",
            "symbol": self.symbol,
            "n_trials": self.n_trials,
            "best_hyper": best_hyper,
            "final_params": final_override,
            "train_metrics": r_train["metrics"],
            "valid_metrics": r_valid["metrics"],
            "test_metrics":  r_test["metrics"],
        }
        self._print_summary("Fase 2 — Hyper", final_override, r_train["metrics"], r_valid["metrics"], r_test["metrics"])
        return result

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _pick_best_compromise(trials: List["optuna.trial.FrozenTrial"]) -> "optuna.trial.FrozenTrial":
        """Compromiso ponderado: 40% n_trades, 40% pnl, 20% win_rate (normalizado)."""
        if not trials:
            raise ValueError("No hay trials en frente de Pareto")
        if len(trials) == 1:
            return trials[0]

        vals = [[t.values[i] for t in trials] for i in range(3)]
        def _norm(lst):
            mn, mx = min(lst), max(lst)
            rng = mx - mn
            return [((x - mn) / rng if rng > 0 else 0.5) for x in lst]

        n0 = _norm(vals[0])  # n_trades
        n1 = _norm(vals[1])  # total_pnl
        n2 = _norm(vals[2])  # win_rate

        weights = [0.40, 0.40, 0.20]
        scores = [weights[0]*n0[i] + weights[1]*n1[i] + weights[2]*n2[i] for i in range(len(trials))]
        best_idx = max(range(len(scores)), key=lambda i: scores[i])
        return trials[best_idx]

    @staticmethod
    def _print_summary(title: str, params: Dict, m_tr: Dict, m_vl: Dict, m_ts: Dict):
        print("\n" + "="*65)
        print(" " + title)
        print("="*65)
        print("  Params: " + json.dumps(params, indent=4))
        for label, m in [("TRAIN", m_tr), ("VALID", m_vl), ("TEST", m_ts)]:
            print(f"  [{label}] trades={m['total_trades']}  pnl={m['total_pnl']:.2f}"
                  f"  wr={m['win_rate']*100:.1f}%  pf={m['profit_factor']:.2f}"
                  f"  dd={m['max_drawdown_pct']:.2f}%")
        print("="*65 + "\n")


# ── CLI ────────────────────────────────────────────────────────────────────
def parse_args():
    ap = argparse.ArgumentParser(description="Optuna multi-objetivo para ForexHeikinAshiMTBacktester")
    ap.add_argument("--symbol",       default="GBPUSD")
    ap.add_argument("--train-start",  required=True)
    ap.add_argument("--train-end",    required=True)
    ap.add_argument("--valid-start",  required=True)
    ap.add_argument("--valid-end",    required=True)
    ap.add_argument("--test-start",   required=True)
    ap.add_argument("--test-end",     required=True)
    ap.add_argument("--initial-balance", type=float, default=10_000.0)
    ap.add_argument("--risk",         type=float,   default=0.005,   help="risk_per_trade base")
    ap.add_argument("--allowed-hours", default="", nargs="?", const="",
                        help="ej: 13,14,15,16,17 (omitir o dejar vacio = 24h)")
    ap.add_argument("--min-trades",   type=int,    default=5)
    ap.add_argument("--n-trials",     type=int,    default=200)
    ap.add_argument("--hyper-trials", type=int,    default=100,      help="trials para fase hyper")
    ap.add_argument("--phase",        choices=["params","hyper","both"], default="both")
    ap.add_argument("--output",       default=None, help="ruta JSON de salida")
    return ap.parse_args()


def main():
    args = parse_args()
    sym = args.symbol.upper()

    # conectar MT5
    base_cfg = StrategyCfg(
        symbol=sym,
        risk_per_trade=args.risk,
        allowed_hours_utc=args.allowed_hours,
        tf_mode="m15_m5",
    )
    log.info(f"Conectando a MT5 para {sym}...")
    login    = os.getenv("MT5_LOGIN")    or os.getenv("DERIV_LOGIN")
    password = os.getenv("MT5_PASSWORD") or os.getenv("DERIV_PASSWORD")
    server   = os.getenv("MT5_SERVER")   or os.getenv("DERIV_SERVER")
    mt5_path = os.getenv("MT5_PATH", "").strip()
    kwargs: Dict[str, Any] = {}
    if mt5_path:
        kwargs["path"] = mt5_path
    ok = False
    if login and password and server:
        ok = mt5.initialize(login=int(login), password=password, server=server, **kwargs)
    if not ok:
        ok = mt5.initialize(**kwargs)
    if not ok:
        raise RuntimeError(f"MT5 init failed: {mt5.last_error()}")
    if not mt5.symbol_select(sym, True):
        raise RuntimeError(f"symbol_select failed: {mt5.last_error()}")
    log.info("MT5 conectado OK")

    def _dt(s): return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=UTC)

    base_cfg_kw = {
        "symbol":                    sym,
        "risk_per_trade":            args.risk,
        "allowed_hours_utc":         args.allowed_hours,
        "tf_mode":                   "m15_m5",
        "min_trades_train":          args.min_trades,
        "equity_max_notional_leverage": 1.0,
    }

    optimizer = OptunaOptimizer(
        symbol          = sym,
        train_start     = _dt(args.train_start),
        train_end       = _dt(args.train_end),
        valid_start     = _dt(args.valid_start),
        valid_end       = _dt(args.valid_end),
        test_start      = _dt(args.test_start),
        test_end        = _dt(args.test_end),
        base_cfg_kw     = base_cfg_kw,
        initial_balance = args.initial_balance,
        n_trials        = args.n_trials,
        min_trades      = args.min_trades,
        seed            = 42,
    )

    combined: Dict[str, Any] = {"symbol": sym, "timestamp": datetime.now(UTC).isoformat()}
    best_params: Optional[Dict] = None

    if args.phase in ("params", "both"):
        res_params = optimizer.optimize_params()
        combined["params_phase"] = res_params
        best_params = res_params["best_params"]

    if args.phase in ("hyper", "both"):
        if best_params is None:
            raise ValueError("Para fase 'hyper' necesitas correr 'params' primero o usar --phase both")
        optimizer.n_trials = args.hyper_trials
        res_hyper = optimizer.optimize_hyper(best_params)
        combined["hyper_phase"] = res_hyper
        best_params = res_hyper["final_params"]

    combined["final_best_params"] = best_params

    # guardar
    if args.output:
        out_path = Path(args.output)
    else:
        out_dir = BOTS_DIR / "resultados" / "parametros_aprobados"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"optuna_{sym}.json"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info(f"Resultados guardados en: {out_path}")
    print(f"\n[OK] Guardado: {out_path}")

    mt5.shutdown()
    return combined


if __name__ == "__main__":
    main()
