"""
═══════════════════════════════════════════════════════════════════════════
   ANÁLISIS INSTITUCIONAL SMC/ICT — TM_VOLATILITY_75
   ─────────────────────────────────────────────────
   5 MODOS DE ENTRADA INSTITUCIONALES:
     A) HA Flip clásico (M15 + H4 + 3×M5)
     B) Fair Value Gap / Imbalance (ICT)
     C) Order Block  (SMC)
     D) Liquidity Sweep + Reversal  (Turtle Soup)
     E) Micro-Pullback a EMA20/VWAP en tendencia fuerte
   ─────────────────────────────────────────────────
   Ejecuta la mejor oportunidad si score >= umbral.
═══════════════════════════════════════════════════════════════════════════
"""

import os, sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

ROOT = Path(__file__).resolve().parent

def _load_env(root):
    for name in [".env", "CREDENCIALES_DEMO.env", "CREDENCIALES_DEMO.local.env"]:
        p = root / name
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line: continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_load_env(ROOT)

import numpy as np
import MetaTrader5 as mt5

UTC      = timezone.utc
SYMBOL   = "TM_VOLATILITY_75"
MAGIC    = 202600001
RISK_PCT = 0.005

# ═══════════════════════════════════════════════════════════════════════════
#  MATEMATICAS
# ═══════════════════════════════════════════════════════════════════════════

def heikin_ashi(o, h, l, c):
    hc = (o + h + l + c) / 4.0
    ho = np.zeros_like(o); ho[0] = (o[0]+c[0])/2.0
    for i in range(1, len(o)): ho[i] = (ho[i-1]+hc[i-1])/2.0
    hh = np.maximum(h, np.maximum(ho, hc))
    hl = np.minimum(l, np.minimum(ho, hc))
    return ho, hc, hh, hl

def ha_color_arr(ho, hc):
    return np.where(hc >= ho, "bull", "bear")

def ema(arr, n):
    out = np.full(len(arr), np.nan)
    if n > len(arr): return out
    k = 2.0/(n+1)
    out[n-1] = np.mean(arr[:n])
    for i in range(n, len(arr)): out[i] = arr[i]*k + out[i-1]*(1-k)
    return out

def rsi_calc(arr, period=14):
    out = np.full(len(arr), np.nan)
    if len(arr) < period+1: return out
    d  = np.diff(arr.astype(np.float64))
    g  = np.where(d>0, d, 0.0); lo = np.where(d<0, -d, 0.0)
    ag = np.mean(g[:period]);   al = np.mean(lo[:period])
    for i in range(period, len(arr)):
        j = i-1
        ag = (ag*(period-1)+g[j])/period
        al = (al*(period-1)+lo[j])/period
        rs = ag/al if al!=0 else 1e9
        out[i] = 100-100/(1+rs)
    return out

def atr_calc(h, l, c, period=14):
    tr = np.zeros(len(h)); tr[0] = h[0]-l[0]
    for i in range(1, len(h)):
        tr[i] = max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1]))
    out = np.full(len(h), np.nan)
    if period <= len(tr):
        out[period-1] = np.mean(tr[:period])
        for i in range(period, len(tr)): out[i] = (out[i-1]*(period-1)+tr[i])/period
    return out

def vwap_session(h, l, c, v):
    typical = (h + l + c) / 3.0
    cv = np.cumsum(v)
    return np.cumsum(typical * v) / np.where(cv > 0, cv, 1.0)

def swing_levels(h, l, lookback=5):
    swH = np.full(len(h), np.nan); swL = np.full(len(l), np.nan)
    for i in range(lookback, len(h)-lookback):
        if all(h[i]>=h[i-j] for j in range(1,lookback+1)) and \
           all(h[i]>=h[i+j] for j in range(1,lookback+1)): swH[i] = h[i]
        if all(l[i]<=l[i-j] for j in range(1,lookback+1)) and \
           all(l[i]<=l[i+j] for j in range(1,lookback+1)): swL[i] = l[i]
    return swH, swL

def get_rates(sym, tf, count):
    r = mt5.copy_rates_from_pos(sym, tf, 0, count)
    return r if r is not None and len(r)>0 else None

def prt(label="", char="=", w=72):
    print(f"\n{char*w}")
    if label:
        pad = max(0, (w-len(label)-2)//2)
        print(f"{char*pad} {label} {char*pad}")
    print()

def ok_(m):   print(f"  [OK]     {m}")
def fail_(m): print(f"  [FALLA]  {m}")
def info_(m): print(f"  [INFO]   {m}")
def warn_(m): print(f"  [ALERTA] {m}")

# ═══════════════════════════════════════════════════════════════════════════
#  HERRAMIENTAS INSTITUCIONALES
# ═══════════════════════════════════════════════════════════════════════════

def find_fvg(h, l, c, pip, direction="bull", lookback=80) -> List[Dict]:
    """
    Fair Value Gap (Imbalance) - ICT
    Bull FVG: high[i-1] < low[i+1]  => zona vacia alcista
    Bear FVG: low[i-1]  > high[i+1] => zona vacia bajista
    Solo los NO rellenados por precio posterior.
    """
    fvgs = []; n = len(c); start = max(3, n-lookback)
    for i in range(start, n-2):
        if direction == "bull":
            gap_low = h[i-1]; gap_high = l[i+1]
            if gap_high > gap_low + pip:
                filled = any(l[j] <= gap_low for j in range(i+2, n))
                if not filled:
                    fvgs.append({"idx": i, "low": gap_low, "high": gap_high,
                                 "mid": (gap_low+gap_high)/2,
                                 "size_pips": (gap_high-gap_low)/pip})
        else:
            gap_high = l[i-1]; gap_low = h[i+1]
            if gap_high > gap_low + pip:
                filled = any(h[j] >= gap_high for j in range(i+2, n))
                if not filled:
                    fvgs.append({"idx": i, "low": gap_low, "high": gap_high,
                                 "mid": (gap_low+gap_high)/2,
                                 "size_pips": (gap_high-gap_low)/pip})
    return fvgs

def find_order_blocks(o, h, l, c, pip, direction="bull", lookback=60) -> List[Dict]:
    """
    Order Block - SMC
    Bull OB: ultima vela bajista antes de movimiento alcista impulsivo (>=3 bull).
    Bear OB: ultima vela alcista antes de movimiento bajista impulsivo (>=3 bear).
    """
    obs = []; n = len(c); start = max(4, n-lookback)
    for i in range(start, n-4):
        if direction == "bull":
            if c[i] < o[i]:                              # vela bajista
                if all(c[i+j]>o[i+j] for j in range(1,4)):  # 3 bull tras ella
                    if (c[i+3] - l[i]) > 5*pip:
                        obs.append({"idx": i, "low": l[i], "high": h[i],
                                    "mid": (l[i]+h[i])/2,
                                    "size_pips": (h[i]-l[i])/pip})
        else:
            if c[i] > o[i]:
                if all(c[i+j]<o[i+j] for j in range(1,4)):
                    if (h[i] - c[i+3]) > 5*pip:
                        obs.append({"idx": i, "low": l[i], "high": h[i],
                                    "mid": (l[i]+h[i])/2,
                                    "size_pips": (h[i]-l[i])/pip})
    return obs

def detect_liquidity_sweep(h, l, c, pip, direction="bull", lookback=40) -> Optional[Dict]:
    """
    Liquidity Sweep (Stop Hunt / Turtle Soup)
    Bull: precio barrena swing low reciente (rompe y cierra por encima) => smart money compro.
    Bear: precio barrena swing high reciente (rompe y cierra por debajo) => smart money vendio.
    """
    n = len(c); start = max(10, n-lookback)
    swH, swL = swing_levels(h, l, lookback=3)

    if direction == "bull":
        recent_lows = [(i, l[i]) for i in range(start-15, n-5) if not np.isnan(swL[i])]
        if not recent_lows: return None
        ref_idx, ref_low = max(recent_lows, key=lambda x: x[0])
        for i in range(ref_idx+2, n-1):
            if l[i] < ref_low - pip and c[i] > ref_low:
                return {"idx": i, "sweep_level": ref_low,
                        "wick_pips": (ref_low - l[i]) / pip,
                        "description": f"Barrida bajo {ref_low:.3f}, cierre={c[i]:.3f}, mecha={((ref_low-l[i])/pip):.1f}pips"}
    else:
        recent_highs = [(i, h[i]) for i in range(start-15, n-5) if not np.isnan(swH[i])]
        if not recent_highs: return None
        ref_idx, ref_high = max(recent_highs, key=lambda x: x[0])
        for i in range(ref_idx+2, n-1):
            if h[i] > ref_high + pip and c[i] < ref_high:
                return {"idx": i, "sweep_level": ref_high,
                        "wick_pips": (h[i] - ref_high) / pip,
                        "description": f"Barrida sobre {ref_high:.3f}, cierre={c[i]:.3f}, mecha={((h[i]-ref_high)/pip):.1f}pips"}
    return None

def detect_micropullback(h, l, c, col, ema20_arr, atr_arr, pip,
                          direction="bull", lookback=25) -> Optional[Dict]:
    """
    Micro-Pullback en tendencia.
    Patron: >= 4 velas HA en tendencia, luego 1-3 velas pullback, luego reanudacion.
    Si el pullback toco zona EMA20 +- 0.6 ATR = entrada optima.
    """
    n = len(c); start = max(6, n-lookback-3)
    opp = "bear" if direction=="bull" else "bull"

    for i in range(start, n-3):
        # run previo
        run = 0; j = i-1
        while j>=0 and str(col[j])==direction: run+=1; j-=1
        if run < 4: continue
        # pullback
        pc = 0; k = i
        while k<n and str(col[k])==opp and pc<3: pc+=1; k+=1
        if pc<1 or pc>3: continue
        # reanudacion
        if k>=n or str(col[k])!=direction: continue
        # recencia
        if k < n-3: continue
        # precio en EMA20
        pull_extreme = float(np.min(l[i:k])) if direction=="bull" else float(np.max(h[i:k]))
        e20 = float(ema20_arr[k]) if not np.isnan(ema20_arr[k]) else None
        atr_v = float(atr_arr[k]) if not np.isnan(atr_arr[k]) else pip*10
        at_ema = (abs(pull_extreme-e20) <= 0.6*atr_v) if e20 else False
        return {"idx_start": i, "idx_pull": k, "pull_count": pc, "run": run,
                "pull_extreme": pull_extreme, "ema20": e20, "at_ema": at_ema,
                "description": f"{run}v tendencia + {pc}v pullback{'(en EMA)' if at_ema else ''} + reanudacion"}
    return None

def premium_discount(swing_high: float, swing_low: float, current: float) -> Dict:
    """Fibonacci institucional: OTE entre 61.8% y 79% del swing."""
    rng = swing_high - swing_low
    if rng <= 0: return {"level": "N/A", "pct": 0, "ote": False, "f618": 0, "f79": 0}
    pct   = (current - swing_low) / rng * 100
    f618  = swing_low + 0.618 * rng
    f705  = swing_low + 0.705 * rng
    f79   = swing_low + 0.79  * rng
    ote   = f618 <= current <= f79
    level = ("DESCUENTO (<50%)" if pct<50 else
             "EQUILIBRIO(50-62%)" if pct<62 else
             "OTE(61.8-79%)"     if pct<80 else
             "PREMIUM(>79%)")
    return {"level": level, "pct": round(pct,1), "ote": ote, "f618": f618, "f79": f79}

# ═══════════════════════════════════════════════════════════════════════════
#  SCORER
# ═══════════════════════════════════════════════════════════════════════════

class Scorer:
    def __init__(self, nombre): self.nombre=nombre; self.s=0; self.m=0; self.items=[]
    def add(self, label, pts, cond, detail=""):
        self.m+=pts; self.items.append((label,pts,cond,detail))
        if cond: self.s+=pts
    def pct(self): return self.s/self.m*100 if self.m>0 else 0.0
    def print_report(self):
        print(f"  MODO [{self.nombre}]")
        for label, pts, cond, detail in self.items:
            st = "[OK]   " if cond else "[FALLA]"
            d  = f"  ({detail})" if detail else ""
            print(f"    {label:<46} {pts:>3}pt  {st}{d}")
        print(f"    {'─'*50}")
        print(f"    SCORE: {self.s}/{self.m}  ({self.pct():.0f}%)\n")

# ═══════════════════════════════════════════════════════════════════════════
#  CONEXION Y ORDEN
# ═══════════════════════════════════════════════════════════════════════════

def conectar():
    login    = os.environ.get("MT5_LOGIN") or os.environ.get("DERIV_LOGIN","")
    password = os.environ.get("MT5_PASSWORD") or os.environ.get("DERIV_PASSWORD","")
    server   = os.environ.get("MT5_SERVER") or os.environ.get("DERIV_SERVER","")
    path     = os.environ.get("MT5_PATH","").strip()
    kw       = {"path": path} if path else {}
    ok_c     = False
    if login and password and server:
        ok_c = mt5.initialize(login=int(login), password=password, server=server, **kw)
    if not ok_c: ok_c = mt5.initialize(**kw)
    if not ok_c: raise RuntimeError(f"MT5: {mt5.last_error()}")
    mt5.symbol_select(SYMBOL, True)

def volumen_por_riesgo(pip):
    acc = mt5.account_info(); si = mt5.symbol_info(SYMBOL); tk = mt5.symbol_info_tick(SYMBOL)
    if not all([acc, si, tk]): return 0.01
    riesgo    = acc.balance * RISK_PCT
    pip_value = (pip * si.trade_contract_size) / tk.ask
    if pip_value <= 0: pip_value = 0.01
    vol = riesgo / (pip_value * si.trade_contract_size * 10)  # 10 pips SL referencia
    vol = max(si.volume_min, min(si.volume_max, round(vol / si.volume_step) * si.volume_step))
    return round(vol, 2)

def enviar_orden(modo, side, entry, sl, tp, sl_pips, pip, dg, dry_run=False):
    si  = mt5.symbol_info(SYMBOL); tk = mt5.symbol_info_tick(SYMBOL)
    acc = mt5.account_info()
    if not all([si, tk, acc]): print("ERROR: sin info"); return False
    vol   = volumen_por_riesgo(pip)
    ot    = mt5.ORDER_TYPE_BUY if side=="BUY" else mt5.ORDER_TYPE_SELL
    price = tk.ask if side=="BUY" else tk.bid
    rr    = abs(tp-entry)/abs(entry-sl) if abs(entry-sl)>pip else 0.0

    print(f"\n  {'='*58}")
    print(f"  ORDEN — MODO {modo}")
    print(f"  Direccion : {side}")
    print(f"  Precio    : {price:.{dg}f}")
    print(f"  SL        : {sl:.{dg}f}  (riesgo {sl_pips:.1f} pips)")
    print(f"  TP        : {tp:.{dg}f}  (RR={rr:.2f})")
    print(f"  Volumen   : {vol} lotes  |  Riesgo: ${acc.balance*RISK_PCT:.2f}")
    print(f"  {'='*58}")

    if dry_run:
        print("  [DRY-RUN] No enviado"); return True

    req = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": SYMBOL, "volume": vol,
        "type": ot, "price": price,
        "sl": round(sl, dg), "tp": round(tp, dg),
        "deviation": 20, "magic": MAGIC,
        "comment": f"inst_{modo[:3]}_{side[:1]}",
        "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC,
    }
    res = mt5.order_send(req)
    if res is None: print(f"  ERROR: {mt5.last_error()}"); return False
    if res.retcode == mt5.TRADE_RETCODE_DONE:
        print(f"  EJECUTADA  ticket={res.order}"); return True
    if res.retcode in (10014, 10030):
        req["type_filling"] = mt5.ORDER_FILLING_RETURN
        res2 = mt5.order_send(req)
        if res2 and res2.retcode == mt5.TRADE_RETCODE_DONE:
            print(f"  EJECUTADA (RETURN)  ticket={res2.order}"); return True
    print(f"  RECHAZADA retcode={res.retcode} {res.comment}"); return False

# ═══════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════

def main():
    conectar()
    acc   = mt5.account_info(); si = mt5.symbol_info(SYMBOL); tk = mt5.symbol_info_tick(SYMBOL)
    now   = datetime.now(UTC)
    point = float(si.point)
    pip   = point * 10.0
    dg    = si.digits

    prt("ANALISIS INSTITUCIONAL SMC/ICT — TM_VOLATILITY_75", "=", 72)
    print(f"   Hora UTC  : {now.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   Precio    : {tk.bid:.{dg}f} / {tk.ask:.{dg}f}  spread={(tk.ask-tk.bid)/point:.0f}pts")
    print(f"   Balance   : ${acc.balance:,.2f}")

    # ── cargar datos ──
    r4  = get_rates(SYMBOL, mt5.TIMEFRAME_H4,  500)
    r15 = get_rates(SYMBOL, mt5.TIMEFRAME_M15, 500)
    r5  = get_rates(SYMBOL, mt5.TIMEFRAME_M5,  500)
    if any(x is None for x in [r4, r15, r5]):
        print("ERROR: sin datos"); mt5.shutdown(); sys.exit(1)

    # H4
    t4=r4["time"].astype(np.int64); o4=r4["open"].astype(np.float64)
    h4=r4["high"].astype(np.float64); l4=r4["low"].astype(np.float64); c4=r4["close"].astype(np.float64)
    ho4,hc4,hh4,hl4 = heikin_ashi(o4,h4,l4,c4)
    col4=ha_color_arr(ho4,hc4); e200_4=ema(c4,200); e50_4=ema(c4,50); e20_4=ema(c4,20)
    rsi4=rsi_calc(c4,14); atr4=atr_calc(h4,l4,c4,14); vol4=r4["tick_volume"].astype(np.float64)
    sw4H,sw4L=swing_levels(h4,l4,lookback=5)

    # M15
    t15=r15["time"].astype(np.int64); o15=r15["open"].astype(np.float64)
    h15=r15["high"].astype(np.float64); l15=r15["low"].astype(np.float64); c15=r15["close"].astype(np.float64)
    ho15,hc15,hh15,hl15=heikin_ashi(o15,h15,l15,c15)
    col15=ha_color_arr(ho15,hc15); e20_15=ema(c15,20); e50_15=ema(c15,50); e200_15=ema(c15,200)
    rsi15=rsi_calc(c15,14); atr15=atr_calc(h15,l15,c15,14); vol15=r15["tick_volume"].astype(np.float64)
    sw15H,sw15L=swing_levels(h15,l15,lookback=5)

    # M5
    t5=r5["time"].astype(np.int64); o5=r5["open"].astype(np.float64)
    h5=r5["high"].astype(np.float64); l5=r5["low"].astype(np.float64); c5=r5["close"].astype(np.float64)
    ho5,hc5,hh5,hl5=heikin_ashi(o5,h5,l5,c5)
    col5=ha_color_arr(ho5,hc5); e20_5=ema(c5,20); atr5=atr_calc(h5,l5,c5,14)
    vol5=r5["tick_volume"].astype(np.float64); sw5H,sw5L=swing_levels(h5,l5,lookback=3)

    # ── indices y valores actuales ──
    I4=len(c4)-1; I15=len(c15)-1; I5=len(c5)-1
    price_now = tk.ask

    e200_v   = float(e200_4[I4]) if not np.isnan(e200_4[I4]) else float(e50_4[I4]) if not np.isnan(e50_4[I4]) else 0.0
    trend_bull = c4[I4] > e200_v and e200_v > 0
    trend_bear = c4[I4] < e200_v and e200_v > 0
    rsi4_v   = float(rsi4[I4])   if not np.isnan(rsi4[I4])   else 50.0
    atr4_v   = float(atr4[I4])   if not np.isnan(atr4[I4])   else pip*10

    # consecutivas H4
    i4c = I4-1; h4c_col = str(col4[i4c]); h4c_cnt = 0; j=i4c
    while j>=0 and str(col4[j])==h4c_col: h4c_cnt+=1; j-=1

    # M15
    i15c=I15-1; i15p=I15-2
    ha_curr=str(col15[i15c]); ha_prev=str(col15[i15p])
    m15_flip = ha_curr != ha_prev
    rsi15_v  = float(rsi15[i15c]) if not np.isnan(rsi15[i15c]) else 50.0
    e20_15_v = float(e20_15[i15c]) if not np.isnan(e20_15[i15c]) else price_now
    atr15_v  = float(atr15[i15c]) if not np.isnan(atr15[i15c]) else pip*5
    consec15 = 0; j=i15c
    while j>=0 and str(col15[j])==ha_curr: consec15+=1; j-=1

    # Day range
    day_start_ts = int(now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    last_m15_ts  = int(t15[I15-1])
    day_idx15    = [i for i,v in enumerate(t15) if day_start_ts<=v<=last_m15_ts]
    day_high = float(np.max(h15[day_idx15])) if day_idx15 else price_now
    day_low  = float(np.min(l15[day_idx15])) if day_idx15 else price_now

    # VWAP sesion M15
    vwap_now = price_now
    if len(day_idx15) > 1:
        vwap_arr = vwap_session(h15[day_idx15], l15[day_idx15], c15[day_idx15], vol15[day_idx15])
        vwap_now = float(vwap_arr[-1])

    # Swings para Fibonacci
    highs15 = [(i,h15[i]) for i in range(len(sw15H)) if not np.isnan(sw15H[i])]
    lows15  = [(i,l15[i]) for i in range(len(sw15L)) if not np.isnan(sw15L[i])]
    sh = highs15[-1][1] if highs15 else day_high
    sl_ref = lows15[-1][1]  if lows15  else day_low
    fib = premium_discount(sh, sl_ref, price_now)

    # VWAP alineacion
    above_vwap = price_now > vwap_now
    below_vwap = price_now < vwap_now

    # RSI ok para BUY/SELL
    rsi_ok_buy  = rsi15_v <= 78
    rsi_ok_sell = rsi15_v >= 30

    # ─────────────────────────────────────────────────
    #   CABECERA MULTITEMPORAL
    # ─────────────────────────────────────────────────
    prt("CONTEXTO MULTITEMPORAL (ULTIMAS 24H)", "-", 72)
    print(f"  TF    HA       Cierre      EMA200      RSI14   Consec   Nota")
    print(f"  {'-'*70}")
    e200m15 = float(e200_15[i15c]) if not np.isnan(e200_15[i15c]) else None
    print(f"  H4    {h4c_col.upper():<5} {c4[I4]:>10.3f}  {e200_v:>10.3f}  {rsi4_v:>6.1f}  {h4c_cnt:>5}v   {'ALCISTA FUERTE' if trend_bull else 'BAJISTA FUERTE' if trend_bear else 'SIN TENDENCIA'}")
    print(f"  M15   {ha_curr.upper():<5} {c15[i15c]:>10.3f}  {f'{e200m15:.3f}' if e200m15 else 'N/A':>10}  {rsi15_v:>6.1f}  {consec15:>5}v   flip={'SI  << FRESCO' if m15_flip else 'NO (continuacion)'}")
    print(f"  M5    {str(col5[I5-1]).upper():<5} {c5[I5-1]:>10.3f}  {'---':>10}  {'---':>6}  ---      ultimo cerrado")
    print(f"\n  VWAP sesion : {vwap_now:.3f}  | precio {'ENCIMA' if above_vwap else 'DEBAJO'} ({abs(price_now-vwap_now)/pip:.0f} pips)")
    print(f"  Fibonacci   : swing {sl_ref:.3f} -> {sh:.3f} | {fib['level']} ({fib['pct']:.1f}%)")
    if fib.get('f618'): print(f"  OTE zone    : {fib['f618']:.3f} — {fib['f79']:.3f}  (61.8%-79%)")
    print(f"  Dia H/L     : {day_high:.3f} / {day_low:.3f}  | ATR H4={atr4_v/pip:.0f}pips  ATR M15={atr15_v/pip:.0f}pips")

    # ═════════════════════════════════════════════════
    #   MODO A — HA FLIP
    # ═════════════════════════════════════════════════
    prt("MODO A — HA FLIP (M15 + H4 + 3xM5)", "-", 72)
    side_A = "NONE"
    if ha_prev=="bear" and ha_curr=="bull" and trend_bull: side_A="BUY"
    if ha_prev=="bull" and ha_curr=="bear" and trend_bear: side_A="SELL"

    sig_ts_A = int(last_m15_ts) + 900
    k_A      = int(np.searchsorted(t5, sig_ts_A, side="left"))
    exp_A    = "bull" if side_A=="BUY" else "bear"
    confA    = False
    conf_detA = "sin flip"
    if side_A!="NONE":
        if k_A<len(t5) and int(t5[k_A])==sig_ts_A and k_A+2<len(t5):
            cols3 = [str(col5[k_A+j]) for j in range(3)]
            confA = (cols3.count(exp_A)>=2) and (cols3[-1]==exp_A)
            conf_detA = " ".join(c.upper() for c in cols3)
        else:
            avail = max(0, len(t5)-k_A)
            conf_detA = f"solo {avail}/3 barras disponibles"

    rsi_ok_A  = (side_A=="BUY" and rsi_ok_buy) or (side_A=="SELL" and rsi_ok_sell) or side_A=="NONE"
    ema20_ok_A= (side_A=="BUY" and c15[i15c]>=e20_15_v) or \
                (side_A=="SELL" and c15[i15c]<=e20_15_v) or side_A=="NONE"
    space_A   = (day_high-c15[i15c])/pip if side_A!="SELL" else (c15[i15c]-day_low)/pip

    scA = Scorer("A — HA FLIP")
    scA.add("H4 tendencia definida (EMA200)",            12, trend_bull or trend_bear, f"EMA200={e200_v:.3f}")
    scA.add("M15 flip HA fresco (barra anterior vs actual)", 15, m15_flip and side_A!="NONE", f"{ha_prev}>{ha_curr} lado={side_A}")
    scA.add("Flip alineado con tendencia H4",            10, side_A!="NONE", f"lado={side_A}")
    scA.add("RSI M15 en rango (<78 long / >30 short)",    8, rsi_ok_A, f"RSI={rsi15_v:.1f}")
    scA.add("Precio M15 a favor de EMA20",                6, ema20_ok_A, f"close={c15[i15c]:.3f} EMA20={e20_15_v:.3f}")
    scA.add("Space >= 4 pips hacia dia H/L",              5, space_A>=4, f"{space_A:.1f}pips")
    scA.add("3xM5 confirmacion completa",               14, confA, conf_detA)
    scA.add("H4 RSI no sobreextendido (<88)",             5, rsi4_v<88, f"RSI4={rsi4_v:.1f}")
    scA.print_report()

    # ═════════════════════════════════════════════════
    #   MODO B — FAIR VALUE GAP (ICT)
    # ═════════════════════════════════════════════════
    prt("MODO B — FAIR VALUE GAP / IMBALANCE (ICT)", "-", 72)

    dir_B  = "bull" if trend_bull else "bear"
    side_B = "BUY"  if trend_bull else "SELL"

    fvgs15 = find_fvg(h15, l15, c15, pip, direction=dir_B, lookback=100)
    fvgs5  = find_fvg(h5,  l5,  c5,  pip, direction=dir_B, lookback=150)

    # FVG activo: precio dentro del rango o habiendolo tocado recientemente (1 ATR de margen)
    active_fvg = None
    for fv in reversed(fvgs15):
        touch = (dir_B=="bull" and fv["low"]<=price_now<=fv["high"]+atr15_v*0.5) or \
                (dir_B=="bear" and fv["low"]-atr15_v*0.5<=price_now<=fv["high"])
        if touch: active_fvg=fv; break
    active_fvg5 = None
    if not active_fvg:
        atr5_v = float(atr5[I5]) if not np.isnan(atr5[I5]) else pip*3
        for fv in reversed(fvgs5):
            touch = (dir_B=="bull" and fv["low"]<=price_now<=fv["high"]+atr5_v*0.5) or \
                    (dir_B=="bear" and fv["low"]-atr5_v*0.5<=price_now<=fv["high"])
            if touch: active_fvg5=fv; break

    fvg_ok   = active_fvg is not None or active_fvg5 is not None
    fvg_desc = ""
    if active_fvg:
        fvg_desc = f"M15 FVG {active_fvg['low']:.3f}-{active_fvg['high']:.3f} ({active_fvg['size_pips']:.1f}pips)"
    elif active_fvg5:
        fvg_desc = f"M5  FVG {active_fvg5['low']:.3f}-{active_fvg5['high']:.3f} ({active_fvg5['size_pips']:.1f}pips)"
    else:
        fvg_desc = f"sin FVG activo (total M15={len(fvgs15)} M5={len(fvgs5)} no rellenados)"

    m5_conf_B = str(col5[I5-1]) == dir_B
    ote_ok    = fib["ote"] or (fib["pct"]<62 if dir_B=="bull" else fib["pct"]>38)
    vwap_ok_B = above_vwap if dir_B=="bull" else below_vwap

    scB = Scorer("B — FVG IMBALANCE")
    scB.add("H4 tendencia definida (EMA200)",            12, trend_bull or trend_bear, f"{'BULL' if trend_bull else 'BEAR'}")
    scB.add("FVG activo en M15 o M5 (precio en zona)",  20, fvg_ok, fvg_desc)
    scB.add("Precio sobre VWAP sesion (BUY)",            10, vwap_ok_B, f"VWAP={vwap_now:.3f}")
    scB.add("M5 ultima vela alineada con FVG",            8, m5_conf_B, f"col5={str(col5[I5-1]).upper()}")
    scB.add("RSI M15 en zona operable",                   7, rsi_ok_buy if dir_B=="bull" else rsi_ok_sell, f"RSI={rsi15_v:.1f}")
    scB.add("Zona Fibonacci descuento (OTE <79%)",        8, ote_ok, f"{fib['level']} ({fib['pct']:.1f}%)")
    scB.add("H4 RSI < 88 (sin sobreextension extrema)",   5, rsi4_v<88, f"RSI4={rsi4_v:.1f}")
    scB.print_report()

    # ═════════════════════════════════════════════════
    #   MODO C — ORDER BLOCK (SMC)
    # ═════════════════════════════════════════════════
    prt("MODO C — ORDER BLOCK (SMC)", "-", 72)

    dir_C  = "bull" if trend_bull else "bear"
    side_C = "BUY"  if trend_bull else "SELL"

    obs15 = find_order_blocks(o15, h15, l15, c15, pip, direction=dir_C, lookback=80)
    obs5  = find_order_blocks(o5,  h5,  l5,  c5,  pip, direction=dir_C, lookback=100)

    # OB activo: precio dentro o rozando
    active_ob = None
    for ob in reversed(obs15):
        if ob["low"]-pip<=price_now<=ob["high"]+pip: active_ob=ob; break
    active_ob5 = None
    if not active_ob:
        for ob in reversed(obs5):
            if ob["low"]-pip<=price_now<=ob["high"]+pip: active_ob5=ob; break

    ob_ok   = active_ob is not None or active_ob5 is not None
    ob_desc = ""
    if active_ob:
        ob_desc = f"M15 OB {active_ob['low']:.3f}-{active_ob['high']:.3f} ({active_ob['size_pips']:.1f}pips)"
    elif active_ob5:
        ob_desc = f"M5  OB {active_ob5['low']:.3f}-{active_ob5['high']:.3f} ({active_ob5['size_pips']:.1f}pips)"
    else:
        ob_desc = f"sin OB activo (total M15={len(obs15)} M5={len(obs5)} detectados)"

    ob_m5_ok  = str(col5[I5-1]) == dir_C
    ob_near_e = abs(price_now-e20_15_v) <= 0.6*atr15_v
    vwap_ok_C = above_vwap if dir_C=="bull" else below_vwap
    consecH4_ok = h4c_cnt >= 3 and h4c_col == dir_C

    scC = Scorer("C — ORDER BLOCK")
    scC.add("H4 tendencia definida",                     12, trend_bull or trend_bear, f"{'BULL' if trend_bull else 'BEAR'}")
    scC.add("Order Block activo en M15 o M5",            20, ob_ok, ob_desc)
    scC.add("H4 con >=3 velas HA consecutivas",           8, consecH4_ok, f"{h4c_cnt}v {h4c_col.upper()}")
    scC.add("M5 confirma rebote en el OB",                8, ob_m5_ok, f"col5={str(col5[I5-1]).upper()}")
    scC.add("Precio cerca de EMA20 M15 (soporte)",        5, ob_near_e, f"dist={abs(price_now-e20_15_v)/pip:.1f}pips")
    scC.add("Precio sobre VWAP sesion",                   5, vwap_ok_C, f"VWAP={vwap_now:.3f}")
    scC.add("RSI M15 no extremo",                         7, rsi_ok_buy if dir_C=="bull" else rsi_ok_sell, f"RSI={rsi15_v:.1f}")
    scC.print_report()

    # ═════════════════════════════════════════════════
    #   MODO D — LIQUIDITY SWEEP
    # ═════════════════════════════════════════════════
    prt("MODO D — LIQUIDITY SWEEP / STOP HUNT", "-", 72)

    sw_dir = "bull" if trend_bull else "bear"
    sw15   = detect_liquidity_sweep(h15, l15, c15, pip, direction=sw_dir, lookback=40)
    sw5    = detect_liquidity_sweep(h5,  l5,  c5,  pip, direction=sw_dir, lookback=50)

    sw_ok     = sw15 is not None or sw5 is not None
    sw_desc   = ""
    sw_recent = False
    if sw15:
        sw_desc   = sw15["description"]
        sw_recent = (i15c - sw15["idx"]) <= 5
    elif sw5:
        sw_desc   = sw5["description"]
        sw_recent = (I5-1 - sw5["idx"])  <= 8
    else:
        sw_desc = "sin sweep reciente en M15 o M5"

    m5_rev1 = str(col5[I5-1]) == sw_dir
    m5_rev2 = str(col5[I5-2]) == sw_dir if I5>2 else False
    vwap_ok_D = above_vwap if sw_dir=="bull" else below_vwap

    scD = Scorer("D — LIQUIDITY SWEEP")
    scD.add("H4 tendencia definida",                     12, trend_bull or trend_bear, f"{'BULL' if trend_bull else 'BEAR'}")
    scD.add("Sweep/barrida detectada M15 o M5",          20, sw_ok, sw_desc)
    scD.add("Sweep ocurrio en barras recientes",          12, sw_recent, "SI" if sw_recent else "fuera de ventana")
    scD.add("M5 revirtio a direccion de tendencia",       10, m5_rev1, f"col5={str(col5[I5-1]).upper()}")
    scD.add("2+ velas M5 consecutivas en reversion",       5, m5_rev1 and m5_rev2, "confirmacion doble")
    scD.add("Precio sobre/bajo VWAP alineado",             3, vwap_ok_D, f"VWAP={vwap_now:.3f}")
    scD.print_report()

    # ═════════════════════════════════════════════════
    #   MODO E — MICRO-PULLBACK
    # ═════════════════════════════════════════════════
    prt("MODO E — MICRO-PULLBACK A EMA20 / VWAP", "-", 72)

    pull_dir = "bull" if trend_bull else "bear"
    mb15 = detect_micropullback(h15,l15,c15,col15,e20_15,atr15,pip,direction=pull_dir,lookback=25)
    mb5  = detect_micropullback(h5, l5, c5, col5, e20_5, atr5, pip,direction=pull_dir,lookback=30)

    pull_ok     = mb15 is not None or mb5 is not None
    pull_desc   = (mb15 or mb5 or {}).get("description","sin micro-pullback reciente")
    pull_at_ema = (mb15 or mb5 or {}).get("at_ema", False)
    pull_recent = False
    if mb15 and (i15c-mb15["idx_pull"])<=3: pull_recent=True
    if mb5  and (I5-1-mb5["idx_pull"])<=5:  pull_recent=True

    vwap_ok_E = above_vwap if pull_dir=="bull" else below_vwap
    vol_avg5  = float(np.mean(vol5[max(0,I5-20):I5]))
    vol_last5 = float(vol5[I5-1]) if I5>0 else 0
    vol_exp   = vol_last5 > vol_avg5*1.2
    rsi_range = 40<=rsi15_v<=75 if pull_dir=="bull" else 25<=rsi15_v<=60
    h4_strong = h4c_cnt>=5 and h4c_col==pull_dir

    scE = Scorer("E — MICRO-PULLBACK")
    scE.add("H4 tendencia fuerte (>=5 HA consecutivas)", 12, h4_strong, f"{h4c_cnt}v {h4c_col.upper()}")
    scE.add("Micro-pullback detectado M15 o M5",         16, pull_ok, pull_desc)
    scE.add("Pullback toco EMA20 (zona optima)",          8, pull_at_ema, "SI" if pull_at_ema else "NO")
    scE.add("Pullback en las ultimas 3-5 barras",        10, pull_recent, "reciente" if pull_recent else "antiguo")
    scE.add("Precio aun sobre VWAP sesion",               7, vwap_ok_E, f"VWAP={vwap_now:.3f}")
    scE.add("Volumen en expansion al reanudarse",          5, vol_exp, f"vol={vol_last5:.0f} avg={vol_avg5:.0f}")
    scE.add("RSI M15 en rango neutral (40-75 bull)",       5, rsi_range, f"RSI={rsi15_v:.1f}")
    scE.print_report()

    # ═════════════════════════════════════════════════
    #   RANKING FINAL
    # ═════════════════════════════════════════════════
    prt("RANKING Y DECISION INSTITUCIONAL FINAL", "=", 72)

    side_default = "BUY" if trend_bull else "SELL"
    modos = [
        ("A-HA_FLIP",     scA, side_A if side_A!="NONE" else side_default),
        ("B-FVG",         scB, side_B),
        ("C-ORDER_BLOCK", scC, side_C),
        ("D-LIQ_SWEEP",   scD, side_default),
        ("E-MICROPULL",   scE, side_default),
    ]
    modos_sorted = sorted(modos, key=lambda x: x[1].pct(), reverse=True)

    THRESHOLD = 62
    print(f"  {'MODO':<20} {'SCORE':>8}  {'%':>5}  DECISION")
    print(f"  {'-'*50}")
    for nombre, sc, lado in modos_sorted:
        p    = sc.pct()
        dec  = ">>> EJECUTAR <<<" if p>=THRESHOLD else "esperar"
        mark = " (MEJOR)" if nombre==modos_sorted[0][0] else ""
        print(f"  {nombre:<20} {sc.s:>3}/{sc.m:<3}  {p:>4.0f}%  {dec}{mark}")

    best_nombre, best_sc, best_side = modos_sorted[0]
    best_pct = best_sc.pct()
    print(f"\n  Mejor modo : {best_nombre}  ({best_pct:.0f}%)")
    print(f"  Umbral     : {THRESHOLD}%")

    # Posicion ya abierta
    positions = mt5.positions_get(symbol=SYMBOL) or []
    if any(p.magic==MAGIC for p in positions):
        warn_(f"Posicion ya abierta (magic={MAGIC}). No se abre nueva.")
        mt5.shutdown(); return

    if best_pct < THRESHOLD:
        print(f"\n  DECISION FINAL: SIN OPERACION")
        info_("Ningún modo supera el umbral institucional.")
        info_(f"Mayor score: {best_nombre} ({best_pct:.0f}%). Continuar monitoreando.")
        mt5.shutdown(); return

    # ── calcular SL/TP ──────────────────────────────
    entry_p = tk.ask if best_side=="BUY" else tk.bid
    lb_idx  = max(0, i15c-3)
    if best_side=="BUY":
        sl_p  = float(np.min(l15[lb_idx:i15c+1])) - 2.0*pip
        tp_v  = min(day_high, entry_p + 2.4*(entry_p-sl_p))
    else:
        sl_p  = float(np.max(h15[lb_idx:i15c+1])) + 2.0*pip
        tp_v  = max(day_low,  entry_p - 2.4*(sl_p-entry_p))

    sl_pips_v = abs(entry_p-sl_p)/pip
    if sl_pips_v < 5:
        sl_p = (entry_p-5*pip) if best_side=="BUY" else (entry_p+5*pip)
        sl_pips_v = 5.0
        tp_v = min(day_high, entry_p+12*pip) if best_side=="BUY" else max(day_low, entry_p-12*pip)

    rr_val = abs(tp_v-entry_p)/abs(entry_p-sl_p) if abs(entry_p-sl_p)>pip else 0.0
    if rr_val < 0.8:
        warn_(f"RR={rr_val:.2f} < 0.8. Orden descartada por riesgo insuficiente.")
        mt5.shutdown(); return

    print(f"\n  DECISION FINAL: EJECUTAR {best_side} — MODO [{best_nombre}]")
    print(f"  Score {best_sc.s}/{best_sc.m} ({best_pct:.0f}%)  |  RR={rr_val:.2f}")
    exito = enviar_orden(
        modo=best_nombre, side=best_side,
        entry=entry_p, sl=sl_p, tp=tp_v,
        sl_pips=sl_pips_v, pip=pip, dg=dg,
        dry_run=False
    )
    if exito:
        print(f"\n  POSICION ABIERTA: {best_side} {SYMBOL}")
        print(f"  Modo: {best_nombre}  |  Score: {best_pct:.0f}%  |  RR: {rr_val:.2f}")
    else:
        warn_("Orden no ejecutada. Verificar MT5.")

    # Estado bot background
    log_files = sorted(Path("bots/resultados/logs").glob("live_tmv75_*.log"))
    if log_files:
        prt("BOT BACKGROUND", "-", 72)
        ll = log_files[-1]
        lines = ll.read_text(encoding="utf-8", errors="ignore").splitlines()[-3:]
        print(f"  Log: {ll.name}")
        for ln in lines: print(f"    {ln.strip()}")

    mt5.shutdown()
    print("\n  Analisis institucional completado.\n")

if __name__ == "__main__":
    main()
