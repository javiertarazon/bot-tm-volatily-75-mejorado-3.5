"""
Diagnóstico de señal en vivo para TM_VOLATILITY_75
Analiza EXACTAMENTE las mismas condiciones que live_trader_heikin_ashi.py
y muestra en qué paso está fallando.
"""
import sys, os, json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent

# ── credenciales ──
def _load_env(root):
    for name in [".env", "CREDENCIALES_DEMO.env", "CREDENCIALES_DEMO.local.env"]:
        p = root / name
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_load_env(ROOT)

import numpy as np
import MetaTrader5 as mt5

UTC = timezone.utc
SYMBOL = "TM_VOLATILITY_75"
M15_SECONDS = 15 * 60
CONFIRM_BARS = 3

# ── Funciones HA ──
def heikin_ashi(o, h, l, c):
    hc = (o + h + l + c) / 4.0
    ho = np.zeros_like(o)
    ho[0] = (o[0] + c[0]) / 2.0
    for i in range(1, len(o)):
        ho[i] = (ho[i-1] + hc[i-1]) / 2.0
    return ho, hc

def ha_color(ho, hc):
    return np.where(hc >= ho, "bull", "bear")

def ema(arr, n):
    out = np.full_like(arr, np.nan, dtype=np.float64)
    k = 2.0 / (n + 1)
    start = n - 1
    if start >= len(arr):
        return out
    out[start] = np.mean(arr[:n])
    for i in range(start + 1, len(arr)):
        out[i] = arr[i] * k + out[i-1] * (1 - k)
    return out

def rsi_fn(arr, period=14):
    out = np.full_like(arr, np.nan, dtype=np.float64)
    if len(arr) < period + 1:
        return out
    deltas = np.diff(arr)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    for i in range(period, len(arr)):
        j = i - 1
        avg_gain = (avg_gain * (period - 1) + gains[j]) / period
        avg_loss = (avg_loss * (period - 1) + losses[j]) / period
        rs = avg_gain / avg_loss if avg_loss != 0 else 1e9
        out[i] = 100 - 100 / (1 + rs)
    return out

def get_rates(sym, tf, count):
    r = mt5.copy_rates_from_pos(sym, tf, 0, count)
    if r is None or len(r) == 0:
        return None
    return r

def sep(label=""):
    print(f"\n{'─'*55}")
    if label:
        print(f"  {label}")
    print(f"{'─'*55}")

# ── INICIO ──
MT5_LOGIN  = os.environ.get("MT5_LOGIN") or os.environ.get("DERIV_LOGIN", "")
MT5_PASS   = os.environ.get("MT5_PASSWORD") or os.environ.get("DERIV_PASSWORD", "")
MT5_SERVER = os.environ.get("MT5_SERVER") or os.environ.get("DERIV_SERVER", "")
MT5_PATH   = os.environ.get("MT5_PATH", "").strip()

kwargs = {}
if MT5_PATH:
    kwargs["path"] = MT5_PATH

ok = False
if MT5_LOGIN and MT5_PASS and MT5_SERVER:
    ok = mt5.initialize(login=int(MT5_LOGIN), password=MT5_PASS, server=MT5_SERVER, **kwargs)
    if not ok:
        print(f"Intento con credenciales fallido: {mt5.last_error()}, intentando sin credenciales...")
if not ok:
    ok = mt5.initialize(**kwargs)
if not ok:
    print("ERROR: No se pudo conectar a MT5:", mt5.last_error())
    sys.exit(1)

# Seleccionar símbolo
mt5.symbol_select(SYMBOL, True)

acc = mt5.account_info()
print(f"MT5 conectado. Cuenta: {acc.login if acc else '?'} | Servidor: {acc.server if acc else '?'}")
now_utc = datetime.now(UTC)
print(f"Hora actual UTC: {now_utc.strftime('%Y-%m-%d %H:%M:%S')}")

# ── Info del símbolo ──
si = mt5.symbol_info(SYMBOL)
if si is None:
    print(f"ERROR: symbol_info None para {SYMBOL}")
    mt5.shutdown(); sys.exit(1)

point = float(si.point or 0.0001)
pip   = point * 10.0
print(f"Symbol: {SYMBOL} | point={point} | pip={pip} | digits={si.digits}")

# Params baseline
P = {
    "min_space_pips":   4.0,
    "sl_buffer_pips":   2.0,
    "rr_target":        2.4,
    "min_rr":           0.8,
    "sl_lookback_m15":  3,
    "rsi_long_max":     78.0,
    "rsi_short_min":    30.0,
    "max_gap_pips_m5":  3.0,
    "max_hold_m5_bars": 72,
}

# ── Cargar datos ──
r15 = get_rates(SYMBOL, mt5.TIMEFRAME_M15, 300)
r4  = get_rates(SYMBOL, mt5.TIMEFRAME_H4, 300)
r5  = get_rates(SYMBOL, mt5.TIMEFRAME_M5, 100)

if r15 is None or r4 is None or r5 is None:
    print("ERROR: No se pudieron cargar datos"); mt5.shutdown(); sys.exit(1)

t15 = r15["time"].astype(np.int64)
o15 = r15["open"].astype(np.float64)
h15 = r15["high"].astype(np.float64)
l15 = r15["low"].astype(np.float64)
c15 = r15["close"].astype(np.float64)
ho15, hc15 = heikin_ashi(o15, h15, l15, c15)
col15 = ha_color(ho15, hc15)
e20_15 = ema(c15, 20)
rsi15  = rsi_fn(c15, 14)

t4  = r4["time"].astype(np.int64)
c4  = r4["close"].astype(np.float64)
e200_4 = ema(c4, 200)
e50_4  = ema(c4, 50)

t5  = r5["time"].astype(np.int64)
o5  = r5["open"].astype(np.float64)
h5  = r5["high"].astype(np.float64)
l5  = r5["low"].astype(np.float64)
c5  = r5["close"].astype(np.float64)
ho5, hc5 = heikin_ashi(o5, h5, l5, c5)
col5 = ha_color(ho5, hc5)

# ──────────────────────────────────────────
sep("PASO 1: TENDENCIA H4 (EMA200)")
i4 = len(t4) - 1
ema200_val = float(e200_4[i4]) if not np.isnan(e200_4[i4]) else float(e50_4[i4])
c4_last    = float(c4[i4])
trend_bull = c4_last > ema200_val
trend_bear = c4_last < ema200_val
h4_ts      = datetime.fromtimestamp(int(t4[i4]), UTC)
print(f"  H4 ultima barra: {h4_ts.strftime('%Y-%m-%d %H:%M')} UTC")
print(f"  Cierre H4:       {c4_last:.5f}")
print(f"  EMA200 H4:       {ema200_val:.5f}")
print(f"  Tendencia:       {'BULL (>EMA200)' if trend_bull else 'BEAR (<EMA200)' if trend_bear else 'NEUTRAL'}")
status_h4 = "OK-BUY" if trend_bull else "OK-SELL" if trend_bear else "FAIL"
print(f"  Estado:          [{status_h4}]")

# ──────────────────────────────────────────
sep("PASO 2: FLIP HA en M15 (ultima barra cerrada)")
i15_curr = len(t15) - 2   # cerrada
i15_prev = len(t15) - 3   # anterior
prev_col = str(col15[i15_prev])
curr_col = str(col15[i15_curr])

ts_prev  = datetime.fromtimestamp(int(t15[i15_prev]), UTC)
ts_curr  = datetime.fromtimestamp(int(t15[i15_curr]), UTC)
ts_live  = datetime.fromtimestamp(int(t15[-1]), UTC)  # barra en formacion

print(f"  Barra M15 anterior cerrada (i-2):  {ts_prev.strftime('%H:%M')} UTC → HA={prev_col.upper()}")
print(f"  Barra M15 ultima cerrada   (i-1):  {ts_curr.strftime('%H:%M')} UTC → HA={curr_col.upper()}")
print(f"  Barra M15 en formacion     (live): {ts_live.strftime('%H:%M')} UTC")

# FLIP?
flip_bull = (prev_col == "bear" and curr_col == "bull" and trend_bull)
flip_bear = (prev_col == "bull" and curr_col == "bear" and trend_bear)
side = "BUY" if flip_bull else "SELL" if flip_bear else "NONE"

flip_raw = (prev_col == "bear" and curr_col == "bull") or (prev_col == "bull" and curr_col == "bear")
print(f"  Flip de color:   {'SI' if flip_raw else 'NO'}")
print(f"  Flip+Tendencia:  {side}")

# Mostrar últimas 5 velas M15 HA
print(f"\n  Últimas 5 velas M15 HA:")
for idx in range(len(t15)-5, len(t15)):
    ts_ = datetime.fromtimestamp(int(t15[idx]), UTC)
    mark = " << cerrada" if idx == i15_curr else " << live" if idx == len(t15)-1 else ""
    print(f"    {ts_.strftime('%H:%M')} | HA={col15[idx].upper():4s} | O={ho15[idx]:.4f} C={hc15[idx]:.4f}{mark}")

# ──────────────────────────────────────────
if side == "NONE":
    sep("SEÑAL BLOQUEADA")
    print(f"  No hay flip M15 + tendencia H4 alineada.")
    print(f"  HA M15 actual: {curr_col.upper()} | Tendencia H4: {'BULL' if trend_bull else 'BEAR'}")
    
    # Buscar si hubo flip reciente en barras anteriores
    print(f"\n  [INFO] Últimos 10 cambios de color en M15:")
    flips_found = 0
    for idx in range(len(t15)-10, len(t15)-1):
        if col15[idx] != col15[idx+1]:
            ts_ = datetime.fromtimestamp(int(t15[idx+1]), UTC)
            print(f"    → Flip en {ts_.strftime('%Y-%m-%d %H:%M')} UTC: {col15[idx].upper()} → {col15[idx+1].upper()}")
            flips_found += 1
    if flips_found == 0:
        print("    No hubo flips en las últimas 10 barras M15")
    
    mt5.shutdown(); sys.exit(0)

# ──────────────────────────────────────────
sep(f"PASO 3: FILTROS RSI + EMA20 en M15 (señal={side})")
rs = float(rsi15[i15_curr])
e20_val = float(e20_15[i15_curr])
print(f"  RSI14 M15:  {rs:.1f}")
print(f"  EMA20 M15:  {e20_val:.4f}")
print(f"  Cierre M15: {c15[i15_curr]:.4f}")

rsi_ok = True
if side == "BUY" and rs > P["rsi_long_max"]:
    print(f"  [FALLO] RSI {rs:.1f} > {P['rsi_long_max']} (sobrecompra, filtrado)")
    rsi_ok = False
elif side == "SELL" and rs < P["rsi_short_min"]:
    print(f"  [FALLO] RSI {rs:.1f} < {P['rsi_short_min']} (sobreventa, filtrado)")
    rsi_ok = False
else:
    print(f"  RSI: [OK]")

ema20_ok = True
if side == "BUY" and c15[i15_curr] < e20_val:
    print(f"  [FALLO] EMA20: cierre {c15[i15_curr]:.4f} < EMA20 {e20_val:.4f}")
    ema20_ok = False
elif side == "SELL" and c15[i15_curr] > e20_val:
    print(f"  [FALLO] EMA20: cierre {c15[i15_curr]:.4f} > EMA20 {e20_val:.4f}")
    ema20_ok = False
else:
    print(f"  EMA20: [OK]")

# ──────────────────────────────────────────
sep("PASO 4: SPACE PIPS (room hacia high/low del día)")
now_ts = int(now_utc.timestamp())
day_start_ts = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
last_m15_close_ts = int(t15[-2])
day_mask_idx = list(np.where((t15 >= day_start_ts) & (t15 <= last_m15_close_ts))[0])

if len(day_mask_idx) == 0:
    print(f"  [FALLO] No hay barras del día en M15 (day_start_ts={day_start_ts})")
    space_ok = False
else:
    day_high = float(np.max(h15[day_mask_idx]))
    day_low  = float(np.min(l15[day_mask_idx]))
    if side == "BUY":
        space_pips = (day_high - c15[i15_curr]) / pip
    else:
        space_pips = (c15[i15_curr] - day_low) / pip
    print(f"  Día high:      {day_high:.4f}")
    print(f"  Día low:       {day_low:.4f}")
    print(f"  Cierre M15:    {c15[i15_curr]:.4f}")
    print(f"  Space pips:    {space_pips:.1f} (minimo={P['min_space_pips']})")
    space_ok = space_pips >= P["min_space_pips"]
    print(f"  Estado:        {'[OK]' if space_ok else '[FALLO] espacio insuficiente'}")

# ──────────────────────────────────────────
sep("PASO 5: CONFIRMACION 3xM5")
sig_close_ts = int(last_m15_close_ts) + M15_SECONDS
print(f"  M15 ultima cerrada ts:   {datetime.fromtimestamp(last_m15_close_ts, UTC).strftime('%H:%M:%S')} UTC")
print(f"  Inicio esperado M5 (#1): {datetime.fromtimestamp(sig_close_ts, UTC).strftime('%H:%M:%S')} UTC")
print(f"  Hora actual:             {now_utc.strftime('%H:%M:%S')} UTC")

print(f"\n  Últimas 15 velas M5 disponibles:")
start_show = max(0, len(t5)-15)
for idx in range(start_show, len(t5)):
    ts_ = datetime.fromtimestamp(int(t5[idx]), UTC)
    is_match = int(t5[idx]) == sig_close_ts
    mark = " << [INICIO CONF]" if is_match else ""
    print(f"    {ts_.strftime('%H:%M:%S')} | HA={col5[idx].upper():4s} | O={ho5[idx]:.4f} C={hc5[idx]:.4f}{mark}")

k = int(np.searchsorted(t5, sig_close_ts, side="left"))
print(f"\n  searchsorted k={k} (len(t5)={len(t5)})")

if k >= len(t5):
    print(f"  [FALLO] sig_close_ts={sig_close_ts} está DESPUÉS del último M5 disponible")
    print(f"          Última barra M5: {datetime.fromtimestamp(int(t5[-1]), UTC).strftime('%H:%M:%S')} UTC")
    m5_ok = False
elif int(t5[k]) != sig_close_ts:
    print(f"  [FALLO] Timestamp no alineado:")
    print(f"          Esperado: {sig_close_ts} → {datetime.fromtimestamp(sig_close_ts, UTC).strftime('%H:%M:%S')} UTC")
    print(f"          Encontrado: {int(t5[k])} → {datetime.fromtimestamp(int(t5[k]), UTC).strftime('%H:%M:%S')} UTC")
    print(f"          Diferencia: {int(t5[k]) - sig_close_ts} segundos")
    m5_ok = False
elif k + CONFIRM_BARS - 1 >= len(t5):
    bars_available = len(t5) - k
    print(f"  [FALLO] Solo {bars_available}/{CONFIRM_BARS} barras M5 disponibles desde sig_close_ts")
    if bars_available > 0:
        print(f"  Barras disponibles:")
        for j in range(bars_available):
            ts_ = datetime.fromtimestamp(int(t5[k+j]), UTC)
            print(f"    [{j+1}] {ts_.strftime('%H:%M:%S')} | HA={col5[k+j].upper()}")
    m5_ok = False
else:
    expected = "bull" if side == "BUY" else "bear"
    colors_3m5 = [str(col5[k + j]) for j in range(CONFIRM_BARS)]
    ok_confirm = (colors_3m5.count(expected) >= 2) and (colors_3m5[-1] == expected)
    print(f"  M5 barras de confirmación ({expected.upper()} esperado):")
    for j in range(CONFIRM_BARS):
        ts_ = datetime.fromtimestamp(int(t5[k+j]), UTC)
        match = "[OK]" if str(col5[k+j]) == expected else "[FALLO]"
        print(f"    [{j+1}] {ts_.strftime('%H:%M:%S')} | HA={col5[k+j].upper():4s} {match}")
    print(f"  Confirmación: {'[OK]' if ok_confirm else '[FALLO]'} (≥2 {expected} + última={expected})")

    # Gap check
    gap_ok = True
    for j in range(1, CONFIRM_BARS):
        gap = abs(float(o5[k+j]) - float(c5[k+j-1])) / pip
        if gap > P["max_gap_pips_m5"]:
            print(f"  [FALLO] Gap M5 excesivo en barra {j}: {gap:.1f} pips > {P['max_gap_pips_m5']}")
            gap_ok = False
    if gap_ok:
        print(f"  Gaps M5: [OK]")
    m5_ok = ok_confirm and gap_ok

# ──────────────────────────────────────────
sep("RESUMEN DIAGNÓSTICO")
print(f"  Señal detectada: {side}")
checks = [
    ("H4 EMA200 tendencia",    status_h4 != "FAIL"),
    ("M15 flip + alineacion",  side != "NONE"),
    ("RSI M15",                rsi_ok),
    ("EMA20 M15",              ema20_ok),
    ("Space pips",             space_ok if 'space_ok' in dir() else False),
    ("3xM5 confirmacion",      m5_ok if 'm5_ok' in dir() else False),
]
all_ok = True
for name, ok in checks:
    status = "[OK]  " if ok else "[FALLO]"
    if not ok:
        all_ok = False
    print(f"  {status}  {name}")

if all_ok:
    print(f"\n  SEÑAL COMPLETA VALIDA → bot DEBERÍA haber entrado")
    print(f"  Revisar si el bot está corriendo y el log tiene errores de orden")
else:
    print(f"\n  CONDICION(ES) QUE ESTÁN BLOQUEANDO LA SEÑAL MARCADAS ARRIBA ^")

mt5.shutdown()
print("\nDiagnóstico completado.")
