"""
Ejecuta optimizacion standard secuencialmente para 5 simbolos estrella.
Uso: python run_opt_standard.py
"""
import subprocess, sys, os, time, json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent  # bots/runners/ -> bots/ -> project root
PY   = sys.executable

RUNS = [
    dict(symbol="GBPUSD",       train_s="2024-10-24", train_e="2025-03-31", valid_s="2025-04-01", valid_e="2025-08-31", test_s="2025-09-01", test_e="2026-02-27", hours="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23", lev="1.0"),
    dict(symbol="UK100",        train_s="2024-10-24", train_e="2025-03-31", valid_s="2025-04-01", valid_e="2025-08-31", test_s="2025-09-01", test_e="2026-02-27", hours="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23", lev="1.0"),
    dict(symbol="TM_VOLATILITY_75", train_s="2025-03-14", train_e="2025-08-31", valid_s="2025-09-01", valid_e="2025-11-30", test_s="2025-12-01", test_e="2026-02-28", hours="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23", lev="1.0"),
    dict(symbol="BTCUSD",       train_s="2025-03-14", train_e="2025-08-31", valid_s="2025-09-01", valid_e="2025-11-30", test_s="2025-12-01", test_e="2026-02-28", hours="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23", lev="1.0"),
    dict(symbol="TESLA",        train_s="2024-10-24", train_e="2025-03-31", valid_s="2025-04-01", valid_e="2025-08-31", test_s="2025-09-01", test_e="2026-02-27", hours="13,14,15,16,17,18,19,20",                                         lev="1.0"),
]

OUT_DIR = BASE / "bots" / "resultados" / "screening"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PREV = {
    "GBPUSD":         {"trades": 103, "pnl": 1349.88,  "pf": 1.64},
    "UK100":          {"trades":  92, "pnl":  605.60,  "pf": 1.37},
    "TM_VOLATILITY_75": {"trades": 47, "pnl": 982.68, "pf": 2.12},
    "BTCUSD":         {"trades":  31, "pnl":  526.27,  "pf": 1.78},
    "TESLA":          {"trades":  29, "pnl":  243.18,  "pf": 1.36},
}

results = []

for cfg in RUNS:
    sym = cfg["symbol"]
    out_json = OUT_DIR / f"opt_std_{sym.lower().replace('_','')}.json"
    
    if out_json.exists():
        print(f"[{sym}] ya existe — cargando resultado previo")
    else:
        print(f"\n{'='*60}\n[{sym}] Iniciando optimizacion standard…\n{'='*60}", flush=True)
        t0 = time.time()
        cmd = [
            PY, str(BASE / "bots" / "backtest_forex_heikin_ashi_mt.py"),
            "--symbol", sym,
            "--train-start-date", cfg["train_s"],
            "--train-end-date",   cfg["train_e"],
            "--valid-start-date", cfg["valid_s"],
            "--valid-end-date",   cfg["valid_e"],
            "--start-date",       cfg["test_s"],
            "--end-date",         cfg["test_e"],
            "--allowed-hours-utc", cfg["hours"],
            "--tune-profile",    "standard",
            "--min-trades-train", "5",
            "--tf-mode",         "m15_m5",
            "--write-dashboard", "0",
            "--equity-max-notional-leverage", cfg["lev"],
            "--output",          str(out_json),
        ]
        ret = subprocess.run(cmd, capture_output=True, text=True)
        elapsed = time.time() - t0
        if ret.returncode != 0:
            print(f"  ERROR ({elapsed:.0f}s):\n{ret.stderr[-400:]}")
            continue
        print(f"  Completado en {elapsed:.0f}s", flush=True)

    # Leer resultado
    try:
        d = json.loads(out_json.read_text())
    except Exception as e:
        print(f"  No se pudo leer JSON: {e}")
        continue

    tr = d["train_metrics"]
    vl = d["validation_metrics"]
    bt = d["backtest_metrics"]
    p  = d["best_params_from_train"]
    prev = PREV.get(sym, {})

    dt = bt["total_trades"] - prev.get("trades", 0)
    dp = bt["total_pnl"]    - prev.get("pnl", 0.0)
    results.append(dict(sym=sym, bt=bt, vl=vl, tr=tr, p=p, dt=dt, dp=dp, prev=prev))

    print(f"\n  [{sym}] RESULTADO OPTIMIZADO")
    print(f"  {'Phase':<11} {'Trades':>6} {'WR%':>6} {'PnL':>10} {'PF':>5} {'DD%':>6}")
    print(f"  {'-'*50}")
    print(f"  {'Train':<11} {tr['total_trades']:>6}  {tr['win_rate']*100:>5.1f}% {tr['total_pnl']:>10.2f}  {tr['profit_factor']:>5.2f}  {tr['max_drawdown_pct']:>5.2f}%")
    print(f"  {'Validation':<11} {vl['total_trades']:>6}  {vl['win_rate']*100:>5.1f}% {vl['total_pnl']:>10.2f}  {vl['profit_factor']:>5.2f}  {vl['max_drawdown_pct']:>5.2f}%")
    print(f"  {'Backtest':<11} {bt['total_trades']:>6}  {bt['win_rate']*100:>5.1f}% {bt['total_pnl']:>10.2f}  {bt['profit_factor']:>5.2f}  {bt['max_drawdown_pct']:>5.2f}%")
    sign_t = "+" if dt >= 0 else ""; sign_p = "+" if dp >= 0 else ""
    print(f"  vs quick:  trades {sign_t}{dt:+d}   PnL {sign_p}{dp:+.2f}")
    print(f"  Params: min_space={p['min_space_pips']}  sl_buf={p['sl_buffer_pips']}  rr={p['rr_target']}  hold={p['max_hold_m5_bars']}  rsi_max={p['rsi_long_max']}")

# Tabla resumen final
if results:
    print(f"\n{'='*70}")
    print("  RESUMEN COMPARATIVO  quick  vs  standard")
    print(f"{'='*70}")
    print(f"  {'Simbolo':<18} | {'quick':^24} | {'std opt':^24}")
    print(f"  {'':18} | {'T':>5} {'PnL':>9} {'PF':>5} | {'T':>5} {'PnL':>9} {'PF':>5} | delta T  delta PnL")
    print(f"  {'-'*80}")
    for r in results:
        bt=r["bt"]; prev=r["prev"]
        print(f"  {r['sym']:<18} | {prev['trades']:>5} {prev['pnl']:>9.0f} {prev['pf']:>5.2f} | {bt['total_trades']:>5} {bt['total_pnl']:>9.0f} {bt['profit_factor']:>5.2f} | {r['dt']:>+6}  {r['dp']:>+10.0f}")
