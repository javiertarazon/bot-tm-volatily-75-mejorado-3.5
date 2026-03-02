"""
Compara resultados Optuna vs baseline para GBPUSD y TM_VOLATILITY_75
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent  # project root
PARAMS_DIR = BASE / "bots" / "resultados" / "parametros_aprobados"

def load(f):
    p = PARAMS_DIR / f
    return json.loads(p.read_text()) if p.exists() else None

baseline = load("best_params_all.json") or {}
gbpusd_optuna = load("optuna_GBPUSD.json")
tmv75_optuna  = load("optuna_TM_VOLATILITY_75.json")

SYMBOLS = ["GBPUSD", "TM_VOLATILITY_75"]
OPTUNA  = {"GBPUSD": gbpusd_optuna, "TM_VOLATILITY_75": tmv75_optuna}

header = f"{'Campo':<22} {'Baseline':>12} {'Optuna Params':>14} {'Optuna+Hyper':>14}"
sep    = "-" * 65

def fmt_m(m, risk=None):
    if not m: return "N/A"
    r = ""
    if risk: r = f"  risk={risk:.3f}"
    return (f"trades={m.get('total_trades',0)}  pnl={m.get('total_pnl',0):.0f}"
            f"  wr={m.get('win_rate',0)*100:.0f}%  pf={m.get('profit_factor',0):.2f}"
            f"  dd={m.get('max_drawdown_pct',0):.1f}%" + r)

for sym in SYMBOLS:
    print(f"\n{'='*65}")
    print(f"  {sym}")
    print("="*65)

    base_entry = baseline.get(sym, {})
    opt = OPTUNA.get(sym)
    if not opt:
        print("  [!] No hay resultado Optuna todavia")
        continue

    params_ph = opt.get("params_phase", {})
    hyper_ph  = opt.get("hyper_phase", {})

    base_risk = base_entry.get("risk_per_trade", 0.005)
    
    print(f"  BASELINE (grid search, risk={base_risk:.3f}):")
    print(f"    params: {json.dumps(base_entry.get('params',{}), indent=6)}")
    bm = base_entry.get("test_metrics") or base_entry.get("validation_metrics") or {}
    if bm:
        print(f"    TEST: {fmt_m(bm)}")

    if params_ph:
        print(f"\n  OPTUNA FASE 1 - PARAMS (risk=0.005):")
        print(f"    params: {json.dumps(params_ph.get('best_params',{}), indent=6)}")
        print(f"    TRAIN: {fmt_m(params_ph.get('train_metrics'))}")
        print(f"    VALID: {fmt_m(params_ph.get('valid_metrics'))}")
        print(f"    TEST:  {fmt_m(params_ph.get('test_metrics'))}")

    if hyper_ph:
        risk = hyper_ph.get("final_params",{}).get("risk_per_trade", 0.005)
        print(f"\n  OPTUNA FASE 2 - HYPER (risk={risk:.3f}):")
        print(f"    final_params: {json.dumps(hyper_ph.get('final_params',{}), indent=6)}")
        print(f"    TRAIN: {fmt_m(hyper_ph.get('train_metrics'))}")
        print(f"    VALID: {fmt_m(hyper_ph.get('valid_metrics'))}")
        print(f"    TEST:  {fmt_m(hyper_ph.get('test_metrics'))}")

print(f"\n{'='*65}")
print("RESUMEN: RECOMENDACIONES")
print("="*65)
# GBPUSD
g = OPTUNA.get("GBPUSD",{})
gp = g.get("params_phase",{}).get("test_metrics",{}) if g else {}
gh = g.get("hyper_phase",{}).get("test_metrics",{}) if g else {}
gb_entry = baseline.get("GBPUSD",{})
gb_m = gb_entry.get("test_metrics") or gb_entry.get("validation_metrics") or {}

if gp and gh:
    optuna_pnl  = float(gp.get("total_pnl", 0))
    optuna_pf   = float(gp.get("profit_factor", 0))
    base_pnl_est = float(gb_m.get("total_pnl", 0)) if gb_m else 0
    print(f"  GBPUSD:")
    print(f"    Optuna Params TEST: trades={gp.get('total_trades')} pnl={optuna_pnl:.0f} pf={optuna_pf:.2f}")
    if optuna_pf > 1.8:
        print(f"    -> Optuna mejora calidad (PF {optuna_pf:.2f} > baseline). Recomendado para trading con risk=0.5%")
    elif optuna_pf > 1.5:
        print(f"    -> Optuna comparable al baseline. OK para usar.")
    else:
        print(f"    -> Baseline puede ser mejor. Revisar manualmente.")

t = OPTUNA.get("TM_VOLATILITY_75",{})
tp = t.get("params_phase",{}).get("test_metrics",{}) if t else {}
if tp:
    print(f"\n  TM_VOLATILITY_75:")
    print(f"    Optuna Params TEST: trades={tp.get('total_trades')} pnl={tp.get('total_pnl',0):.0f} pf={tp.get('profit_factor',0):.2f}")
    print(f"    Baseline standard: trades=55 pnl=1677 pf=2.47")
    if float(tp.get("profit_factor",0)) >= 2.47:
        print(f"    -> Optuna MEJOR. Actualizar parametros.")
    else:
        print(f"    -> Baseline sigue siendo mejor (PF 2.47 > Optuna {tp.get('profit_factor',0):.2f}). Mantener baseline.")
print()
