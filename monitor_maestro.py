"""
MONITOR MAESTRO v3 - TM_VOLATILITY_75
Meta: +$100/dia | Max DD: 2% balance
Ciclo: 60s

CORRECCIONES v3 (01-Mar-2026):
- CRITICO: RSI H4 > 80 bloquea BUY (evita entrar en sobrecompra extrema)
- CRITICO: RSI H4 < 25 bloquea SELL
- Trailing stop real basado en ATR (0.7x ATR), activo desde BE+50 pips
- Persistencia de cooldown: se guarda ultima_entrada en archivo
- SL minimo aumentado a 80 pips (TM_VOL75 necesita espacio minimo)
"""
import MetaTrader5 as mt5
import numpy as np
import time, datetime, sys
from pathlib import Path
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# ─────────────────────── CONFIG ───────────────────────
SYMBOL          = "TM_VOLATILITY_75"
MAGIC           = 202600002          # nuevo magic para separar del bot anterior
RISK_PCT        = 0.005              # 0.5% por operacion (~$24 riesgo real)
MAX_DD_PCT      = 0.02               # 2% drawdown diario = cierre total
DAILY_TARGET    = 100.0              # USD objetivo
MAX_OPEN_TRADES = 1                  # solo 1 operacion a la vez
POLL_SEC        = 60                 # scan cada 60s
RR_MIN          = 2.0                # ratio minimo TP/SL
SL_ATR_MULT     = 0.6                # SL = 0.6 x ATR_M15
MAX_SL_PIPS     = 350                # SL maximo absoluto en pips
RSI_LONG_MAX    = 76               # M15: max RSI para BUY
RSI_SHORT_MIN   = 28               # M15: min RSI para SELL
RSI_H4_MAX_BUY  = 80               # H4: NO entrar BUY si RSI H4 > 80 (sobrecompra extrema)
RSI_H4_MIN_SELL = 25               # H4: NO entrar SELL si RSI H4 < 25 (sobrevencion extrema)
COOLDOWN_MIN    = 30               # minutos entre entradas
MAX_VOL         = 20.0             # lotes maximos
MIN_VOL         = 0.1              # minimo del broker
MIN_SL_PIPS     = 80               # SL minimo aumentado a 80 pips para TM_VOL75
TRAIL_ATR_MULT  = 0.7              # trailing = 0.7 x ATR M15 detras del precio
TRAIL_TRIGGER_PIPS = 50            # activar trailing desde 50 pips de ganancia

LOG_FILE   = Path("bots/resultados/logs/monitor_maestro_v3.log")
STATE_FILE = Path("bots/resultados/logs/monitor_maestro_v3_state.json")
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

# ─────────────────────── ESTADO GLOBAL ───────────────────────
ultima_entrada = datetime.datetime(2000, 1, 1)

def _cargar_estado():
    """Carga ultima_entrada desde archivo para sobrevivir reinicios."""
    global ultima_entrada
    try:
        if STATE_FILE.exists():
            import json
            d = json.loads(STATE_FILE.read_text())
            ts_str = d.get("ultima_entrada", "")
            if ts_str:
                ultima_entrada = datetime.datetime.fromisoformat(ts_str)
    except Exception:
        pass

def _guardar_estado():
    """Persiste ultima_entrada en archivo."""
    try:
        import json
        STATE_FILE.write_text(json.dumps({"ultima_entrada": ultima_entrada.isoformat()}))
    except Exception:
        pass

# ─────────────────────── UTILIDADES ───────────────────────
def ts():
    return datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def log(msg, level="INFO"):
    line = f"[{ts()}][{level}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def get_bars(tf, n):
    import pandas as pd
    bars = mt5.copy_rates_from_pos(SYMBOL, tf, 0, n)
    if bars is None or len(bars) < 30:
        return None
    df = pd.DataFrame(bars)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def ha_col(o, h, l, c):
    """Devuelve array de colores HA: 1=bull, -1=bear"""
    hac = (o + h + l + c) / 4
    hao = np.zeros(len(o))
    hao[0] = (o[0] + c[0]) / 2
    for i in range(1, len(o)):
        hao[i] = (hao[i-1] + hac[i-1]) / 2
    return np.where(hac >= hao, 1, -1)

def calc_ema(arr, n):
    out = np.full(len(arr), np.nan)
    if len(arr) < n:
        return out
    out[n-1] = np.mean(arr[:n])
    k = 2.0 / (n + 1)
    for i in range(n, len(arr)):
        out[i] = arr[i] * k + out[i-1] * (1 - k)
    return out

def calc_rsi(c, n=14):
    """RSI Wilder suavizado correcto"""
    if len(c) < n + 2:
        return 50.0
    d = np.diff(c)
    g = np.where(d > 0, d, 0.0)
    ls = np.where(d < 0, -d, 0.0)
    ag = float(np.mean(g[:n]))
    al = float(np.mean(ls[:n]))
    for i in range(n, len(g)):
        ag = (ag * (n - 1) + g[i]) / n
        al = (al * (n - 1) + ls[i]) / n
    return 100.0 - 100.0 / (1 + ag / (al + 1e-10))

def calc_atr_pips(h, l, c, n=20):
    """ATR en pips usando ultimas n barras"""
    tr = np.maximum(h[1:] - l[1:],
         np.maximum(np.abs(h[1:] - c[:-1]),
                    np.abs(l[1:] - c[:-1])))
    return float(np.mean(tr[-n:])) / 0.01

def pip_value_por_lot():
    """
    Valor de 1 pip por 1 lote en USD para TM_VOLATILITY_75.
    Calculo: tick_value * (0.01 / tick_size)
    Para TM_VOL75: tick_size=0.001, tick_value~0.001
    => pip_value = 0.001 * (0.01/0.001) = 0.01 USD/pip/lot
    """
    info = mt5.symbol_info(SYMBOL)
    if info is None:
        return 0.01
    val = float(info.trade_tick_value) * (0.01 / float(info.trade_tick_size))
    # Sanity check: para TM_VOL75 deberia ser entre 0.001 y 10
    if val <= 0 or val > 100:
        log(f"pip_value fuera de rango ({val:.6f}), usando 0.01", "WARN")
        val = 0.01
    return val

def vol_por_riesgo(balance, sl_pips, pip_val):
    """
    Calcula lotes a operar dado riesgo% y SL en pips.
    PROTECCION: maximo MAX_VOL lotes.
    """
    riesgo_usd = balance * RISK_PCT
    if sl_pips <= 0 or pip_val <= 0:
        return 0.01
    vol = riesgo_usd / (sl_pips * pip_val)
    vol = max(0.1, min(vol, MAX_VOL))  # CAP DURO
    info = mt5.symbol_info(SYMBOL)
    step = float(info.volume_step) if info else 0.1
    vol = round(round(vol / step) * step, 1)  # round to broker step (0.1 para TM_VOL75)
    return vol

def profit_hoy():
    ini = datetime.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    deals = mt5.history_deals_get(ini, datetime.datetime.utcnow())
    if not deals:
        return 0.0
    return sum(float(d.profit) for d in deals if d.magic == MAGIC)

# ─────────────────────── LOGICA DE SEÑAL ───────────────────────
def analizar(pv):
    global ultima_entrada

    # ── Cooldown entre entradas ──
    elapsed = (datetime.datetime.utcnow() - ultima_entrada).total_seconds() / 60.0
    if elapsed < COOLDOWN_MIN:
        log(f"Cooldown: {elapsed:.0f}/{COOLDOWN_MIN}min", "WAIT")
        return None

    # ── Obtener datos ──
    df4  = get_bars(mt5.TIMEFRAME_H4,  250)
    df15 = get_bars(mt5.TIMEFRAME_M15, 100)
    df5  = get_bars(mt5.TIMEFRAME_M5,   60)
    if df4 is None or df15 is None or df5 is None:
        log("Error al obtener barras", "ERROR")
        return None

    # ── H4: tendencia principal ──
    c4  = df4['close'].values
    h4v = df4['high'].values
    l4v = df4['low'].values
    o4  = df4['open'].values
    col4 = ha_col(o4, h4v, l4v, c4)
    ema200 = calc_ema(c4, 200)[-1]
    rsi4   = calc_rsi(c4)
    consec4 = sum(1 for i in range(1, min(30, len(col4)))
                  if col4[-(i)] == col4[-1])

    h4_bull = bool(c4[-1] > ema200) and int(col4[-1]) == 1 and consec4 >= 3
    h4_bear = bool(c4[-1] < ema200) and int(col4[-1]) == -1 and consec4 >= 3

    if not (h4_bull or h4_bear):
        log(f"H4 sin tendencia | col={col4[-1]} consec={consec4} ema200={ema200:.1f} price={c4[-1]:.3f}", "SCAN")
        return None

    # ── Filtro RSI H4 extremo (CRITICO: evita entrar en sobrecompra/sobreventa) ──
    if h4_bull and rsi4 > RSI_H4_MAX_BUY:
        log(f"H4 BUY BLOQUEADO: RSI_H4={rsi4:.1f} > {RSI_H4_MAX_BUY} (sobrecompra extrema)", "SCAN")
        return None
    if h4_bear and rsi4 < RSI_H4_MIN_SELL:
        log(f"H4 SELL BLOQUEADO: RSI_H4={rsi4:.1f} < {RSI_H4_MIN_SELL} (sobreventa extrema)", "SCAN")
        return None

    side = "BUY" if h4_bull else "SELL"
    exp  = 1 if side == "BUY" else -1
    log(f"H4 OK | {side} | consec={consec4} RSI={rsi4:.1f} ema200={ema200:.1f}", "SCAN")

    # ── M15: condiciones de entrada ──
    # Nota: [-1]=actual formandose, [-2]=ultima cerrada, [-3]=penultima cerrada
    c15  = df15['close'].values
    h15  = df15['high'].values
    l15  = df15['low'].values
    o15  = df15['open'].values
    col15 = ha_col(o15, h15, l15, c15)
    rsi15 = calc_rsi(c15)
    atr15 = calc_atr_pips(h15, l15, c15)

    # Flip en barras CERRADAS: col15[-3] != col15[-2]
    flip_cerrada = (int(col15[-3]) != int(col15[-2]))
    dir_flip_ok  = int(col15[-2]) == exp    # flip en direccion de H4
    rsi15_ok     = (side == "BUY" and rsi15 < RSI_LONG_MAX) or \
                   (side == "SELL" and rsi15 > RSI_SHORT_MIN)

    # ── M5: confirmacion ──
    c5   = df5['close'].values
    h5   = df5['high'].values
    l5   = df5['low'].values
    o5   = df5['open'].values
    col5 = ha_col(o5, h5, l5, c5)
    # 2 de 3 barras CERRADAS M5 en direccion correcta
    m5_conf = sum(1 for i in [-4, -3, -2] if int(col5[i]) == exp)
    m5_ok   = m5_conf >= 2

    log(f"M15: flip={flip_cerrada} dir={dir_flip_ok} rsi={rsi15:.1f} ok={rsi15_ok} | "
        f"M5: conf={m5_conf}/3 ok={m5_ok} | ATR_M15={atr15:.0f}pips", "SCAN")

    if not (flip_cerrada and dir_flip_ok and rsi15_ok and m5_ok):
        return None

    # ── Calcular SL y TP ──
    tick  = mt5.symbol_info_tick(SYMBOL)
    entry = float(tick.ask if side == "BUY" else tick.bid)

    sl_pips = round(max(MIN_SL_PIPS, min(atr15 * SL_ATR_MULT, MAX_SL_PIPS)), 1)
    sl_dist = sl_pips * 0.01

    sl = round(entry - sl_dist, 3) if side == "BUY" else round(entry + sl_dist, 3)
    tp = round(entry + sl_dist * RR_MIN, 3) if side == "BUY" else round(entry - sl_dist * RR_MIN, 3)

    # ── Validacion SL/TP (CRITICA) ──
    if side == "BUY":
        if sl >= entry:
            log(f"ERROR: SL={sl} >= entry={entry} para BUY. Abortando.", "WARN")
            return None
        if tp <= entry:
            log(f"ERROR: TP={tp} <= entry={entry} para BUY. Abortando.", "WARN")
            return None
    else:
        if sl <= entry:
            log(f"ERROR: SL={sl} <= entry={entry} para SELL. Abortando.", "WARN")
            return None
        if tp >= entry:
            log(f"ERROR: TP={tp} >= entry={entry} para SELL. Abortando.", "WARN")
            return None

    # ── Espacio hacia max/min del dia ──
    h_day = float(np.max(h15[-96:])) if len(h15) >= 96 else float(np.max(h15))
    l_day = float(np.min(l15[-96:])) if len(l15) >= 96 else float(np.min(l15))
    space = (h_day - entry) / 0.01 if side == "BUY" else (entry - l_day) / 0.01
    needed = sl_pips * RR_MIN
    if space < needed:
        log(f"Espacio insuficiente: {space:.0f}pips < {needed:.0f}pips requeridos", "SCAN")
        return None

    return {
        "side": side, "entry": entry,
        "sl": sl, "tp": tp,
        "sl_pips": sl_pips,
        "atr": atr15
    }

# ─────────────────────── EJECUTAR ORDEN ───────────────────────
def enviar_orden(sig, balance, pv):
    global ultima_entrada
    side  = sig["side"]
    sl_p  = sig["sl_pips"]
    vol   = vol_por_riesgo(balance, sl_p, pv)
    riesgo_real = vol * sl_p * pv

    log(f"Orden: {side} vol={vol}lot SL={sig['sl']:.3f} TP={sig['tp']:.3f} "
        f"SLpips={sl_p:.0f} riesgo=${riesgo_real:.2f} pip_val=${pv:.4f}", "TRADE")

    req = {
        "action":       mt5.TRADE_ACTION_DEAL,
        "symbol":       SYMBOL,
        "volume":       vol,
        "type":         mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL,
        "price":        sig["entry"],
        "sl":           sig["sl"],
        "tp":           sig["tp"],
        "deviation":    60,
        "magic":        MAGIC,
        "comment":      "MM_v2",
        "type_time":    mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK,
    }
    res = mt5.order_send(req)
    if res and res.retcode == mt5.TRADE_RETCODE_DONE:
        log(f"ORDEN OK ticket={res.order} @ {res.price:.3f}", "TRADE")
        ultima_entrada = datetime.datetime.utcnow()
        _guardar_estado()
        return True
    # Retry IOC
    req["type_filling"] = mt5.ORDER_FILLING_IOC
    res2 = mt5.order_send(req)
    if res2 and res2.retcode == mt5.TRADE_RETCODE_DONE:
        log(f"ORDEN OK (IOC) ticket={res2.order}", "TRADE")
        ultima_entrada = datetime.datetime.utcnow()
        _guardar_estado()
        return True
    code = res2.retcode if res2 else (res.retcode if res else "None")
    log(f"ORDEN FALLIDA retcode={code}", "ERROR")
    return False

# ─────────────────────── TRAILING STOP ───────────────────────
def gestionar_trailing():
    positions = mt5.positions_get(symbol=SYMBOL)
    if not positions:
        return
    tick = mt5.symbol_info_tick(SYMBOL)
    if not tick:
        return
    for p in positions:
        if p.magic != MAGIC:
            continue
        is_buy  = (p.type == 0)
        current = float(tick.bid) if is_buy else float(tick.ask)
        entry   = float(p.price_open)
        profit_pips = (current - entry) / 0.01 if is_buy else (entry - current) / 0.01

        log(f"Pos {p.ticket} {'BUY' if is_buy else 'SELL'} {p.volume}lot | "
            f"profit=${p.profit:.2f} ({profit_pips:.0f}pips) SL={p.sl:.3f}", "POS")

        # ── Calcular ATR actual para trailing ──
        df15 = get_bars(mt5.TIMEFRAME_M15, 30)
        atr_pips = calc_atr_pips(
            df15['high'].values, df15['low'].values, df15['close'].values
        ) if df15 is not None else 150.0
        trail_dist = round(atr_pips * TRAIL_ATR_MULT * 0.01, 3)

        # ── Fase 1: BE+3 pips cuando hay 50+ pips ganancia ──
        if profit_pips >= TRAIL_TRIGGER_PIPS:
            be_sl = round(entry + 0.03, 3) if is_buy else round(entry - 0.03, 3)
            # Fase 2: trailing ATR real (si ya estamos por encima del BE)
            trail_sl = round(current - trail_dist, 3) if is_buy else round(current + trail_dist, 3)
            # Usar el mejor SL (el mas favorable al trader)
            if is_buy:
                new_sl = max(be_sl, trail_sl)
            else:
                new_sl = min(be_sl, trail_sl)
            # VALIDACION: solo mueve SI el nuevo SL es mejor que el actual
            sl_ok = (is_buy and new_sl < current and (p.sl == 0 or new_sl > p.sl)) or \
                    (not is_buy and new_sl > current and (p.sl == 0 or new_sl < p.sl))
            if sl_ok:
                r = mt5.order_send({
                    "action":   mt5.TRADE_ACTION_SLTP,
                    "symbol":   SYMBOL,
                    "position": p.ticket,
                    "sl":       new_sl,
                    "tp":       float(p.tp)
                })
                if r and r.retcode == mt5.TRADE_RETCODE_DONE:
                    log(f"TRAIL: SL->{new_sl:.3f} (trail_dist={trail_dist:.3f} ATR={atr_pips:.0f}p) | ticket={p.ticket}", "MGMT")

# ─────────────────────── MAIN LOOP ───────────────────────
def main():
    _cargar_estado()
    log("=" * 60, "START")
    log("MONITOR MAESTRO v3 | TM_VOLATILITY_75", "START")
    log(f"Meta=${DAILY_TARGET} | MaxDD={MAX_DD_PCT*100}% | Risk={RISK_PCT*100}% | MaxVol={MAX_VOL}", "START")
    log("=" * 55, "START")

    if not mt5.initialize():
        log("MT5 no disponible", "ERROR")
        return

    acc            = mt5.account_info()
    balance_inicio = float(acc.balance)
    pv             = pip_value_por_lot()
    vol_ejemplo    = vol_por_riesgo(balance_inicio, 150, pv)

    log(f"Balance: ${balance_inicio:.2f} | pip_val/lot=${pv:.5f} | vol @ SL150pips = {vol_ejemplo}lots", "START")

    ciclo = 0
    while True:
        ciclo += 1
        try:
            if not mt5.initialize():
                log("Reconectando MT5...", "WARN")
                time.sleep(15)
                continue

            acc      = mt5.account_info()
            balance  = float(acc.balance)
            p_hoy    = profit_hoy()
            dd_pct   = abs(min(0.0, p_hoy)) / balance_inicio

            pos_all  = mt5.positions_get(symbol=SYMBOL) or []
            pos_mine = [p for p in pos_all if p.magic == MAGIC]
            t        = mt5.symbol_info_tick(SYMBOL)
            precio   = float(t.bid) if t else 0.0

            log(f"[C#{ciclo}] {precio:.3f} | bal=${balance:.2f} | PL=${p_hoy:.2f} | pos={len(pos_mine)} | DD={dd_pct*100:.2f}%", "LOOP")

            # ── Protecciones diarias ──
            if p_hoy >= DAILY_TARGET:
                log(f"META ALCANZADA +${p_hoy:.2f}! Bot pausado hasta manana.", "WIN")
                break

            if dd_pct >= MAX_DD_PCT:
                log(f"MAX DD {dd_pct*100:.2f}% alcanzado. Cerrando posiciones.", "STOP")
                for p in pos_mine:
                    ct = mt5.ORDER_TYPE_SELL if p.type == 0 else mt5.ORDER_TYPE_BUY
                    tk = mt5.symbol_info_tick(SYMBOL)
                    cp = float(tk.bid) if p.type == 0 else float(tk.ask)
                    mt5.order_send({
                        "action": mt5.TRADE_ACTION_DEAL, "symbol": SYMBOL,
                        "volume": p.volume, "type": ct, "position": p.ticket,
                        "price": cp, "deviation": 60, "magic": MAGIC,
                        "comment": "close_maxdd", "type_filling": mt5.ORDER_FILLING_FOK
                    })
                break

            # ── Gestionar posiciones (trailing) ──
            if pos_mine:
                gestionar_trailing()

            # ── Buscar nueva señal ──
            if len(pos_mine) < MAX_OPEN_TRADES:
                sig = analizar(pv)
                if sig:
                    log(f"SENAL DETECTADA | {sig['side']} entry={sig['entry']:.3f} "
                        f"SL={sig['sl']:.3f} TP={sig['tp']:.3f} SLpips={sig['sl_pips']:.0f}", "SIGNAL")
                    enviar_orden(sig, balance, pv)
            else:
                log(f"Esperando cierre de posicion", "WAIT")

        except KeyboardInterrupt:
            log("Interrumpido por usuario.", "STOP")
            break
        except Exception as e:
            import traceback
            log(f"ERROR: {e}\n{traceback.format_exc()}", "ERROR")

        time.sleep(POLL_SEC)

    log(f"SESION: P&L final = ${profit_hoy():.2f}", "END")
    mt5.shutdown()

if __name__ == "__main__":
    main()
