"""
Guarda los mejores parametros por simbolo comparando quick vs standard
y persiste en parametros_aprobados/best_params_all.json
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent  # bots/runners/ -> bots/ -> project root
SCREEN_DIR = BASE / "bots" / "resultados" / "screening"
OUT_DIR    = BASE / "bots" / "resultados" / "parametros_aprobados"
OUT_DIR.mkdir(parents=True, exist_ok=True)

QUICK_FILES = {
    "GBPUSD":          SCREEN_DIR / "one_by_one_forex_gbpusd_quick.json",
    "UK100":           SCREEN_DIR / "one_by_one_index_uk100_quick.json",
    "TM_VOLATILITY_75": SCREEN_DIR / "one_by_one_synth_tmv75_quick.json",
    "BTCUSD":          SCREEN_DIR / "one_by_one_stock_btcusd_quick.json",
    "TESLA":           SCREEN_DIR / "one_by_one_stock_tesla_quick.json",
}
STD_FILES = {
    "GBPUSD":          SCREEN_DIR / "opt_std_gbpusd.json",
    "UK100":           SCREEN_DIR / "opt_std_uk100.json",
    "TM_VOLATILITY_75": SCREEN_DIR / "opt_std_tmv75.json",  # no underscore issue
    "BTCUSD":          SCREEN_DIR / "opt_std_btcusd.json",
    "TESLA":           SCREEN_DIR / "opt_std_tesla.json",
}

# Chequeo: tambien intentar con nombre sin guion bajo
for sym in list(STD_FILES.keys()):
    if not STD_FILES[sym].exists():
        alt = SCREEN_DIR / f"opt_std_{sym.lower().replace('_', '')}.json"
        if alt.exists():
            STD_FILES[sym] = alt

TYPE_MAP = {
    "GBPUSD": "forex",
    "UK100":  "indice",
    "TM_VOLATILITY_75": "sintetico",
    "BTCUSD": "cripto",
    "TESLA":  "accion",
}

best_all = {}

print(f"\n{'='*72}")
print("  DECISION FINAL: quick vs standard  (criterio: mayor backtest PnL)")
print(f"{'='*72}")
print(f"  {'Simbolo':<18} {'Modo':<10} {'Trades':>6} {'WR%':>6} {'PnL':>10} {'PF':>5} {'DD%':>6}")
print(f"  {'-'*65}")

for sym in ["GBPUSD", "UK100", "TM_VOLATILITY_75", "BTCUSD", "TESLA"]:
    q_file = QUICK_FILES[sym]
    s_file = STD_FILES[sym]

    q_data = json.loads(q_file.read_text()) if q_file.exists() else None
    s_data = json.loads(s_file.read_text()) if s_file.exists() else None

    q_bt = q_data["backtest_metrics"] if q_data else None
    s_bt = s_data["backtest_metrics"] if s_data else None

    # Eleccion: la que tenga mayor PnL en backtest (y PF >= 1.0)
    chosen = None
    mode = "—"

    if q_bt and s_bt:
        q_ok = q_bt["total_pnl"] > 0 and q_bt["profit_factor"] >= 1.0
        s_ok = s_bt["total_pnl"] > 0 and s_bt["profit_factor"] >= 1.0
        if s_ok and s_bt["total_pnl"] > q_bt["total_pnl"]:
            chosen = s_data; mode = "standard"
        elif q_ok:
            chosen = q_data; mode = "quick"
        elif s_ok:
            chosen = s_data; mode = "standard"
        else:
            # ambos negativos: tomar el menos malo
            chosen = q_data if q_bt["total_pnl"] > s_bt["total_pnl"] else s_data
            mode = "quick*" if chosen is q_data else "std*"
    elif q_bt:
        chosen = q_data; mode = "quick"
    elif s_bt:
        chosen = s_data; mode = "standard"

    if not chosen:
        print(f"  {sym:<18}  NO DATA")
        continue

    bt = chosen["backtest_metrics"]
    p  = chosen["best_params_from_train"]
    print(f"  {sym:<18} {mode:<10} {bt['total_trades']:>6}  {bt['win_rate']*100:>5.1f}% {bt['total_pnl']:>10.2f}  {bt['profit_factor']:>5.2f}  {bt['max_drawdown_pct']:>5.2f}%")

    best_all[sym] = {
        "tipo": TYPE_MAP[sym],
        "mode_selected": mode,
        "backtest_metrics": bt,
        "validation_metrics": chosen["validation_metrics"],
        "train_metrics": chosen["train_metrics"],
        "best_params": p,
        "windows": chosen.get("windows", {}),
        "config": chosen.get("config", {}),
    }

out_path = OUT_DIR / "best_params_all.json"
out_path.write_text(json.dumps(best_all, indent=2, ensure_ascii=False))
print(f"\n  Guardado en: {out_path}")

# Tabla extra: params de cada ganador
print(f"\n  {'='*72}")
print("  PARAMETROS GANADORES")
print(f"  {'='*72}")
for sym, d in best_all.items():
    p = d["best_params"]
    print(f"\n  [{sym}] modo={d['mode_selected']}")
    print(f"    min_space_pips={p['min_space_pips']}  sl_buffer={p['sl_buffer_pips']}  rr_target={p['rr_target']}  min_rr={p['min_rr']}")
    print(f"    sl_lookback={p['sl_lookback_m15']}  rsi_max={p['rsi_long_max']}  rsi_min={p['rsi_short_min']}  gap={p['max_gap_pips_m5']}  hold={p['max_hold_m5_bars']}")
