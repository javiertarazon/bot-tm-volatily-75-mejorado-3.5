#!/usr/bin/env python3
from __future__ import annotations

import argparse
import itertools
import json
import math
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import MetaTrader5 as mt5
import numpy as np


def load_env(base: Path) -> None:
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


def _parse_date(value: str, end_of_day: bool = False) -> datetime:
    dt = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
    if end_of_day:
        dt = dt + timedelta(days=1) - timedelta(seconds=1)
    return dt


def build_non_overlapping_windows(
    train_start_date: str,
    train_end_date: str,
    valid_start_date: str,
    valid_end_date: str,
    test_start_date: str,
    test_end_date: str,
) -> Dict[str, Dict[str, datetime]]:
    train_start_dt = _parse_date(train_start_date, end_of_day=False)
    train_end_dt = _parse_date(train_end_date, end_of_day=True)
    valid_start_dt = _parse_date(valid_start_date, end_of_day=False)
    valid_end_dt = _parse_date(valid_end_date, end_of_day=True)
    test_start_dt = _parse_date(test_start_date, end_of_day=False)
    test_end_dt = _parse_date(test_end_date, end_of_day=True)
    if train_end_dt >= valid_start_dt:
        raise ValueError("Training/Validation overlap detected")
    if valid_end_dt >= test_start_dt:
        raise ValueError("Validation/Test overlap detected")
    return {
        "train": {"start": train_start_dt, "end": train_end_dt},
        "validation": {"start": valid_start_dt, "end": valid_end_dt},
        "test": {"start": test_start_dt, "end": test_end_dt},
    }


def ema(a: np.ndarray, n: int) -> np.ndarray:
    o = np.full_like(a, np.nan, dtype=np.float64)
    if a.size < n:
        return o
    k = 2.0 / (n + 1.0)
    o[n - 1] = np.mean(a[:n])
    for i in range(n, a.size):
        o[i] = k * a[i] + (1 - k) * o[i - 1]
    return o


def rsi(a: np.ndarray, n: int = 14) -> np.ndarray:
    o = np.full_like(a, np.nan, dtype=np.float64)
    if a.size <= n:
        return o
    d = np.diff(a)
    g = np.maximum(d, 0.0)
    l = np.maximum(-d, 0.0)
    ag, al = np.mean(g[:n]), np.mean(l[:n])
    o[n] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    for i in range(n + 1, a.size):
        ag = (ag * (n - 1) + g[i - 1]) / n
        al = (al * (n - 1) + l[i - 1]) / n
        o[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    return o


def heikin_ashi(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    hc = (o + h + l + c) / 4.0
    ho = np.zeros_like(hc)
    ho[0] = (o[0] + c[0]) / 2.0
    for i in range(1, c.size):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2.0
    return ho, hc


def _ha_color(ho: np.ndarray, hc: np.ndarray) -> np.ndarray:
    out = np.empty(hc.size, dtype="U4")
    out[:] = "doji"
    out[hc > ho] = "bull"
    out[hc < ho] = "bear"
    return out


@dataclass
class StrategyCfg:
    symbol: str = "EURUSD"
    risk_per_trade: float = 0.005
    min_space_pips: float = 25.0
    sl_buffer_pips: float = 5.0
    rr_target: float = 1.8
    min_rr: float = 1.2
    sl_lookback_m15: int = 3
    rsi_long_max: float = 70.0
    rsi_short_min: float = 30.0
    max_gap_pips_m5: float = 1.0
    max_hold_m5_bars: int = 72
    allowed_hours_utc: str = "13,14,15,16,17"
    tune_profile: str = "standard"
    min_trades_train: int = 8
    equity_max_notional_leverage: float = 1.0
    tf_mode: str = "m15_m5"  # "m15_m5" (M15 trend + M5 confirm) or "h1_m15" (H1 trend + M15 confirm)


class ForexHeikinAshiMTBacktester:
    def __init__(self, cfg: StrategyCfg, initial_balance: float):
        self.cfg = cfg
        self.initial_balance = float(initial_balance)
        self.allowed_hours = self._parse_hours(cfg.allowed_hours_utc)
        self._rates_cache: Dict[tuple[int, int, int], Any] = {}
        self.symbol_info = mt5.symbol_info(cfg.symbol)
        if self.symbol_info is None:
            raise RuntimeError(f"symbol_info unavailable: {cfg.symbol}")
        self.symbol_path = str(getattr(self.symbol_info, "path", "") or "").lower()
        self.is_equity = self.symbol_path.startswith("equities") or "stock" in self.symbol_path
        self.point = float(self.symbol_info.point or 0.0001)
        self.tick_value = float(self.symbol_info.trade_tick_value or 0.0)
        self.tick_size = float(self.symbol_info.trade_tick_size or 0.0)
        self.contract_size = float(self.symbol_info.trade_contract_size or 1.0)
        self.vol_min = float(self.symbol_info.volume_min or 0.0)
        self.vol_max = float(self.symbol_info.volume_max or 0.0)
        self.vol_step = float(self.symbol_info.volume_step or 0.01)

    def _parse_hours(self, raw: str) -> set[int]:
        out: set[int] = set()
        if not str(raw).strip():
            return out
        for part in str(raw).split(","):
            s = part.strip()
            if not s:
                continue
            try:
                h = int(s)
            except Exception:
                continue
            if 0 <= h <= 23:
                out.add(h)
        return out

    def _rates(self, timeframe: int, start_dt: datetime, end_dt: datetime):
        key = (int(timeframe), int(start_dt.timestamp()), int(end_dt.timestamp()))
        if key in self._rates_cache:
            return self._rates_cache[key]

        # Avoid requesting very long windows in one call (M5 often fails with invalid params).
        chunk_days = {
            mt5.TIMEFRAME_M1: 30,
            mt5.TIMEFRAME_M5: 120,
            mt5.TIMEFRAME_M15: 365,
            mt5.TIMEFRAME_H1: 730,
            mt5.TIMEFRAME_H4: 1460,
        }.get(int(timeframe), 365)
        cur = start_dt
        chunks: List[Any] = []
        while cur < end_dt:
            chunk_end = min(end_dt, cur + timedelta(days=chunk_days))
            rates = mt5.copy_rates_range(self.cfg.symbol, timeframe, cur, chunk_end)
            if rates is not None and len(rates) > 0:
                chunks.append(rates)
            cur = chunk_end + timedelta(seconds=1)

        if not chunks:
            raise RuntimeError(f"No rates tf={timeframe} in requested range")

        merged = np.concatenate(chunks)
        ts = merged["time"].astype(np.int64)
        _, idx = np.unique(ts, return_index=True)
        merged = merged[np.sort(idx)]
        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())
        ts = merged["time"].astype(np.int64)
        merged = merged[(ts >= start_ts) & (ts <= end_ts)]
        if merged is None or len(merged) == 0:
            raise RuntimeError(f"No rates tf={timeframe} inside requested range")
        self._rates_cache[key] = merged
        return merged

    def _risk_money_per_lot(self, entry: float, sl: float, side: str) -> float:
        if entry <= 0 or sl <= 0:
            return 0.0
        order_type = mt5.ORDER_TYPE_BUY if str(side).upper() == "BUY" else mt5.ORDER_TYPE_SELL
        calc = mt5.order_calc_profit(order_type, self.cfg.symbol, 1.0, entry, sl)
        if calc is not None:
            risk = abs(float(calc))
            if risk > 0:
                return risk
        # Fallback if broker/order_calc_profit is unavailable.
        dist = abs(entry - sl)
        if dist <= 0 or self.tick_value <= 0 or self.tick_size <= 0:
            return 0.0
        return (dist / self.tick_size) * self.tick_value

    def _volume(self, balance: float, entry: float, sl: float, side: str) -> float:
        dist = abs(entry - sl)
        if dist <= 0:
            return 0.0
        risk_money = balance * float(self.cfg.risk_per_trade)
        money_per_lot = self._risk_money_per_lot(entry, sl, side)
        if money_per_lot <= 0:
            return 0.0
        raw = risk_money / money_per_lot
        # For equities, cap notional exposure to keep sizing realistic for shares/CFD-stocks.
        if self.is_equity and entry > 0 and self.contract_size > 0:
            max_notional = balance * float(max(0.0, self.cfg.equity_max_notional_leverage))
            if max_notional > 0:
                max_vol_by_notional = max_notional / (entry * self.contract_size)
                raw = min(raw, max_vol_by_notional)
        step = self.vol_step if self.vol_step > 0 else 0.01
        v = math.floor(raw / step) * step
        if self.vol_min > 0:
            v = max(self.vol_min, v)
        if self.vol_max > 0:
            v = min(self.vol_max, v)
        if v < step:
            return 0.0
        dec = len(str(step).split(".")[1]) if "." in str(step) else 0
        return round(float(v), dec)

    def _simulate_window(
        self,
        start_dt: datetime,
        end_dt: datetime,
        params: Dict[str, float],
    ) -> Dict[str, Any]:
        if str(getattr(self.cfg, "tf_mode", "m15_m5")) == "h1_m15":
            return self._simulate_window_h1_m15(start_dt, end_dt, params)
        buffer_h4 = start_dt - timedelta(days=180)
        buffer_m15 = start_dt - timedelta(days=10)
        buffer_m5 = start_dt - timedelta(days=1)
        rates_m15 = self._rates(mt5.TIMEFRAME_M15, buffer_m15, end_dt + timedelta(days=2))
        rates_h4 = self._rates(mt5.TIMEFRAME_H4, buffer_h4, end_dt + timedelta(days=1))
        rates_m5 = self._rates(mt5.TIMEFRAME_M5, buffer_m5, end_dt + timedelta(days=5))

        t15 = rates_m15["time"].astype(np.int64)
        o15 = rates_m15["open"].astype(np.float64)
        h15 = rates_m15["high"].astype(np.float64)
        l15 = rates_m15["low"].astype(np.float64)
        c15 = rates_m15["close"].astype(np.float64)
        e20_15 = ema(c15, 20)
        rsi15 = rsi(c15, 14)
        ho15, hc15 = heikin_ashi(o15, h15, l15, c15)
        color15 = _ha_color(ho15, hc15)

        t4 = rates_h4["time"].astype(np.int64)
        o4 = rates_h4["open"].astype(np.float64)
        h4 = rates_h4["high"].astype(np.float64)
        l4 = rates_h4["low"].astype(np.float64)
        c4 = rates_h4["close"].astype(np.float64)
        e200_4 = ema(c4, 200)
        e50_4 = ema(c4, 50)
        ho4, hc4 = heikin_ashi(o4, h4, l4, c4)
        color4 = _ha_color(ho4, hc4)

        t5 = rates_m5["time"].astype(np.int64)
        o5 = rates_m5["open"].astype(np.float64)
        h5 = rates_m5["high"].astype(np.float64)
        l5 = rates_m5["low"].astype(np.float64)
        c5 = rates_m5["close"].astype(np.float64)
        ho5, hc5 = heikin_ashi(o5, h5, l5, c5)
        color5 = _ha_color(ho5, hc5)

        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())
        balance = float(self.initial_balance)
        eq_peak = float(balance)
        max_dd = 0.0
        trades: List[Dict[str, Any]] = []
        last_exit_ts = 0
        pip = float(self.point * 10.0 if self.point > 0 else 0.0001)

        day_high = -float("inf")
        day_low = float("inf")
        day_key = None

        for i in range(1, len(t15)):
            ts = int(t15[i])
            if ts < start_ts or ts > end_ts:
                continue
            if ts <= last_exit_ts:
                continue
            dt = datetime.fromtimestamp(ts, tz=UTC)
            curr_day = dt.date().isoformat()
            if curr_day != day_key:
                day_key = curr_day
                day_high = float(h15[i])
                day_low = float(l15[i])
            else:
                day_high = max(day_high, float(h15[i]))
                day_low = min(day_low, float(l15[i]))

            if self.allowed_hours and dt.hour not in self.allowed_hours:
                continue

            i4 = int(np.searchsorted(t4, ts, side="right") - 1)
            if i4 < 60:
                continue
            trend_ema = e200_4[i4]
            if np.isnan(trend_ema):
                trend_ema = e50_4[i4]
            if np.isnan(trend_ema):
                continue
            trend_bull = bool(c4[i4] > trend_ema)
            trend_bear = bool(c4[i4] < trend_ema)

            prev_col = str(color15[i - 1])
            curr_col = str(color15[i])
            side = "NONE"
            if prev_col == "bear" and curr_col == "bull" and trend_bull:
                side = "BUY"
            elif prev_col == "bull" and curr_col == "bear" and trend_bear:
                side = "SELL"
            if side == "NONE":
                continue

            rs = float(rsi15[i]) if not np.isnan(rsi15[i]) else float("nan")
            if np.isnan(rs):
                continue
            if side == "BUY" and rs > float(params["rsi_long_max"]):
                continue
            if side == "SELL" and rs < float(params["rsi_short_min"]):
                continue
            if np.isnan(e20_15[i]):
                continue
            if side == "BUY" and c15[i] < e20_15[i]:
                continue
            if side == "SELL" and c15[i] > e20_15[i]:
                continue

            space_pips = ((day_high - c15[i]) / pip) if side == "BUY" else ((c15[i] - day_low) / pip)
            if space_pips < float(params["min_space_pips"]):
                continue

            # Signal is known at close of the M15 color-change candle.
            # Confirmation must be the first full M15 that follows, decomposed as 3xM5.
            sig_close_ts = ts + 15 * 60
            k = int(np.searchsorted(t5, sig_close_ts, side="left"))
            if k + 2 >= len(t5):
                continue
            if int(t5[k]) != int(sig_close_ts):
                continue
            if int(t5[k + 1]) != int(sig_close_ts + 5 * 60):
                continue
            if int(t5[k + 2]) != int(sig_close_ts + 10 * 60):
                continue
            expected = "bull" if side == "BUY" else "bear"
            colors_3 = [str(color5[k]), str(color5[k + 1]), str(color5[k + 2])]
            ok = (colors_3.count(expected) >= 2) and (colors_3[-1] == expected)
            if not ok:
                continue
            max_gap = float(params["max_gap_pips_m5"]) * pip
            for j in (k + 1, k + 2):
                if abs(float(o5[j]) - float(c5[j - 1])) > max_gap:
                    ok = False
                    break
            if not ok:
                continue

            entry_idx = k + 2
            entry_time = int(t5[entry_idx]) + 5 * 60
            if entry_time > end_ts:
                continue
            entry = float(c5[entry_idx])
            lb = max(2, int(params["sl_lookback_m15"]))
            i0 = max(0, i - lb + 1)
            if side == "BUY":
                sl = float(np.min(l15[i0 : i + 1]) - float(params["sl_buffer_pips"]) * pip)
                risk = entry - sl
            else:
                sl = float(np.max(h15[i0 : i + 1]) + float(params["sl_buffer_pips"]) * pip)
                risk = sl - entry
            if risk <= pip:
                continue

            if side == "BUY":
                tp_rr = entry + float(params["rr_target"]) * risk
                tp = min(day_high, tp_rr) if day_high > entry else tp_rr
                rr = (tp - entry) / risk if risk > 0 else 0.0
            else:
                tp_rr = entry - float(params["rr_target"]) * risk
                tp = max(day_low, tp_rr) if day_low < entry else tp_rr
                rr = (entry - tp) / risk if risk > 0 else 0.0
            if rr < float(params["min_rr"]):
                continue

            vol = self._volume(balance, entry, sl, side)
            if vol <= 0:
                continue
            usd_per_price = vol * (self.tick_value / self.tick_size)
            if usd_per_price <= 0:
                continue

            exit_idx: Optional[int] = None
            exit_price = entry
            reason = "forced_close"
            max_j = min(len(t5), entry_idx + 1 + int(params["max_hold_m5_bars"]))
            for j in range(entry_idx + 1, max_j):
                if int(t5[j]) > end_ts:
                    break
                if side == "BUY":
                    hit_sl = l5[j] <= sl
                    hit_tp = h5[j] >= tp
                    if hit_sl and hit_tp:
                        exit_idx = j
                        exit_price = float(sl)
                        reason = "sl_tp_same_bar"
                        break
                    if hit_sl:
                        exit_idx = j
                        exit_price = float(sl)
                        reason = "stop_loss"
                        break
                    if hit_tp:
                        exit_idx = j
                        exit_price = float(tp)
                        reason = "take_profit"
                        break
                else:
                    hit_sl = h5[j] >= sl
                    hit_tp = l5[j] <= tp
                    if hit_sl and hit_tp:
                        exit_idx = j
                        exit_price = float(sl)
                        reason = "sl_tp_same_bar"
                        break
                    if hit_sl:
                        exit_idx = j
                        exit_price = float(sl)
                        reason = "stop_loss"
                        break
                    if hit_tp:
                        exit_idx = j
                        exit_price = float(tp)
                        reason = "take_profit"
                        break
            if exit_idx is None:
                j = min(len(t5) - 1, max(entry_idx + 1, max_j - 1))
                exit_idx = j
                exit_price = float(c5[j])
                reason = "time_exit"

            exit_time = int(t5[exit_idx])
            if side == "BUY":
                pnl = (exit_price - entry) * usd_per_price
            else:
                pnl = (entry - exit_price) * usd_per_price
            balance += pnl
            eq_peak = max(eq_peak, balance)
            dd = ((eq_peak - balance) / eq_peak * 100.0) if eq_peak > 0 else 0.0
            max_dd = max(max_dd, dd)
            trades.append(
                {
                    "side": side,
                    "entry_time": entry_time,
                    "exit_time": exit_time,
                    "entry_price": entry,
                    "exit_price": float(exit_price),
                    "sl": float(sl),
                    "tp": float(tp),
                    "rr": float(rr),
                    "volume": float(vol),
                    "pnl": float(pnl),
                    "reason": reason,
                }
            )
            last_exit_ts = exit_time

        total = len(trades)
        wins = sum(1 for t in trades if float(t["pnl"]) > 0)
        losses = sum(1 for t in trades if float(t["pnl"]) < 0)
        gp = sum(float(t["pnl"]) for t in trades if float(t["pnl"]) > 0)
        gl = -sum(float(t["pnl"]) for t in trades if float(t["pnl"]) < 0)
        pnl_total = balance - self.initial_balance
        pf = (gp / gl) if gl > 0 else (float("inf") if gp > 0 else 0.0)
        return {
            "metrics": {
                "total_trades": total,
                "winning_trades": wins,
                "losing_trades": losses,
                "win_rate": (wins / total) if total > 0 else 0.0,
                "total_pnl": float(pnl_total),
                "profit_factor": float(pf),
                "max_drawdown_pct": float(max_dd),
                "return_pct": float((pnl_total / self.initial_balance) * 100.0 if self.initial_balance > 0 else 0.0),
                "final_balance": float(balance),
            },
            "trades": trades,
        }

    def _simulate_window_h1_m15(
        self,
        start_dt: datetime,
        end_dt: datetime,
        params: Dict[str, float],
    ) -> Dict[str, Any]:
        """H1 Heikin Ashi flip + 4xM15 confirmation (1 H1 = 4 M15 candles)."""
        buffer_h4 = start_dt - timedelta(days=180)
        buffer_h1 = start_dt - timedelta(days=30)
        buffer_m15 = start_dt - timedelta(days=3)
        rates_h1 = self._rates(mt5.TIMEFRAME_H1, buffer_h1, end_dt + timedelta(days=2))
        rates_h4 = self._rates(mt5.TIMEFRAME_H4, buffer_h4, end_dt + timedelta(days=1))
        rates_m15 = self._rates(mt5.TIMEFRAME_M15, buffer_m15, end_dt + timedelta(days=5))

        # H1 arrays
        t1 = rates_h1["time"].astype(np.int64)
        o1 = rates_h1["open"].astype(np.float64)
        h1 = rates_h1["high"].astype(np.float64)
        l1 = rates_h1["low"].astype(np.float64)
        c1 = rates_h1["close"].astype(np.float64)
        e20_1 = ema(c1, 20)
        rsi1 = rsi(c1, 14)
        ho1, hc1 = heikin_ashi(o1, h1, l1, c1)
        color1 = _ha_color(ho1, hc1)

        # H4 trend arrays
        t4 = rates_h4["time"].astype(np.int64)
        o4 = rates_h4["open"].astype(np.float64)
        h4 = rates_h4["high"].astype(np.float64)
        l4 = rates_h4["low"].astype(np.float64)
        c4 = rates_h4["close"].astype(np.float64)
        e200_4 = ema(c4, 200)
        e50_4 = ema(c4, 50)

        # M15 arrays (for confirmation and exit simulation)
        t15 = rates_m15["time"].astype(np.int64)
        o15 = rates_m15["open"].astype(np.float64)
        h15 = rates_m15["high"].astype(np.float64)
        l15 = rates_m15["low"].astype(np.float64)
        c15 = rates_m15["close"].astype(np.float64)
        ho15, hc15 = heikin_ashi(o15, h15, l15, c15)
        color15 = _ha_color(ho15, hc15)

        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())
        balance = float(self.initial_balance)
        eq_peak = float(balance)
        max_dd = 0.0
        trades: List[Dict[str, Any]] = []
        last_exit_ts = 0
        pip = float(self.point * 10.0 if self.point > 0 else 0.0001)

        day_high = -float("inf")
        day_low = float("inf")
        day_key = None

        for i in range(1, len(t1)):
            ts = int(t1[i])
            if ts < start_ts or ts > end_ts:
                continue
            if ts <= last_exit_ts:
                continue
            dt = datetime.fromtimestamp(ts, tz=UTC)
            curr_day = dt.date().isoformat()
            if curr_day != day_key:
                day_key = curr_day
                day_high = float(h1[i])
                day_low = float(l1[i])
            else:
                day_high = max(day_high, float(h1[i]))
                day_low = min(day_low, float(l1[i]))

            if self.allowed_hours and dt.hour not in self.allowed_hours:
                continue

            i4 = int(np.searchsorted(t4, ts, side="right") - 1)
            if i4 < 60:
                continue
            trend_ema = e200_4[i4]
            if np.isnan(trend_ema):
                trend_ema = e50_4[i4]
            if np.isnan(trend_ema):
                continue
            trend_bull = bool(c4[i4] > trend_ema)
            trend_bear = bool(c4[i4] < trend_ema)

            prev_col = str(color1[i - 1])
            curr_col = str(color1[i])
            side = "NONE"
            if prev_col == "bear" and curr_col == "bull" and trend_bull:
                side = "BUY"
            elif prev_col == "bull" and curr_col == "bear" and trend_bear:
                side = "SELL"
            if side == "NONE":
                continue

            rs = float(rsi1[i]) if not np.isnan(rsi1[i]) else float("nan")
            if np.isnan(rs):
                continue
            if side == "BUY" and rs > float(params["rsi_long_max"]):
                continue
            if side == "SELL" and rs < float(params["rsi_short_min"]):
                continue
            if np.isnan(e20_1[i]):
                continue
            if side == "BUY" and c1[i] < e20_1[i]:
                continue
            if side == "SELL" and c1[i] > e20_1[i]:
                continue

            space_pips = ((day_high - c1[i]) / pip) if side == "BUY" else ((c1[i] - day_low) / pip)
            if space_pips < float(params["min_space_pips"]):
                continue

            # Signal at close of H1 flip candle.
            # Confirmation = first full H1 bar after flip, decomposed as 4xM15.
            sig_close_ts = ts + 60 * 60
            k = int(np.searchsorted(t15, sig_close_ts, side="left"))
            if k + 3 >= len(t15):
                continue
            # Verify 4 consecutive M15 candles start exactly at expected times
            if int(t15[k]) != int(sig_close_ts):
                continue
            if int(t15[k + 1]) != int(sig_close_ts + 15 * 60):
                continue
            if int(t15[k + 2]) != int(sig_close_ts + 30 * 60):
                continue
            if int(t15[k + 3]) != int(sig_close_ts + 45 * 60):
                continue
            expected = "bull" if side == "BUY" else "bear"
            colors_4 = [str(color15[k]), str(color15[k + 1]), str(color15[k + 2]), str(color15[k + 3])]
            # At least 3/4 aligned and last candle must match
            ok = (colors_4.count(expected) >= 3) and (colors_4[-1] == expected)
            if not ok:
                continue
            max_gap = float(params["max_gap_pips_m5"]) * pip
            for j in (k + 1, k + 2, k + 3):
                if abs(float(o15[j]) - float(c15[j - 1])) > max_gap:
                    ok = False
                    break
            if not ok:
                continue

            entry_idx = k + 3
            entry_time = int(t15[entry_idx]) + 15 * 60
            if entry_time > end_ts:
                continue
            entry = float(c15[entry_idx])
            lb = max(2, int(params["sl_lookback_m15"]))  # now means H1 bars
            i0 = max(0, i - lb + 1)
            if side == "BUY":
                sl = float(np.min(l1[i0: i + 1]) - float(params["sl_buffer_pips"]) * pip)
                risk = entry - sl
            else:
                sl = float(np.max(h1[i0: i + 1]) + float(params["sl_buffer_pips"]) * pip)
                risk = sl - entry
            if risk <= pip:
                continue

            if side == "BUY":
                tp_rr = entry + float(params["rr_target"]) * risk
                tp = min(day_high, tp_rr) if day_high > entry else tp_rr
                rr = (tp - entry) / risk if risk > 0 else 0.0
            else:
                tp_rr = entry - float(params["rr_target"]) * risk
                tp = max(day_low, tp_rr) if day_low < entry else tp_rr
                rr = (entry - tp) / risk if risk > 0 else 0.0
            if rr < float(params["min_rr"]):
                continue

            vol = self._volume(balance, entry, sl, side)
            if vol <= 0:
                continue
            usd_per_price = vol * (self.tick_value / self.tick_size)
            if usd_per_price <= 0:
                continue

            # Exit simulation uses M15 candles (max_hold_m5_bars = M15 bars here)
            exit_idx: Optional[int] = None
            exit_price = entry
            reason = "forced_close"
            max_j = min(len(t15), entry_idx + 1 + int(params["max_hold_m5_bars"]))
            for j in range(entry_idx + 1, max_j):
                if int(t15[j]) > end_ts:
                    break
                if side == "BUY":
                    hit_sl = l15[j] <= sl
                    hit_tp = h15[j] >= tp
                    if hit_sl and hit_tp:
                        exit_idx = j; exit_price = float(sl); reason = "sl_tp_same_bar"; break
                    if hit_sl:
                        exit_idx = j; exit_price = float(sl); reason = "stop_loss"; break
                    if hit_tp:
                        exit_idx = j; exit_price = float(tp); reason = "take_profit"; break
                else:
                    hit_sl = h15[j] >= sl
                    hit_tp = l15[j] <= tp
                    if hit_sl and hit_tp:
                        exit_idx = j; exit_price = float(sl); reason = "sl_tp_same_bar"; break
                    if hit_sl:
                        exit_idx = j; exit_price = float(sl); reason = "stop_loss"; break
                    if hit_tp:
                        exit_idx = j; exit_price = float(tp); reason = "take_profit"; break
            if exit_idx is None:
                j = min(len(t15) - 1, max(entry_idx + 1, max_j - 1))
                exit_idx = j
                exit_price = float(c15[j])
                reason = "time_exit"

            exit_time = int(t15[exit_idx])
            if side == "BUY":
                pnl = (exit_price - entry) * usd_per_price
            else:
                pnl = (entry - exit_price) * usd_per_price
            balance += pnl
            eq_peak = max(eq_peak, balance)
            dd = ((eq_peak - balance) / eq_peak * 100.0) if eq_peak > 0 else 0.0
            max_dd = max(max_dd, dd)
            trades.append({
                "side": side,
                "entry_time": entry_time,
                "exit_time": exit_time,
                "entry_price": entry,
                "exit_price": float(exit_price),
                "sl": float(sl),
                "tp": float(tp),
                "rr": float(rr),
                "volume": float(vol),
                "pnl": float(pnl),
                "reason": reason,
            })
            last_exit_ts = exit_time

        total = len(trades)
        wins = sum(1 for t in trades if float(t["pnl"]) > 0)
        losses = sum(1 for t in trades if float(t["pnl"]) < 0)
        gp = sum(float(t["pnl"]) for t in trades if float(t["pnl"]) > 0)
        gl = -sum(float(t["pnl"]) for t in trades if float(t["pnl"]) < 0)
        pnl_total = balance - self.initial_balance
        pf = (gp / gl) if gl > 0 else (float("inf") if gp > 0 else 0.0)
        return {
            "metrics": {
                "total_trades": total,
                "winning_trades": wins,
                "losing_trades": losses,
                "win_rate": (wins / total) if total > 0 else 0.0,
                "total_pnl": float(pnl_total),
                "profit_factor": float(pf),
                "max_drawdown_pct": float(max_dd),
                "return_pct": float((pnl_total / self.initial_balance) * 100.0 if self.initial_balance > 0 else 0.0),
                "final_balance": float(balance),
            },
            "trades": trades,
        }

    def tune_params(self, train_start: datetime, train_end: datetime) -> Dict[str, Any]:
        h1_mode = str(getattr(self.cfg, "tf_mode", "m15_m5")) == "h1_m15"
        if str(self.cfg.tune_profile).lower() == "quick":
            if h1_mode:
                grid = {
                    "min_space_pips": [5.0, 15.0],
                    "sl_buffer_pips": [3.0, 6.0],
                    "rr_target": [1.3, 1.8],
                    "min_rr": [0.9, 1.0],
                    "sl_lookback_m15": [2, 3],
                    "rsi_long_max": [70.0],
                    "rsi_short_min": [30.0],
                    "max_gap_pips_m5": [5.0, 10.0],
                    "max_hold_m5_bars": [48],
                }
            else:
                grid = {
                    "min_space_pips": [2.0, 6.0],
                    "sl_buffer_pips": [2.0, 4.0],
                    "rr_target": [1.3, 1.7],
                    "min_rr": [0.9, 1.0],
                    "sl_lookback_m15": [2, 3],
                    "rsi_long_max": [75.0],
                    "rsi_short_min": [25.0],
                    "max_gap_pips_m5": [3.0, 5.0],
                    "max_hold_m5_bars": [96],
                }
        else:
            if h1_mode:
                # H1+M15 standard: ~384 combos, targets more trades + quality
                grid = {
                    "min_space_pips": [3.0, 8.0, 15.0],
                    "sl_buffer_pips": [3.0, 6.0],
                    "rr_target": [1.2, 1.6, 2.0, 2.4],
                    "min_rr": [0.8, 1.0, 1.2],
                    "sl_lookback_m15": [2, 3],
                    "rsi_long_max": [70.0, 78.0],
                    "rsi_short_min": [22.0, 30.0],
                    "max_gap_pips_m5": [8.0, 15.0],
                    "max_hold_m5_bars": [32, 64],
                }
            else:
                # M15+M5 standard: ~576 combos, targets more trades + higher PnL
                grid = {
                    "min_space_pips": [1.0, 4.0, 8.0],
                    "sl_buffer_pips": [2.0, 5.0],
                    "rr_target": [1.2, 1.6, 2.0, 2.4],
                    "min_rr": [0.8, 1.0, 1.2],
                    "sl_lookback_m15": [2, 3],
                    "rsi_long_max": [70.0, 78.0],
                    "rsi_short_min": [22.0, 30.0],
                    "max_gap_pips_m5": [3.0, 7.0],
                    "max_hold_m5_bars": [72, 144],
                }
        keys = list(grid.keys())
        best: Optional[Dict[str, Any]] = None
        is_standard = str(self.cfg.tune_profile).lower() == "standard"
        for vals in itertools.product(*[grid[k] for k in keys]):
            params = {k: v for k, v in zip(keys, vals)}
            out = self._simulate_window(train_start, train_end, params)
            m = out["metrics"]
            if int(m["total_trades"]) < int(self.cfg.min_trades_train):
                continue
            # standard mode: prioritize total PnL + trade count; quick: prioritize PF
            if is_standard:
                score = (float(m["total_pnl"]), int(m["total_trades"]), float(m["profit_factor"]), float(m["win_rate"]))
            else:
                score = (float(m["profit_factor"]), float(m["total_pnl"]), int(m["total_trades"]), float(m["win_rate"]))
            if best is None or score > best["score"]:
                best = {"params": params, "metrics": m, "score": score}
        if best is None:
            params = {
                "min_space_pips": self.cfg.min_space_pips,
                "sl_buffer_pips": self.cfg.sl_buffer_pips,
                "rr_target": self.cfg.rr_target,
                "min_rr": self.cfg.min_rr,
                "sl_lookback_m15": self.cfg.sl_lookback_m15,
                "rsi_long_max": self.cfg.rsi_long_max,
                "rsi_short_min": self.cfg.rsi_short_min,
                "max_gap_pips_m5": self.cfg.max_gap_pips_m5,
                "max_hold_m5_bars": self.cfg.max_hold_m5_bars,
            }
            out = self._simulate_window(train_start, train_end, params)
            best = {"params": params, "metrics": out["metrics"], "score": (0.0, 0.0, 0, 0.0)}
        return best


def _compute_extra_ratios(trades: List[Dict[str, Any]], initial_capital: float, total_pnl: float, max_dd_pct: float) -> Dict[str, float]:
    pnl = np.array([float(t.get("pnl", 0.0)) for t in trades], dtype=np.float64) if trades else np.array([], dtype=np.float64)
    sharpe = 0.0
    sortino = 0.0
    calmar = 0.0
    if pnl.size > 1:
        std = float(np.std(pnl))
        if std > 0:
            sharpe = float(np.mean(pnl) / std * math.sqrt(pnl.size))
        downside = pnl[pnl < 0]
        if downside.size > 0:
            dstd = float(np.std(downside))
            if dstd > 0:
                sortino = float(np.mean(pnl) / dstd * math.sqrt(pnl.size))
    ret_pct = float((total_pnl / initial_capital) * 100.0) if initial_capital > 0 else 0.0
    if max_dd_pct > 0:
        calmar = float(ret_pct / max_dd_pct)
    return {"sharpe_ratio": sharpe, "sortino_ratio": sortino, "calmar_ratio": calmar}


def _write_dashboard_payload(
    base: Path,
    strategy_name: str,
    symbol: str,
    initial_capital: float,
    windows: Dict[str, Dict[str, datetime]],
    test_metrics: Dict[str, Any],
    test_trades: List[Dict[str, Any]],
) -> Path:
    total_trades = int(test_metrics.get("total_trades", 0))
    wins = int(test_metrics.get("winning_trades", 0))
    losses = int(test_metrics.get("losing_trades", 0))
    total_pnl = float(test_metrics.get("total_pnl", 0.0))
    max_dd_pct = float(test_metrics.get("max_drawdown_pct", 0.0))
    pf = float(test_metrics.get("profit_factor", 0.0))
    avg_trade = float(total_pnl / total_trades) if total_trades > 0 else 0.0
    avg_win = float(np.mean([float(t.get("pnl", 0.0)) for t in test_trades if float(t.get("pnl", 0.0)) > 0])) if wins > 0 else 0.0
    avg_loss = float(np.mean([float(t.get("pnl", 0.0)) for t in test_trades if float(t.get("pnl", 0.0)) < 0])) if losses > 0 else 0.0
    largest_win = float(max([float(t.get("pnl", 0.0)) for t in test_trades], default=0.0))
    largest_loss = float(min([float(t.get("pnl", 0.0)) for t in test_trades], default=0.0))
    ratios = _compute_extra_ratios(test_trades, initial_capital, total_pnl, max_dd_pct)

    dashboard_trades: List[Dict[str, Any]] = []
    for t in test_trades:
        direction = "long" if str(t.get("side", "")).upper() == "BUY" else "short"
        entry_ts = int(t.get("entry_time", 0))
        exit_ts = int(t.get("exit_time", 0))
        pnl_val = float(t.get("pnl", 0.0))
        dashboard_trades.append(
            {
                "entry_time": datetime.fromtimestamp(entry_ts, tz=UTC).isoformat() if entry_ts > 0 else "",
                "entry_price": float(t.get("entry_price", 0.0)),
                "exit_time": datetime.fromtimestamp(exit_ts, tz=UTC).isoformat() if exit_ts > 0 else "",
                "exit_price": float(t.get("exit_price", 0.0)),
                "direction": direction,
                "position_size": float(t.get("volume", 0.0)),
                "pnl": pnl_val,
                "pnl_percent": (pnl_val / initial_capital) if initial_capital > 0 else 0.0,
                "exit_reason": str(t.get("reason", "")),
                "ml_confidence": 0.0,
            }
        )

    strategy_payload = {
        "symbol": symbol,
        "strategy_name": strategy_name,
        "total_trades": total_trades,
        "winning_trades": wins,
        "losing_trades": losses,
        "win_rate": float(test_metrics.get("win_rate", 0.0)),
        "total_pnl": total_pnl,
        "adjusted_total_pnl": total_pnl,
        "max_drawdown": max_dd_pct / 100.0,
        "sharpe_ratio": float(ratios["sharpe_ratio"]),
        "sortino_ratio": float(ratios["sortino_ratio"]),
        "calmar_ratio": float(ratios["calmar_ratio"]),
        "profit_factor": pf,
        "avg_trade_pnl": avg_trade,
        "avg_win_pnl": avg_win,
        "avg_loss_pnl": avg_loss,
        "largest_win": largest_win,
        "largest_loss": largest_loss,
        "initial_capital": float(initial_capital),
        "compensated_trades": 0,
        "compensation_ratio": 0.0,
        "trades": dashboard_trades,
        "training_period": {
            "start_date": windows["train"]["start"].date().isoformat(),
            "end_date": windows["train"]["end"].date().isoformat(),
            "timeframe": "M15",
        },
        "validation_period": {
            "start_date": windows["validation"]["start"].date().isoformat(),
            "end_date": windows["validation"]["end"].date().isoformat(),
            "timeframe": "M15",
        },
        "test_period": {
            "start_date": windows["test"]["start"].date().isoformat(),
            "end_date": windows["test"]["end"].date().isoformat(),
            "timeframe": "M15",
        },
    }

    symbol_payload = {"symbol": symbol, "strategies": {strategy_name: strategy_payload}}
    dashboard_dir = base / "TRADER-HEIKEN-ML-VERSION-5.0" / "descarga_datos" / "data" / "dashboard_results"
    dashboard_dir.mkdir(parents=True, exist_ok=True)
    out_symbol = dashboard_dir / f"{symbol}_results.json"
    out_symbol.write_text(json.dumps(symbol_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    global_summary = {
        "timestamp": datetime.now(UTC).isoformat(),
        "total_symbols": 1,
        "period": strategy_payload["test_period"],
        "training_period": strategy_payload["training_period"],
        "validation_period": strategy_payload["validation_period"],
        "metrics": {
            "total_pnl": total_pnl,
            "total_trades": total_trades,
            "avg_win_rate": float(test_metrics.get("win_rate", 0.0) * 100.0),
        },
        "strategy": strategy_name,
    }
    (dashboard_dir / "global_summary.json").write_text(json.dumps(global_summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_symbol


def mt5_connect(cfg: StrategyCfg) -> None:
    login = os.getenv("MT5_LOGIN") or os.getenv("DERIV_LOGIN")
    password = os.getenv("MT5_PASSWORD") or os.getenv("DERIV_PASSWORD")
    server = os.getenv("MT5_SERVER") or os.getenv("DERIV_SERVER")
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
    if not mt5.symbol_select(cfg.symbol, True):
        raise RuntimeError(f"symbol_select failed: {mt5.last_error()}")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Backtest no-overlap for Forex Heikin-Ashi Multi-Temporalidad strategy")
    ap.add_argument("--symbol", default="EURUSD")
    ap.add_argument("--train-start-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--train-end-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--valid-start-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--valid-end-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--start-date", required=True, help="YYYY-MM-DD (test start)")
    ap.add_argument("--end-date", required=True, help="YYYY-MM-DD (test end)")
    ap.add_argument("--initial-balance", type=float, default=10000.0)
    ap.add_argument("--risk-per-trade", type=float, default=0.005)
    ap.add_argument("--allowed-hours-utc", default="13,14,15,16,17")
    ap.add_argument("--tune-profile", choices=["standard", "quick"], default="standard")
    ap.add_argument("--min-trades-train", type=int, default=8)
    ap.add_argument("--equity-max-notional-leverage", type=float, default=1.0)
    ap.add_argument("--tf-mode", choices=["m15_m5", "h1_m15"], default="m15_m5",
                    help="Timeframe mode: m15_m5 = M15 entry + M5 confirm (default); h1_m15 = H1 entry + M15 confirm")
    ap.add_argument("--write-dashboard", type=int, choices=[0, 1], default=1, help="Write results to dashboard_results")
    ap.add_argument("--output", default="bots/resultados/forex_heikin_ashi_mt_no_overlap.json")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    base = Path(__file__).resolve().parents[1]
    load_env(base)
    cfg = StrategyCfg(
        symbol=str(args.symbol),
        risk_per_trade=float(args.risk_per_trade),
        allowed_hours_utc=str(args.allowed_hours_utc),
        tune_profile=str(args.tune_profile),
        min_trades_train=int(args.min_trades_train),
        equity_max_notional_leverage=float(args.equity_max_notional_leverage),
        tf_mode=str(args.tf_mode),
    )
    windows = build_non_overlapping_windows(
        train_start_date=args.train_start_date,
        train_end_date=args.train_end_date,
        valid_start_date=args.valid_start_date,
        valid_end_date=args.valid_end_date,
        test_start_date=args.start_date,
        test_end_date=args.end_date,
    )
    mt5_connect(cfg)
    try:
        bt = ForexHeikinAshiMTBacktester(cfg=cfg, initial_balance=float(args.initial_balance))
        tuned = bt.tune_params(windows["train"]["start"], windows["train"]["end"])
        validation = bt._simulate_window(windows["validation"]["start"], windows["validation"]["end"], tuned["params"])
        test = bt._simulate_window(windows["test"]["start"], windows["test"]["end"], tuned["params"])
    finally:
        mt5.shutdown()

    payload = {
        "strategy": "forex_heikin_ashi_multi_temporalidad",
        "symbol": cfg.symbol,
        "generated_at": datetime.now(UTC).isoformat(),
        "split_integrity": {
            "train_validation_no_overlap": windows["train"]["end"] < windows["validation"]["start"],
            "validation_test_no_overlap": windows["validation"]["end"] < windows["test"]["start"],
        },
        "windows": {
            "train": {
                "start_date": windows["train"]["start"].date().isoformat(),
                "end_date": windows["train"]["end"].date().isoformat(),
            },
            "validation": {
                "start_date": windows["validation"]["start"].date().isoformat(),
                "end_date": windows["validation"]["end"].date().isoformat(),
            },
            "test": {
                "start_date": windows["test"]["start"].date().isoformat(),
                "end_date": windows["test"]["end"].date().isoformat(),
            },
        },
        "config": asdict(cfg),
        "best_params_from_train": tuned["params"],
        "train_metrics": tuned["metrics"],
        "validation_metrics": validation["metrics"],
        "backtest_metrics": test["metrics"],
        "validation_trades": validation["trades"],
        "backtest_trades": test["trades"],
    }
    out = (base / args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    dashboard_file: Optional[Path] = None
    if bool(int(args.write_dashboard)):
        dashboard_file = _write_dashboard_payload(
            base=base,
            strategy_name="ForexHeikinAshiMultiTemporalidad",
            symbol=cfg.symbol,
            initial_capital=float(args.initial_balance),
            windows=windows,
            test_metrics=test["metrics"],
            test_trades=test["trades"],
        )

    vm = validation["metrics"]
    tm = test["metrics"]
    print("Backtest completed (no overlap):")
    print(f"  Symbol: {cfg.symbol}")
    print(f"  Validation: trades={vm['total_trades']} wr={vm['win_rate']*100:.2f}% pnl={vm['total_pnl']:.2f} pf={vm['profit_factor']:.2f} dd={vm['max_drawdown_pct']:.2f}%")
    print(f"  Backtest:   trades={tm['total_trades']} wr={tm['win_rate']*100:.2f}% pnl={tm['total_pnl']:.2f} pf={tm['profit_factor']:.2f} dd={tm['max_drawdown_pct']:.2f}%")
    print(f"  Output: {out}")
    if dashboard_file is not None:
        print(f"  Dashboard: {dashboard_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
