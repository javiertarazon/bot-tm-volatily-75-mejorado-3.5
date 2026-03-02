#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ForexHeikinAshi Live Trader — TM_VOLATILITY_75
==============================================
Estrategia: M15 HA flip + H4 EMA200 trend filter + 3xM5 confirmation
Parametros: baseline standard (PF 2.47, 64% WR, DD 1.5%)

Uso:
    python bots/live_trader_heikin_ashi.py
    python bots/live_trader_heikin_ashi.py --risk 0.005 --dry-run

El bot:
  1. Corre un loop cada 30 seg buscando barras M15 cerradas
  2. Detecta flip HA en M15 alineado con H4 EMA200
  3. Si la señal existe, espera 3 velas M5 de confirmacion
  4. Si se confirma: envia orden MT5 con SL y TP calculados
  5. Gestiona posicion abierta (no abre nueva hasta cerrar la actual)
  6. Log completo a consola y a archivo
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import MetaTrader5 as mt5
import numpy as np

# ── configurar encoding para Windows ───────────────────────────────────────
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

UTC = timezone.utc

# ── paths y credenciales ───────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent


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

# ── Logging ────────────────────────────────────────────────────────────────
LOG_DIR = ROOT / "bots" / "resultados" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
_log_file = LOG_DIR / f"live_tmv75_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(str(_log_file), encoding="utf-8"),
    ],
)
log = logging.getLogger("live_ha")

# ── Parametros baseline TM_VOLATILITY_75 standard (PF 2.47) ───────────────
PARAMS: Dict[str, Any] = {
    "symbol":            "TM_VOLATILITY_75",
    "min_space_pips":    4.0,
    "sl_buffer_pips":    2.0,
    "rr_target":         2.4,
    "min_rr":            0.8,
    "sl_lookback_m15":   3,
    "rsi_long_max":      78.0,
    "rsi_short_min":     30.0,
    "max_gap_pips_m5":   3.0,
    "max_hold_m5_bars":  72,
    "risk_per_trade":    0.005,
    "allowed_hours_utc": [],        # vacío = 24h (sintetico)
    "magic":             202600001,
    "slippage":          10,
}

# ── Constantes ─────────────────────────────────────────────────────────────
POLL_SECONDS     = 30          # frecuencia de poll del loop principal
M15_SECONDS      = 15 * 60
M5_SECONDS       = 5  * 60
CONFIRM_BARS     = 3           # M5 bars de confirmacion
MAX_SIGNAL_WAIT  = 20 * 60     # segundos maximo esperando confirmacion M5


# ──────────────────────────────────────────────────────────────────────────
# Indicadores
# ──────────────────────────────────────────────────────────────────────────

def heikin_ashi(o, h, l, c):
    ha_c = (o + h + l + c) / 4.0
    ha_o = np.zeros_like(ha_c)
    ha_o[0] = (o[0] + c[0]) / 2.0
    for i in range(1, len(ha_o)):
        ha_o[i] = (ha_o[i - 1] + ha_c[i - 1]) / 2.0
    return ha_o, ha_c


def ema(arr: np.ndarray, period: int) -> np.ndarray:
    out = np.full_like(arr, np.nan)
    k = 2.0 / (period + 1)
    # primer valor valido
    first = np.argmax(~np.isnan(arr))
    if np.isnan(arr[first]):
        return out
    # seed: SMA de los primeros `period` valores
    seed_end = first + period
    if seed_end > len(arr):
        return out
    seed_window = arr[first:seed_end]
    if np.any(np.isnan(seed_window)):
        return out
    out[seed_end - 1] = float(np.mean(seed_window))
    for i in range(seed_end, len(arr)):
        if np.isnan(arr[i]):
            out[i] = out[i - 1]
        else:
            out[i] = arr[i] * k + out[i - 1] * (1.0 - k)
    return out


def rsi(arr: np.ndarray, period: int = 14) -> np.ndarray:
    out = np.full_like(arr, np.nan)
    if len(arr) < period + 1:
        return out
    deltas = np.diff(arr.astype(np.float64))
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    for i in range(period, len(arr) - 1):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        rs = avg_gain / avg_loss if avg_loss > 0 else float("inf")
        out[i + 1] = 100.0 - (100.0 / (1.0 + rs))
    return out


def ha_color(ho, hc):
    return np.where(hc >= ho, "bull", "bear")


# ──────────────────────────────────────────────────────────────────────────
# Conexion MT5
# ──────────────────────────────────────────────────────────────────────────

def mt5_connect(symbol: str) -> None:
    login    = os.environ.get("MT5_LOGIN") or os.environ.get("DERIV_LOGIN")
    password = os.environ.get("MT5_PASSWORD") or os.environ.get("DERIV_PASSWORD")
    server   = os.environ.get("MT5_SERVER") or os.environ.get("DERIV_SERVER")
    mt5_path = os.environ.get("MT5_PATH", "").strip()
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
    if not mt5.symbol_select(symbol, True):
        raise RuntimeError(f"symbol_select failed para {symbol}: {mt5.last_error()}")
    log.info(f"MT5 conectado. Cuenta: {mt5.account_info().login}  Servidor: {mt5.account_info().server}")


# ──────────────────────────────────────────────────────────────────────────
# Obtencion de datos
# ──────────────────────────────────────────────────────────────────────────

def get_rates(symbol: str, timeframe: int, bars: int) -> Optional[np.ndarray]:
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
    if rates is None or len(rates) == 0:
        return None
    return rates


# ──────────────────────────────────────────────────────────────────────────
# Gestion de volumenes
# ──────────────────────────────────────────────────────────────────────────

def calc_volume(symbol: str, balance: float, entry: float, sl: float, side: str,
                risk_pct: float) -> float:
    si = mt5.symbol_info(symbol)
    if si is None:
        return 0.0
    order_type = mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL
    risk_money = balance * risk_pct
    calc = mt5.order_calc_profit(order_type, symbol, 1.0, entry, sl)
    if calc is not None and abs(float(calc)) > 0:
        money_per_lot = abs(float(calc))
    else:
        tick_value = float(si.trade_tick_value or 0)
        tick_size  = float(si.trade_tick_size or 0)
        dist = abs(entry - sl)
        if dist <= 0 or tick_value <= 0 or tick_size <= 0:
            return 0.0
        money_per_lot = (dist / tick_size) * tick_value

    if money_per_lot <= 0:
        return 0.0

    raw = risk_money / money_per_lot
    step     = float(si.volume_step or 0.01)
    vol_min  = float(si.volume_min  or 0.01)
    vol_max  = float(si.volume_max  or 100.0)
    v = math.floor(raw / step) * step
    v = max(vol_min, min(vol_max, v))
    if v < step:
        return 0.0
    dec = len(str(step).split(".")[1]) if "." in str(step) else 2
    return round(float(v), dec)


# ──────────────────────────────────────────────────────────────────────────
# Envio de ordenes
# ──────────────────────────────────────────────────────────────────────────

def send_order(
    symbol: str,
    side: str,
    volume: float,
    sl: float,
    tp: float,
    magic: int,
    slippage: int,
    dry_run: bool,
    comment: str = "HA_M15_M5",
) -> Optional[int]:
    si = mt5.symbol_info_tick(symbol)
    if si is None:
        log.error("No se pudo obtener tick para %s", symbol)
        return None
    price = si.ask if side == "BUY" else si.bid
    order_type = mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL
    request = {
        "action":    mt5.TRADE_ACTION_DEAL,
        "symbol":    symbol,
        "volume":    volume,
        "type":      order_type,
        "price":     price,
        "sl":        sl,
        "tp":        tp,
        "deviation": slippage,
        "magic":     magic,
        "comment":   comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    if dry_run:
        log.info("[DRY-RUN] Orden simulada: %s %s %.4f lotes  entrada~%.5f  SL=%.5f  TP=%.5f",
                 side, symbol, volume, price, sl, tp)
        return -1  # ticket ficticio
    result = mt5.order_send(request)
    if result is None:
        log.error("order_send retorno None. LastError: %s", mt5.last_error())
        return None
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        log.error("Orden rechazada retcode=%d comment=%s", result.retcode, result.comment)
        return None
    log.info("ORDEN ENVIADA ticket=%d  %s %s  lotes=%.2f  precio=%.5f  SL=%.5f  TP=%.5f",
             result.order, side, symbol, volume, result.price, sl, tp)
    return int(result.order)


def close_position(symbol: str, ticket: int, side: str, volume: float, magic: int, slippage: int, dry_run: bool) -> bool:
    """Cierra una posición abierta por ticket."""
    if dry_run:
        log.info("[DRY-RUN] Cierre simulado ticket=%d", ticket)
        return True
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        return False
    close_type = mt5.ORDER_TYPE_SELL if side == "BUY" else mt5.ORDER_TYPE_BUY
    price = tick.bid if side == "BUY" else tick.ask
    request = {
        "action":    mt5.TRADE_ACTION_DEAL,
        "symbol":    symbol,
        "volume":    volume,
        "type":      close_type,
        "position":  ticket,
        "price":     price,
        "deviation": slippage,
        "magic":     magic,
        "comment":   "HA_close",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    result = mt5.order_send(request)
    if result and result.retcode == mt5.TRADE_RETCODE_DONE:
        log.info("Posicion cerrada ticket=%d precio=%.5f", ticket, result.price)
        return True
    log.warning("Error cerrando ticket=%d retcode=%s", ticket, getattr(result, "retcode", "?"))
    return False


def has_open_position(symbol: str, magic: int) -> bool:
    positions = mt5.positions_get(symbol=symbol)
    if not positions:
        return False
    return any(p.magic == magic for p in positions)


# ──────────────────────────────────────────────────────────────────────────
# Motor de señales (lógica extraída del backtest)
# ──────────────────────────────────────────────────────────────────────────

class SignalEngine:
    def __init__(self, params: Dict[str, Any]):
        self.p = params
        self.sym = params["symbol"]
        si = mt5.symbol_info(self.sym)
        if si is None:
            raise RuntimeError(f"symbol_info unavailable: {self.sym}")
        self.point = float(si.point or 0.0001)
        self.pip = self.point * 10.0  # 1 pip = 10 points para la mayoria de pares

    def _load_m15(self, bars: int = 300):
        return get_rates(self.sym, mt5.TIMEFRAME_M15, bars)

    def _load_h4(self, bars: int = 300):
        return get_rates(self.sym, mt5.TIMEFRAME_H4, bars)

    def _load_m5(self, bars: int = 100):
        return get_rates(self.sym, mt5.TIMEFRAME_M5, bars)

    def scan(self) -> Optional[Dict[str, Any]]:
        """
        Escanea las barras actuales buscando señal de entrada.
        Retorna dict con datos de la señal o None.
        """
        r15 = self._load_m15(300)
        r4  = self._load_h4(300)
        r5  = self._load_m5(50)
        if r15 is None or r4 is None or r5 is None:
            log.warning("No se pudieron cargar datos de MT5")
            return None

        t15 = r15["time"].astype(np.int64)
        o15 = r15["open"].astype(np.float64)
        h15 = r15["high"].astype(np.float64)
        l15 = r15["low"].astype(np.float64)
        c15 = r15["close"].astype(np.float64)
        ho15, hc15 = heikin_ashi(o15, h15, l15, c15)
        col15 = ha_color(ho15, hc15)
        e20_15 = ema(c15, 20)
        rsi15  = rsi(c15, 14)

        t4  = r4["time"].astype(np.int64)
        c4  = r4["close"].astype(np.float64)
        o4  = r4["open"].astype(np.float64)
        h4  = r4["high"].astype(np.float64)
        l4  = r4["low"].astype(np.float64)
        e200_4 = ema(c4, 200)
        e50_4  = ema(c4, 50)

        t5  = r5["time"].astype(np.int64)
        o5  = r5["open"].astype(np.float64)
        h5  = r5["high"].astype(np.float64)
        l5  = r5["low"].astype(np.float64)
        c5  = r5["close"].astype(np.float64)
        ho5, hc5 = heikin_ashi(o5, h5, l5, c5)
        col5 = ha_color(ho5, hc5)

        last_m15_close_ts = int(t15[-2])  # barra cerrada mas reciente (penultima = cerrada)
        prev_m15_close_ts = int(t15[-3])

        pip = self.pip

        # ── H4 trend ──
        i4 = len(t4) - 1
        trend_ema = float(e200_4[i4]) if not np.isnan(e200_4[i4]) else float(e50_4[i4])
        if np.isnan(trend_ema):
            return None
        trend_bull = bool(c4[i4] > trend_ema)
        trend_bear = bool(c4[i4] < trend_ema)

        # ── M15 HA flip en la ultima barra cerrada ──
        i15_curr = len(t15) - 2    # barra M15 cerrada
        i15_prev = len(t15) - 3    # barra M15 anterior

        if i15_prev < 0 or i15_curr < 2:
            return None

        prev_col = str(col15[i15_prev])
        curr_col = str(col15[i15_curr])

        side = "NONE"
        if prev_col == "bear" and curr_col == "bull" and trend_bull:
            side = "BUY"
        elif prev_col == "bull" and curr_col == "bear" and trend_bear:
            side = "SELL"
        if side == "NONE":
            return None

        # ── Filtros RSI + EMA20 en M15 ──
        rs = float(rsi15[i15_curr])
        if np.isnan(rs):
            return None
        if side == "BUY" and rs > float(self.p["rsi_long_max"]):
            log.debug("RSI filtrado BUY: %.1f > %.1f", rs, self.p["rsi_long_max"])
            return None
        if side == "SELL" and rs < float(self.p["rsi_short_min"]):
            log.debug("RSI filtrado SELL: %.1f < %.1f", rs, self.p["rsi_short_min"])
            return None
        if np.isnan(e20_15[i15_curr]):
            return None
        if side == "BUY" and c15[i15_curr] < e20_15[i15_curr]:
            return None
        if side == "SELL" and c15[i15_curr] > e20_15[i15_curr]:
            return None

        # ── Day high/low (desde inicio del dia UTC) ──
        now_ts = int(datetime.now(UTC).timestamp())
        day_start_ts = int(datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        day_mask = t15[(t15 >= day_start_ts) & (t15 <= last_m15_close_ts)]
        if len(day_mask) == 0:
            return None
        day_idx = list(np.where((t15 >= day_start_ts) & (t15 <= last_m15_close_ts))[0])
        if not day_idx:
            return None
        day_high = float(np.max(h15[day_idx]))
        day_low  = float(np.min(l15[day_idx]))

        space_pips = ((day_high - c15[i15_curr]) / pip) if side == "BUY" else ((c15[i15_curr] - day_low) / pip)
        if space_pips < float(self.p["min_space_pips"]):
            log.debug("Space pips insuficiente: %.1f < %.1f", space_pips, self.p["min_space_pips"])
            return None

        # ── Confirmacion 3xM5 ──
        sig_close_ts = int(last_m15_close_ts) + M15_SECONDS
        k = int(np.searchsorted(t5, sig_close_ts, side="left"))
        if k + CONFIRM_BARS - 1 >= len(t5):
            log.debug("No hay suficientes barras M5 aun para confirmacion")
            return None
        if int(t5[k]) != sig_close_ts:
            log.debug("Timestamp M5 no alineado: %d != %d", t5[k], sig_close_ts)
            return None
        expected = "bull" if side == "BUY" else "bear"
        colors_3m5 = [str(col5[k + j]) for j in range(CONFIRM_BARS)]
        ok = (colors_3m5.count(expected) >= 2) and (colors_3m5[-1] == expected)
        if not ok:
            log.debug("Confirmacion M5 fallida: %s (esperado %s)", colors_3m5, expected)
            return None

        max_gap = float(self.p["max_gap_pips_m5"]) * pip
        for j in range(1, CONFIRM_BARS):
            if abs(float(o5[k + j]) - float(c5[k + j - 1])) > max_gap:
                log.debug("Gap M5 excesivo en barra %d", j)
                return None

        # ── Calcular SL y TP ──
        entry_bar_idx = k + CONFIRM_BARS - 1
        entry = float(c5[entry_bar_idx])

        lb = max(2, int(self.p["sl_lookback_m15"]))
        i0 = max(0, i15_curr - lb + 1)
        if side == "BUY":
            sl = float(np.min(l15[i0: i15_curr + 1])) - float(self.p["sl_buffer_pips"]) * pip
            risk = entry - sl
        else:
            sl = float(np.max(h15[i0: i15_curr + 1])) + float(self.p["sl_buffer_pips"]) * pip
            risk = sl - entry
        if risk <= pip:
            return None

        if side == "BUY":
            tp_rr = entry + float(self.p["rr_target"]) * risk
            tp = min(day_high, tp_rr) if day_high > entry else tp_rr
            rr = (tp - entry) / risk if risk > 0 else 0.0
        else:
            tp_rr = entry - float(self.p["rr_target"]) * risk
            tp = max(day_low, tp_rr) if day_low < entry else tp_rr
            rr = (entry - tp) / risk if risk > 0 else 0.0

        if rr < float(self.p["min_rr"]):
            log.debug("RR insuficiente: %.2f < %.2f", rr, self.p["min_rr"])
            return None

        return {
            "side":           side,
            "entry":          entry,
            "sl":             sl,
            "tp":             tp,
            "rr":             rr,
            "risk_pips":      risk / pip,
            "day_high":       day_high,
            "day_low":        day_low,
            "rsi":            rs,
            "signal_ts":      last_m15_close_ts,
            "confirm_ts":     int(t5[entry_bar_idx]),
            "m15_colors":     f"{prev_col}->{curr_col}",
            "m5_confirmation": colors_3m5,
            "max_hold_bars":  int(self.p["max_hold_m5_bars"]),
        }


# ──────────────────────────────────────────────────────────────────────────
# Loop principal de trading en vivo
# ──────────────────────────────────────────────────────────────────────────

class LiveTrader:
    def __init__(self, params: Dict[str, Any], dry_run: bool = False):
        self.p = params
        self.sym = params["symbol"]
        self.dry_run = dry_run
        self.engine = SignalEngine(params)
        self._last_signal_ts: int = 0
        self._open_ticket: Optional[int] = None
        self._open_side: Optional[str] = None
        self._open_volume: float = 0.0
        self._open_entry_ts: int = 0
        self._max_hold_deadline: int = 0
        self._stats = {"signals": 0, "orders": 0, "wins": 0, "losses": 0, "pnl": 0.0}
        log.info("LiveTrader iniciado. Simbolo=%s  DryRun=%s", self.sym, dry_run)

    def _account_balance(self) -> float:
        ai = mt5.account_info()
        return float(ai.balance) if ai else 10000.0

    def _check_time_exit(self) -> None:
        """Cierra posicion si supero max_hold_m5_bars."""
        if self._open_ticket is None:
            return
        now_ts = int(datetime.now(UTC).timestamp())
        if now_ts >= self._max_hold_deadline:
            log.info("TIME EXIT: max_hold alcanzado para ticket=%d", self._open_ticket)
            close_position(self.sym, self._open_ticket, self._open_side,
                           self._open_volume, self.p["magic"], self.p["slippage"], self.dry_run)
            self._reset_position()

    def _check_position_open(self) -> bool:
        """Verifica si la posicion sigue activa o fue cerrada por SL/TP."""
        if self._open_ticket is None:
            return False
        if self.dry_run:
            return True
        positions = mt5.positions_get(symbol=self.sym)
        if positions:
            tickets = [p.ticket for p in positions]
            if self._open_ticket in tickets:
                return True
        # No esta en posiciones abiertas → fue cerrada por SL o TP
        log.info("Posicion ticket=%d cerrada (SL/TP hit)", self._open_ticket)
        self._update_stats_from_history()
        self._reset_position()
        return False

    def _update_stats_from_history(self) -> None:
        """Lee el historico de deals para actualizar stats."""
        if self._open_ticket is None:
            return
        deals = mt5.history_deals_get(position=self._open_ticket)
        if deals:
            profit = sum(float(d.profit) for d in deals)
            self._stats["pnl"] += profit
            if profit > 0:
                self._stats["wins"] += 1
            elif profit < 0:
                self._stats["losses"] += 1
            log.info("Trade cerrado  ticket=%d  pnl=%.2f  stats=%s",
                     self._open_ticket, profit, self._stats)

    def _reset_position(self) -> None:
        self._open_ticket  = None
        self._open_side    = None
        self._open_volume  = 0.0
        self._max_hold_deadline = 0

    def _print_status(self) -> None:
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
        balance = self._account_balance()
        position = f"ticket={self._open_ticket} {self._open_side}" if self._open_ticket else "sin posicion"
        log.info("[STATUS] %s  balance=%.2f  %s  stats=%s",
                 now, balance, position, self._stats)

    def run(self) -> None:
        """Loop principal de trading."""
        log.info("="*60)
        log.info("INICIANDO LOOP DE TRADING EN VIVO")
        log.info("Simbolo: %s | DryRun: %s | Params: %s", self.sym, self.dry_run,
                 json.dumps({k: v for k, v in self.p.items() if k not in ("magic", "slippage", "allowed_hours_utc")}))
        log.info("Log guardado en: %s", _log_file)
        log.info("="*60)

        status_counter = 0
        while True:
            try:
                # 1. Verificar estado de posicion abierta
                has_pos = self._check_position_open() if self._open_ticket else False

                # 2. Verificar time-exit
                if has_pos:
                    self._check_time_exit()

                # 3. Si hay posicion abierta: no buscar señales nuevas
                if self._open_ticket:
                    time.sleep(POLL_SECONDS)
                    status_counter += 1
                    if status_counter % 10 == 0:
                        self._print_status()
                    continue

                # 4. Buscar señal
                signal = self.engine.scan()

                if signal:
                    sig_ts = int(signal["signal_ts"])
                    # Evitar entrar en la misma señal dos veces
                    if sig_ts == self._last_signal_ts:
                        time.sleep(POLL_SECONDS)
                        continue

                    self._last_signal_ts = sig_ts
                    self._stats["signals"] += 1

                    side     = signal["side"]
                    sl       = signal["sl"]
                    tp       = signal["tp"]
                    rr       = signal["rr"]
                    balance  = self._account_balance()
                    volume   = calc_volume(self.sym, balance, signal["entry"], sl, side,
                                           float(self.p["risk_per_trade"]))

                    log.info("SEÑAL DETECTADA  %s %s  entry~%.5f  SL=%.5f  TP=%.5f  rr=%.2f  rsi=%.1f  confirmar=%s",
                             side, self.sym, signal["entry"], sl, tp, rr,
                             signal["rsi"], signal["m5_confirmation"])

                    if volume <= 0:
                        log.warning("Volumen calculado 0, se omite la operacion")
                        time.sleep(POLL_SECONDS)
                        continue

                    ticket = send_order(
                        symbol=self.sym, side=side, volume=volume,
                        sl=sl, tp=tp,
                        magic=self.p["magic"], slippage=self.p["slippage"],
                        dry_run=self.dry_run,
                        comment=f"HA_{'B' if side=='BUY' else 'S'}_rr{rr:.2f}",
                    )
                    if ticket is not None:
                        self._open_ticket = ticket
                        self._open_side   = side
                        self._open_volume = volume
                        self._open_entry_ts = int(datetime.now(UTC).timestamp())
                        self._max_hold_deadline = (
                            self._open_entry_ts + M5_SECONDS * int(self.p["max_hold_m5_bars"])
                        )
                        self._stats["orders"] += 1
                else:
                    log.debug("Sin señal en este ciclo")

                status_counter += 1
                if status_counter % 20 == 0:
                    self._print_status()

            except KeyboardInterrupt:
                log.info("Detenido por usuario (Ctrl+C)")
                # cerrar posicion si existe
                if self._open_ticket and not self.dry_run:
                    log.info("Cerrando posicion abierta al salir...")
                    close_position(self.sym, self._open_ticket, self._open_side,
                                   self._open_volume, self.p["magic"], self.p["slippage"], self.dry_run)
                self._print_status()
                break
            except Exception as ex:
                log.error("Error en loop: %s", ex, exc_info=True)
                # reconectar MT5 si hace falta
                try:
                    mt5_connect(self.sym)
                except Exception as ex2:
                    log.error("Error reconectando: %s", ex2)
                time.sleep(60)

            time.sleep(POLL_SECONDS)


# ──────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────

def parse_args():
    ap = argparse.ArgumentParser(description="Live trader Heikin-Ashi M15+M5 para TM_VOLATILITY_75")
    ap.add_argument("--symbol",  default="TM_VOLATILITY_75")
    ap.add_argument("--risk",    type=float, default=0.005, help="Riesgo por trade (default: 0.5%)")
    ap.add_argument("--dry-run", action="store_true", help="Simula ordenes sin enviarlas a MT5")
    ap.add_argument("--magic",   type=int, default=202600001, help="Magic number de las ordenes")
    ap.add_argument("--poll",    type=int, default=30, help="Segundos entre cada scan (default: 30)")
    # Override de params individuales (opcional)
    ap.add_argument("--min-space-pips",   type=float, default=None)
    ap.add_argument("--sl-buffer-pips",   type=float, default=None)
    ap.add_argument("--rr-target",        type=float, default=None)
    ap.add_argument("--min-rr",           type=float, default=None)
    ap.add_argument("--sl-lookback-m15",  type=int,   default=None)
    ap.add_argument("--rsi-long-max",     type=float, default=None)
    ap.add_argument("--rsi-short-min",    type=float, default=None)
    ap.add_argument("--max-gap-pips-m5",  type=float, default=None)
    ap.add_argument("--max-hold-m5-bars", type=int,   default=None)
    return ap.parse_args()


def main():
    args = parse_args()

    params = dict(PARAMS)
    params["symbol"] = args.symbol.upper()
    params["risk_per_trade"] = args.risk
    params["magic"] = args.magic

    # Override opcionales
    overrides = {
        "min_space_pips":    args.min_space_pips,
        "sl_buffer_pips":    args.sl_buffer_pips,
        "rr_target":         args.rr_target,
        "min_rr":            args.min_rr,
        "sl_lookback_m15":   args.sl_lookback_m15,
        "rsi_long_max":      args.rsi_long_max,
        "rsi_short_min":     args.rsi_short_min,
        "max_gap_pips_m5":   args.max_gap_pips_m5,
        "max_hold_m5_bars":  args.max_hold_m5_bars,
    }
    for k, v in overrides.items():
        if v is not None:
            params[k] = v

    global POLL_SECONDS
    POLL_SECONDS = args.poll

    # Conectar MT5
    mt5_connect(params["symbol"])

    # Iniciar trader
    trader = LiveTrader(params, dry_run=args.dry_run)

    if args.dry_run:
        log.info("[DRY-RUN] Las ordenes NO seran enviadas a MT5. Solo se mostraran los logs.")

    trader.run()
    mt5.shutdown()


if __name__ == "__main__":
    main()
