"""
Actualiza best_params_all.json con los resultados Optuna (entrada adicional, no reemplaza)
Guarda comparativa final en best_params_with_optuna.json
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent
PARAMS_DIR = BASE / "bots" / "resultados" / "parametros_aprobados"

def load(f):
    p = PARAMS_DIR / f
    return json.loads(p.read_text()) if p.exists() else {}

baseline = load("best_params_all.json")
gbpusd_optuna = load("optuna_GBPUSD.json")
tmv75_optuna  = load("optuna_TM_VOLATILITY_75.json")

# Para GBPUSD: Optuna mejora (PF 2.68 >> baseline 1.13 en test)
# Para TM_VOL75: Optuna (PF 1.37) vs baseline standard (PF 2.47) → mantener baseline
# Guardamos ambas versiones para referencia

def extract_optuna_entry(optuna_data, risk_conservative=True):
    """Extrae la mejor entrada del resultado Optuna."""
    if not optuna_data:
        return None
    phase = "params_phase" if risk_conservative else "hyper_phase"
    ph = optuna_data.get(phase) or optuna_data.get("params_phase", {})
    if not ph:
        return None
    params = ph.get("best_params") or optuna_data.get("final_best_params", {})
    # si risk_conservative, forzar risk=0.5%
    if risk_conservative:
        params = {k: v for k, v in params.items() if k != "risk_per_trade"}
    return {
        "source": "optuna_multi_objective",
        "n_trials": ph.get("n_trials"),
        "pareto_size": ph.get("pareto_size"),
        "best_params": params,
        "train_metrics": ph.get("train_metrics"),
        "valid_metrics": ph.get("valid_metrics"),
        "test_metrics":  ph.get("test_metrics"),
    }

# Construir documento comparativo
combined = {}
for sym in baseline:
    combined[sym] = {
        "baseline": baseline[sym],
        "optuna": None,
    }

# GBPUSD: agregar optuna
if gbpusd_optuna:
    combined.setdefault("GBPUSD", {})["optuna"] = extract_optuna_entry(gbpusd_optuna, risk_conservative=True)
    combined["GBPUSD"]["recommendation"] = (
        "OPTUNA — PF 2.68 en test vs 1.13 baseline. Usar params Optuna con risk=0.5%"
    )

# TM_VOL75: agregar optuna pero mantener baseline como recomendado
if tmv75_optuna:
    combined.setdefault("TM_VOLATILITY_75", {})["optuna"] = extract_optuna_entry(tmv75_optuna, risk_conservative=True)
    combined["TM_VOLATILITY_75"]["recommendation"] = (
        "BASELINE — PF 2.47 estándar > PF 1.37 Optuna. Mantener params de grid search standard."
    )

out_path = PARAMS_DIR / "best_params_with_optuna.json"
out_path.write_text(json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Guardado: {out_path}")

# Resumen en consola
print("\n=== DECISION FINAL ===")
for sym in ["GBPUSD", "TM_VOLATILITY_75"]:
    entry = combined.get(sym, {})
    rec = entry.get("recommendation", "")
    print(f"\n  {sym}: {rec}")
    opt = entry.get("optuna")
    if opt:
        tm = opt.get("test_metrics") or {}
        print(f"    Optuna TEST: trades={tm.get('total_trades','?')}  "
              f"pnl={tm.get('total_pnl',0):.0f}  "
              f"pf={tm.get('profit_factor',0):.2f}  "
              f"wr={tm.get('win_rate',0)*100:.0f}%  "
              f"dd={tm.get('max_drawdown_pct',0):.1f}%")
        if opt.get("best_params"):
            print(f"    Params: {json.dumps(opt['best_params'])}")
