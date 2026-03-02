#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import MetaTrader5 as mt5
import numpy as np

from expert_tm_v75_agent import Cfg, ML_OK, adx, atr, ema, ha, load_env, patt, rsi, trend

if ML_OK:
    from sklearn.linear_model import SGDClassifier
    from sklearn.preprocessing import StandardScaler
else:
    SGDClassifier = None
    StandardScaler = None


@dataclass
class Position:
    side: str
    entry_time: int
    entry_price: float
    sl: float
    tp: float
    risk_distance: float
    volume: float
    conf: int
    patterns: List[str]


def _parse_utc_date(value: str, end_of_day: bool = False) -> datetime:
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
    train_start_dt = _parse_utc_date(train_start_date, end_of_day=False)
    train_end_dt = _parse_utc_date(train_end_date, end_of_day=True)
    valid_start_dt = _parse_utc_date(valid_start_date, end_of_day=False)
    valid_end_dt = _parse_utc_date(valid_end_date, end_of_day=True)
    test_start_dt = _parse_utc_date(test_start_date, end_of_day=False)
    test_end_dt = _parse_utc_date(test_end_date, end_of_day=True)

    if train_start_dt >= train_end_dt:
        raise ValueError("Invalid training window: train-start-date must be before train-end-date")
    if valid_start_dt >= valid_end_dt:
        raise ValueError("Invalid validation window: valid-start-date must be before valid-end-date")
    if test_start_dt >= test_end_dt:
        raise ValueError("Invalid test window: start-date must be before end-date")
    if train_end_dt >= valid_start_dt:
        raise ValueError(
            f"Training/Validation overlap detected: train_end={train_end_dt.date()} must be before valid_start={valid_start_dt.date()}"
        )
    if valid_end_dt >= test_start_dt:
        raise ValueError(
            f"Validation/Test overlap detected: valid_end={valid_end_dt.date()} must be before test_start={test_start_dt.date()}"
        )

    return {
        "train": {"start": train_start_dt, "end": train_end_dt},
        "validation": {"start": valid_start_dt, "end": valid_end_dt},
        "test": {"start": test_start_dt, "end": test_end_dt},
    }


class ExpertTMV75Backtester:
    def __init__(
        self,
        base: Path,
        cfg: Cfg,
        train_start_dt: datetime,
        train_end_dt: datetime,
        valid_start_dt: datetime,
        valid_end_dt: datetime,
        test_start_dt: datetime,
        test_end_dt: datetime,
        initial_balance: float,
        spread: float,
        output_path: Path,
    ):
        self.base = base
        self.cfg = cfg
        self.train_start_dt = train_start_dt
        self.train_end_dt = train_end_dt
        self.valid_start_dt = valid_start_dt
        self.valid_end_dt = valid_end_dt
        self.test_start_dt = test_start_dt
        self.test_end_dt = test_end_dt
        self.initial_balance = float(initial_balance)
        self.spread = float(spread)
        self.output_path = output_path

        self.scaler = None
        self.model = None
        self.ml_val_acc = 0.0
        self.pattern_edges: Dict[str, Dict[str, float]] = {}

        self.balance = float(initial_balance)
        self.eq_peak = float(initial_balance)
        self.max_dd = 0.0
        self.halted = False
        self.halt_reason = ""

        self.position: Optional[Position] = None
        self.trades: List[Dict[str, Any]] = []

        self.symbol_info = None
        self.tick_value = 0.0
        self.tick_size = 0.0
        self.volume_min = 0.0
        self.volume_max = 0.0
        self.volume_step = 0.0
        self.allowed_hours_utc = self._parse_allowed_hours(self.cfg.allowed_hours_utc)

    def _parse_allowed_hours(self, raw: str) -> set[int]:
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

    def _load_pattern_edges(self) -> None:
        report = self.base / "descarga_datos" / "logs" / "expert_tm_v75_pattern_report.json"
        if not report.exists():
            self.pattern_edges = {}
            return
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
            side_stats = data.get("side_pattern_stats", {}) if isinstance(data, dict) else {}
            edges: Dict[str, Dict[str, float]] = {}
            for k, v in side_stats.items():
                if not isinstance(v, dict):
                    continue
                if float(v.get("trades", 0)) >= float(self.cfg.pattern_min_samples):
                    edges[k] = v
            self.pattern_edges = edges
        except Exception:
            self.pattern_edges = {}

    def _pattern_bonus(self, side: str, patterns: set[str]) -> int:
        bonus = 0
        for p in patterns:
            stats = self.pattern_edges.get(f"{side}:{p}")
            if not stats:
                continue
            edge = float(stats.get("win_rate", 0.5)) - 0.5
            bonus += int(max(-8, min(8, edge * 30)))
        return bonus

    def _mt5_init(self) -> None:
        login = os.getenv("DERIV_LOGIN") or os.getenv("MT5_LOGIN")
        password = os.getenv("DERIV_PASSWORD") or os.getenv("MT5_PASSWORD")
        server = os.getenv("DERIV_SERVER") or os.getenv("MT5_SERVER")
        mt5_path = os.getenv("MT5_PATH", "").strip()
        timeout_ms = int(os.getenv("AGENT_MT5_INIT_TIMEOUT_MS", "20000"))
        portable = os.getenv("AGENT_MT5_PORTABLE", "0").strip().lower() in ("1", "true", "yes")
        init_kwargs: Dict[str, Any] = {"timeout": timeout_ms, "portable": portable}
        if mt5_path:
            init_kwargs["path"] = mt5_path

        ok = False
        if login and password and server:
            ok = mt5.initialize(login=int(login), password=password, server=server, **init_kwargs)
        if not ok:
            ok = mt5.initialize(**init_kwargs)
        if not ok:
            raise RuntimeError(f"MT5 init failed: {mt5.last_error()}")
        if not mt5.symbol_select(self.cfg.symbol, True):
            raise RuntimeError(f"Symbol select failed: {mt5.last_error()}")

        info = mt5.symbol_info(self.cfg.symbol)
        if info is None:
            raise RuntimeError(f"symbol_info unavailable: {self.cfg.symbol}")
        self.symbol_info = info
        self.tick_value = float(info.trade_tick_value or 0.0)
        self.tick_size = float(info.trade_tick_size or 0.0)
        self.volume_min = float(info.volume_min or 0.0)
        self.volume_max = float(info.volume_max or 0.0)
        self.volume_step = float(info.volume_step or 0.0)
        if self.tick_value <= 0 or self.tick_size <= 0:
            raise RuntimeError("Invalid symbol tick settings (tick_value/tick_size)")

    def _rates_range(self, timeframe: int, start_dt: datetime, end_dt: datetime):
        rates = mt5.copy_rates_range(self.cfg.symbol, timeframe, start_dt, end_dt)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No rates for tf={timeframe}")
        return rates

    def _prepare_training_model(self) -> Dict[str, Any]:
        """
        Train ML once using only the explicit training window.
        No retraining is done during the test window (strict OOS).
        """
        if not ML_OK:
            return {"ml_enabled": False, "train_bars": 0}

        rates_train = self._rates_range(mt5.TIMEFRAME_M15, self.train_start_dt, self.train_end_dt)
        t = rates_train["time"].astype(np.int64)
        o = rates_train["open"].astype(np.float64)
        h = rates_train["high"].astype(np.float64)
        l = rates_train["low"].astype(np.float64)
        c = rates_train["close"].astype(np.float64)
        self._ml_train(t, o, h, l, c)
        return {
            "ml_enabled": self.model is not None and self.scaler is not None and float(self.ml_val_acc) >= float(self.cfg.min_ml_quality),
            "train_bars": int(len(t)),
            "ml_val_acc": float(self.ml_val_acc),
        }

    def _ml_train(self, t, o, h, l, c) -> None:
        if not ML_OK or c.size < 500:
            self.ml_val_acc = 0.0
            return
        e20, e50, rs, at = ema(c, 20), ema(c, 50), rsi(c, 14), atr(h, l, c, 14)
        ad = adx(h, l, c, 14)
        ho, hc = ha(o, h, l, c)
        ha_col = np.where(hc > ho, 1.0, np.where(hc < ho, -1.0, 0.0))
        ha_run = np.ones(c.size, dtype=np.float64)
        for _k in range(1, c.size):
            if ha_col[_k] == ha_col[_k-1] and ha_col[_k] != 0.0:
                ha_run[_k] = ha_run[_k-1] + 1.0
        X, y = [], []
        for i in range(55, c.size - 4):
            if np.isnan(e20[i]) or np.isnan(e50[i]) or np.isnan(rs[i]) or np.isnan(at[i]) or at[i] <= 0:
                continue
            if c[i] == 0 or c[i-1] == 0 or c[i-4] == 0 or i < 10 or c[i-10] == 0:
                continue
            r1  = (c[i]-c[i-1])/c[i-1]
            r4  = (c[i]-c[i-4])/c[i-4]
            eg  = (e20[i]-e50[i])/c[i]
            rn  = rs[i]/100.0
            ar  = at[i]/c[i]
            hb  = (hc[i]-ho[i])/c[i]
            hf  = 1.0 if (ha_col[i] != ha_col[i-1] and ha_col[i] != 0.0) else 0.0
            hr  = min(ha_run[i], 10.0) / 10.0
            adxn = ad[i]/100.0 if not np.isnan(ad[i]) else 0.5
            crange = h[i] - l[i]
            br  = abs(c[i]-o[i]) / crange if crange > 0 else 0.0
            h20 = float(np.max(h[i-20:i+1]))
            l20 = float(np.min(l[i-20:i+1]))
            dh  = (h20 - c[i]) / c[i]
            dl  = (c[i] - l20) / c[i]
            r20 = h20 - l20
            pp  = (c[i] - l20) / r20 if r20 > 0 else 0.5
            m10 = (c[i]-c[i-10])/c[i-10]
            X.append([r1, r4, eg, rn, ar, hb, hf, hr, adxn, br, dh, dl, pp, m10])
            y.append(1 if c[i+4] > c[i] + 0.25*at[i] else 0)
        if len(X) < 150:
            self.ml_val_acc = 0.0
            return
        X = np.array(X)
        y = np.array(y)
        split = int(len(X) * 0.8)
        scaler = StandardScaler().fit(X[:split])
        model = SGDClassifier(loss="log_loss", random_state=42, max_iter=2500, class_weight="balanced")
        model.fit(scaler.transform(X[:split]), y[:split])
        acc = float(np.mean(model.predict(scaler.transform(X[split:])) == y[split:])) if len(X[split:]) else 0.0
        self.scaler = scaler
        self.model = model
        self.ml_val_acc = acc

    def _ml_probs(self, o, h, l, c):
        ml_qualified = (
            self.model is not None
            and self.scaler is not None
            and float(self.ml_val_acc) >= float(self.cfg.min_ml_quality)
        )
        if not ml_qualified:
            return 0.5, 0.5, []
        e20, e50, rs, at = ema(c, 20), ema(c, 50), rsi(c, 14), atr(h, l, c, 14)
        ad = adx(h, l, c, 14)
        ho, hc = ha(o, h, l, c)
        ha_col = np.where(hc > ho, 1.0, np.where(hc < ho, -1.0, 0.0))
        ha_run = np.ones(c.size, dtype=np.float64)
        for _k in range(1, c.size):
            if ha_col[_k] == ha_col[_k-1] and ha_col[_k] != 0.0:
                ha_run[_k] = ha_run[_k-1] + 1.0
        i = c.size - 1
        if (c[i] == 0 or c[i-1] == 0 or c[i-4] == 0 or i < 10 or c[i-10] == 0
                or np.isnan(e20[i]) or np.isnan(e50[i]) or np.isnan(rs[i])
                or np.isnan(at[i]) or at[i] <= 0):
            return 0.5, 0.5, []
        r1   = (c[i]-c[i-1])/c[i-1]
        r4   = (c[i]-c[i-4])/c[i-4]
        eg   = (e20[i]-e50[i])/c[i]
        rn   = rs[i]/100.0
        ar   = at[i]/c[i]
        hb   = (hc[i]-ho[i])/c[i]
        hf   = 1.0 if (ha_col[i] != ha_col[i-1] and ha_col[i] != 0.0) else 0.0
        hr   = min(ha_run[i], 10.0) / 10.0
        adxn = ad[i]/100.0 if not np.isnan(ad[i]) else 0.5
        crange = h[i] - l[i]
        br   = abs(c[i]-o[i]) / crange if crange > 0 else 0.0
        h20  = float(np.max(h[i-20:i+1]))
        l20  = float(np.min(l[i-20:i+1]))
        dh   = (h20 - c[i]) / c[i]
        dl   = (c[i] - l20) / c[i]
        r20  = h20 - l20
        pp   = (c[i] - l20) / r20 if r20 > 0 else 0.5
        m10  = (c[i]-c[i-10])/c[i-10]
        feat = [r1, r4, eg, rn, ar, hb, hf, hr, adxn, br, dh, dl, pp, m10]
        x = np.array([feat])
        p = float(self.model.predict_proba(self.scaler.transform(x))[0, 1])
        return p, 1.0 - p, feat

    def _snapshot(self, o, h, l, c):
        e20, e50, e200, rs, at = ema(c, 20), ema(c, 50), ema(c, 200), rsi(c, 14), atr(h, l, c, 14)
        ho, hc = ha(o, h, l, c)
        col = "bull" if hc[-1] > ho[-1] else "bear" if hc[-1] < ho[-1] else "doji"
        run = 1
        for k in range(len(c) - 2, -1, -1):
            colk = "bull" if hc[k] > ho[k] else "bear" if hc[k] < ho[k] else "doji"
            if colk == col:
                run += 1
            else:
                break
        ha_body = np.abs(hc - ho)
        ha_avg = float(np.nanmean(ha_body[-20:])) if ha_body.size >= 20 else float(np.nanmean(ha_body))
        ema_gap = float(abs(e20[-1] - e50[-1]) / c[-1]) if c[-1] != 0 and (not np.isnan(e20[-1])) and (not np.isnan(e50[-1])) else 0.0
        bars_since_flip = max(0, int(run - 1))
        range20_atr = float("nan")
        if len(c) >= 20 and (not np.isnan(at[-1])) and at[-1] > 0:
            range20 = float(np.max(h[-20:]) - np.min(l[-20:]))
            range20_atr = range20 / float(at[-1])
        return {
            "trend": trend(c[-1], e20[-1], e50[-1]),
            "trend200": trend(c[-1], e50[-1], e200[-1]),
            "rsi": rs[-1],
            "atr": at[-1],
            "ha": col,
            "run": run,
            "bars_since_flip": bars_since_flip,
            "ema_gap": ema_gap,
            "ha_size": float(ha_body[-1]) if ha_body.size else 0.0,
            "ha_size_avg20": ha_avg if (not np.isnan(ha_avg)) else 0.0,
            "range20_atr": range20_atr,
        }

    def _score(self, m15, h1, h4, d1):
        t15, o15, h15, l15, c15 = m15
        t1, o1, h1v, l1, c1 = h1
        t4, o4, h4v, l4, c4 = h4
        td, od, hd, ld, cd = d1

        now_t = int(t15[-1])

        m15s = self._snapshot(o15, h15, l15, c15)
        h1s = self._snapshot(o1, h1v, l1, c1)
        h4s = self._snapshot(o4, h4v, l4, c4)
        d1s = self._snapshot(od, hd, ld, cd)
        patterns = patt(o15, h15, l15, c15)
        ml_buy, ml_sell, ml_features = self._ml_probs(o15, h15, l15, c15)
        ml_qualified = (
            self.model is not None
            and self.scaler is not None
            and float(self.ml_val_acc) >= float(self.cfg.min_ml_quality)
        )

        def side_score(side: str):
            s = 0
            if side == "BUY":
                if m15s["ha"] == "bull" and m15s["run"] >= 2:
                    s += 15
                if "bull_engulf" in patterns or "break_up" in patterns:
                    s += 20
                if 45 <= m15s["rsi"] <= 72:
                    s += 10
                if m15s["trend"] == "bullish":
                    s += 8
                if m15s["trend"] == "bearish":
                    s -= 8
                if h1s["trend"] == "bullish":
                    s += 15
                if h1s["trend"] == "bearish":
                    s -= 10
                if h4s["trend"] == "bullish":
                    s += 20
                if h4s["trend"] == "bearish":
                    s -= 12
                if d1s["trend"] == "bullish":
                    s += 15
                if d1s["trend"] == "bearish":
                    s -= 20
                s += int((ml_buy - 0.5) * float(self.cfg.ml_score_weight))
                s += self._pattern_bonus("BUY", patterns)
                return s, ml_buy
            if m15s["ha"] == "bear" and m15s["run"] >= 2:
                s += 15
            if "bear_engulf" in patterns or "break_down" in patterns:
                s += 20
            if 28 <= m15s["rsi"] <= 55:
                s += 10
            if m15s["trend"] == "bearish":
                s += 8
            if m15s["trend"] == "bullish":
                s -= 8
            if h1s["trend"] == "bearish":
                s += 15
            if h1s["trend"] == "bullish":
                s -= 10
            if h4s["trend"] == "bearish":
                s += 20
            if h4s["trend"] == "bullish":
                s -= 12
            if d1s["trend"] == "bearish":
                s += 15
            if d1s["trend"] == "bullish":
                s -= 20
            s += int((ml_sell - 0.5) * float(self.cfg.ml_score_weight))
            s += self._pattern_bonus("SELL", patterns)
            return s, ml_sell

        bs, bp = side_score("BUY")
        ss, sp = side_score("SELL")
        side, conf, prob = ("BUY", bs, bp) if bs >= ss else ("SELL", ss, sp)
        aligned = (side == "BUY" and d1s["trend"] == "bullish") or (side == "SELL" and d1s["trend"] == "bearish")
        th = self.cfg.conf_align if aligned else self.cfg.conf_counter
        if (not ml_qualified) and (not bool(self.cfg.require_ml_for_entry)):
            th += int(self.cfg.ml_unqualified_conf_penalty)
        if (not aligned) and prob < 0.62:
            th += 8
        trend_votes_buy = int((m15s["trend"] == "bullish") + (h1s["trend"] == "bullish") + (h4s["trend"] == "bullish") + (d1s["trend"] == "bullish"))
        trend_votes_sell = int((m15s["trend"] == "bearish") + (h1s["trend"] == "bearish") + (h4s["trend"] == "bearish") + (d1s["trend"] == "bearish"))
        trend_votes = trend_votes_buy if side == "BUY" else trend_votes_sell
        ml_edge = abs(ml_buy - ml_sell)
        atr_hist = atr(h15, l15, c15, 14)
        atr_valid = atr_hist[~np.isnan(atr_hist)]
        atr_median = float(np.median(atr_valid[-192:])) if atr_valid.size >= 40 else float("nan")
        atr_ratio = (m15s["atr"] / atr_median) if (not np.isnan(m15s["atr"]) and not np.isnan(atr_median) and atr_median > 0) else 1.0
        spread_atr_ratio = (self.spread / m15s["atr"]) if (m15s["atr"] and (not np.isnan(m15s["atr"])) and m15s["atr"] > 0) else float("inf")
        gates: List[str] = []
        bar_hour_utc = datetime.fromtimestamp(int(now_t), tz=UTC).hour
        if self.allowed_hours_utc and bar_hour_utc not in self.allowed_hours_utc:
            gates.append("session")
        if self.spread > self.cfg.spread_max:
            gates.append("spread_abs")
        if conf < th:
            gates.append("conf")
        if ml_qualified and ml_edge < self.cfg.min_ml_edge:
            gates.append("ml_edge")
        if ml_qualified:
            ml_prob_th = float(self.cfg.min_ml_prob_align) if aligned else float(self.cfg.min_ml_prob_counter)
            if prob < ml_prob_th:
                gates.append("ml_prob")
        elif bool(self.cfg.require_ml_for_entry):
            gates.append("ml_unqualified")
        if atr_ratio < self.cfg.min_atr_ratio or atr_ratio > self.cfg.max_atr_ratio:
            gates.append("atr_regime")
        if spread_atr_ratio > self.cfg.max_spread_atr_ratio:
            gates.append("spread_atr")
        if trend_votes < int(self.cfg.min_trend_votes):
            gates.append("trend_votes")
        if m15s.get("ema_gap", 0.0) < float(self.cfg.min_ema_gap):
            gates.append("ema_gap")
        ha_avg20 = float(m15s.get("ha_size_avg20", 0.0))
        if ha_avg20 > 0 and float(m15s.get("ha_size", 0.0)) < (ha_avg20 * float(self.cfg.ha_impulse_mult)):
            gates.append("ha_impulse")
        expected_ha = "bull" if side == "BUY" else "bear"
        if m15s.get("ha") != expected_ha:
            gates.append("ha_dir")
        if int(m15s.get("bars_since_flip", 999)) > int(self.cfg.max_bars_since_ha_flip):
            gates.append("ha_stale")
        if bool(self.cfg.require_m15_ema200_alignment):
            if (side == "BUY" and m15s.get("trend200") != "bullish") or (side == "SELL" and m15s.get("trend200") != "bearish"):
                gates.append("m15_ema200")
        range20_atr = float(m15s.get("range20_atr", float("nan")))
        rsi_now = float(m15s.get("rsi", float("nan")))
        if (side == "BUY" and (not np.isnan(rsi_now)) and rsi_now > float(self.cfg.max_rsi_buy)) or (
            side == "SELL" and (not np.isnan(rsi_now)) and rsi_now < float(self.cfg.min_rsi_sell)
        ):
            gates.append("rsi_extreme")
        sideways_range = (not np.isnan(range20_atr)) and (range20_atr < float(self.cfg.min_range20_atr))
        sideways_rsi = (
            (not np.isnan(rsi_now))
            and (abs(rsi_now - 50.0) <= float(self.cfg.rsi_sideways_band))
            and (m15s.get("trend") == "neutral")
            and (h1s.get("trend") == "neutral")
        )
        sideways_detected = bool(sideways_range or sideways_rsi)
        if sideways_detected:
            gates.append("sideways")
        h4_aligned = ((side == "BUY") and (h4s.get("trend") == "bullish")) or ((side == "SELL") and (h4s.get("trend") == "bearish"))
        if bool(self.cfg.require_h4_alignment) and (not h4_aligned):
            gates.append("h4_align")
        if gates:
            side = "NONE"
        return {
            "side": side,
            "conf": int(conf),
            "time": now_t,
            "spread": float(self.spread),
            "spread_atr_ratio": float(spread_atr_ratio),
            "atr_ratio": float(atr_ratio),
            "ml_edge": float(ml_edge),
            "ml_qualified": bool(ml_qualified),
            "trend_votes": int(trend_votes),
            "gates": gates,
            "m15": m15s,
            "h1": h1s,
            "h4": h4s,
            "d1": d1s,
            "patterns": sorted(list(patterns)),
            "h4_aligned": h4_aligned,
            "sideways_detected": sideways_detected,
        }

    def _volume(self, entry: float, sl: float) -> float:
        risk_money = self.balance * float(self.cfg.risk)
        dist = abs(entry - sl)
        if dist <= 0 or self.tick_value <= 0 or self.tick_size <= 0:
            return 0.0
        money_per_lot = (dist / self.tick_size) * self.tick_value
        if money_per_lot <= 0:
            return 0.0
        raw = risk_money / money_per_lot
        step = self.volume_step if self.volume_step > 0 else 0.1
        vol = math.floor(raw / step) * step
        if self.volume_min > 0:
            vol = max(self.volume_min, vol)
        if self.volume_max > 0:
            vol = min(self.volume_max, vol)
        return round(float(vol), 2)

    def _update_drawdown(self, unrealized: float = 0.0) -> None:
        eq = self.balance + float(unrealized)
        if eq > self.eq_peak:
            self.eq_peak = eq
        dd = 0.0 if self.eq_peak <= 0 else ((self.eq_peak - eq) / self.eq_peak) * 100.0
        self.max_dd = max(self.max_dd, dd)
        if dd >= float(self.cfg.max_dd):
            self.halted = True
            self.halt_reason = f"drawdown_limit_reached_{dd:.2f}"

    def _usd_per_price(self, volume: float) -> float:
        return volume * (self.tick_value / self.tick_size)

    def _manage_position(self, c_now: float, l_now: float, h_now: float, atr15: float, t_now: int) -> None:
        if self.position is None:
            return
        p = self.position
        usd_per_price = self._usd_per_price(p.volume)
        if usd_per_price <= 0:
            return

        if p.side == "BUY":
            g = c_now - p.entry_price
            profit_usd = g * usd_per_price
            be = p.entry_price + 0.05 * p.risk_distance
            if g >= self.cfg.be_r * p.risk_distance and p.sl < be:
                p.sl = be
            candidates: List[float] = []
            tr = c_now - self.cfg.tr_atr * atr15
            if (g >= 1.2 * p.risk_distance or profit_usd >= self.cfg.trail_usd_trigger) and tr > p.sl and tr < c_now:
                candidates.append(float(tr))
            if profit_usd >= self.cfg.trail_usd_trigger:
                step = max(1.0, float(self.cfg.trail_usd_step))
                lock_usd = math.floor(profit_usd / step) * step
                price_move = lock_usd / usd_per_price if usd_per_price > 0 else 0.0
                lock_sl = p.entry_price + price_move
                if lock_sl > p.sl and lock_sl < c_now:
                    candidates.append(float(lock_sl))
            if candidates:
                p.sl = max(candidates)

            hit_sl = l_now <= p.sl
            hit_tp = h_now >= p.tp
            if hit_sl and hit_tp:
                exit_price, reason = p.sl, "sl_tp_same_bar"
            elif hit_sl:
                exit_price, reason = p.sl, "stop_loss"
            elif hit_tp:
                exit_price, reason = p.tp, "take_profit"
            else:
                return
            pnl = (exit_price - p.entry_price) * usd_per_price
        else:
            g = p.entry_price - c_now
            profit_usd = g * usd_per_price
            be = p.entry_price - 0.05 * p.risk_distance
            if g >= self.cfg.be_r * p.risk_distance and (p.sl <= 0 or p.sl > be):
                p.sl = be
            candidates = []
            tr = c_now + self.cfg.tr_atr * atr15
            if (g >= 1.2 * p.risk_distance or profit_usd >= self.cfg.trail_usd_trigger) and (p.sl <= 0 or tr < p.sl) and tr > c_now:
                candidates.append(float(tr))
            if profit_usd >= self.cfg.trail_usd_trigger:
                step = max(1.0, float(self.cfg.trail_usd_step))
                lock_usd = math.floor(profit_usd / step) * step
                price_move = lock_usd / usd_per_price if usd_per_price > 0 else 0.0
                lock_sl = p.entry_price - price_move
                if (p.sl <= 0 or lock_sl < p.sl) and lock_sl > c_now:
                    candidates.append(float(lock_sl))
            if candidates:
                p.sl = min(candidates)

            hit_sl = h_now >= p.sl
            hit_tp = l_now <= p.tp
            if hit_sl and hit_tp:
                exit_price, reason = p.sl, "sl_tp_same_bar"
            elif hit_sl:
                exit_price, reason = p.sl, "stop_loss"
            elif hit_tp:
                exit_price, reason = p.tp, "take_profit"
            else:
                return
            pnl = (p.entry_price - exit_price) * usd_per_price

        self.balance += pnl
        self.trades.append(
            {
                "side": p.side,
                "entry_time": p.entry_time,
                "exit_time": int(t_now),
                "entry_price": float(p.entry_price),
                "exit_price": float(exit_price),
                "volume": float(p.volume),
                "pnl": float(pnl),
                "conf": int(p.conf),
                "patterns": p.patterns,
                "reason": reason,
            }
        )
        self.position = None

    def _simulate(self, rates_m15, rates_h1, rates_h4, rates_d1, start_dt: datetime, end_dt: datetime):
        t15 = rates_m15["time"].astype(np.int64)
        o15 = rates_m15["open"].astype(np.float64)
        h15 = rates_m15["high"].astype(np.float64)
        l15 = rates_m15["low"].astype(np.float64)
        c15 = rates_m15["close"].astype(np.float64)

        t1 = rates_h1["time"].astype(np.int64)
        o1 = rates_h1["open"].astype(np.float64)
        h1 = rates_h1["high"].astype(np.float64)
        l1 = rates_h1["low"].astype(np.float64)
        c1 = rates_h1["close"].astype(np.float64)

        t4 = rates_h4["time"].astype(np.int64)
        o4 = rates_h4["open"].astype(np.float64)
        h4 = rates_h4["high"].astype(np.float64)
        l4 = rates_h4["low"].astype(np.float64)
        c4 = rates_h4["close"].astype(np.float64)

        td = rates_d1["time"].astype(np.int64)
        od = rates_d1["open"].astype(np.float64)
        hd = rates_d1["high"].astype(np.float64)
        ld = rates_d1["low"].astype(np.float64)
        cd = rates_d1["close"].astype(np.float64)

        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())
        last_bar = 0

        for i in range(len(t15)):
            now_t = int(t15[i])
            if now_t < start_ts or now_t > end_ts:
                continue

            i1 = int(np.searchsorted(t1, now_t, side="right"))
            i4 = int(np.searchsorted(t4, now_t, side="right"))
            id1 = int(np.searchsorted(td, now_t, side="right"))

            if i < 120 or i1 < 120 or i4 < 120 or id1 < 120:
                continue

            i15_start = max(0, i - 1199)
            i1_start = max(0, i1 - 699)
            i4_start = max(0, i4 - 699)
            id1_start = max(0, id1 - 699)

            score = self._score(
                (t15[i15_start : i + 1], o15[i15_start : i + 1], h15[i15_start : i + 1], l15[i15_start : i + 1], c15[i15_start : i + 1]),
                (t1[i1_start:i1], o1[i1_start:i1], h1[i1_start:i1], l1[i1_start:i1], c1[i1_start:i1]),
                (t4[i4_start:i4], o4[i4_start:i4], h4[i4_start:i4], l4[i4_start:i4], c4[i4_start:i4]),
                (td[id1_start:id1], od[id1_start:id1], hd[id1_start:id1], ld[id1_start:id1], cd[id1_start:id1]),
            )

            had_open = self.position is not None
            atr15 = float(score["m15"]["atr"]) if not np.isnan(score["m15"]["atr"]) else 0.0
            if had_open:
                self._manage_position(c15[i], l15[i], h15[i], atr15, now_t)

            unrealized = 0.0
            if self.position is not None:
                usd_per_price = self._usd_per_price(self.position.volume)
                if self.position.side == "BUY":
                    unrealized = (c15[i] - self.position.entry_price) * usd_per_price
                else:
                    unrealized = (self.position.entry_price - c15[i]) * usd_per_price
            self._update_drawdown(unrealized=unrealized)
            if self.halted:
                break

            if had_open or self.position is not None:
                continue
            if score["time"] <= last_bar:
                continue
            last_bar = score["time"]
            if score["side"] == "NONE":
                continue
            if atr15 <= 0:
                continue

            entry_mid = c15[i]
            entry = entry_mid + (self.spread / 2.0) if score["side"] == "BUY" else entry_mid - (self.spread / 2.0)
            sd = atr15 * self.cfg.sl_atr
            tdist = atr15 * self.cfg.tp_atr
            rr = (tdist / sd) if sd > 0 else 0.0
            if rr < float(self.cfg.min_rr):
                continue
            sl = entry - sd if score["side"] == "BUY" else entry + sd
            tp = entry + tdist if score["side"] == "BUY" else entry - tdist
            volume = self._volume(entry, sl)
            if volume <= 0:
                continue
            self.position = Position(
                side=score["side"],
                entry_time=now_t,
                entry_price=float(entry),
                sl=float(sl),
                tp=float(tp),
                risk_distance=float(abs(entry - sl)),
                volume=float(volume),
                conf=int(score["conf"]),
                patterns=score["patterns"],
            )

        if self.position is not None:
            # Forced close at end/halt close.
            last_idx = int(np.searchsorted(t15, min(end_ts, int(t15[-1])), side="right") - 1)
            last_idx = max(0, min(last_idx, len(t15) - 1))
            p = self.position
            usd_per_price = self._usd_per_price(p.volume)
            if p.side == "BUY":
                pnl = (c15[last_idx] - p.entry_price) * usd_per_price
            else:
                pnl = (p.entry_price - c15[last_idx]) * usd_per_price
            self.balance += pnl
            self.trades.append(
                {
                    "side": p.side,
                    "entry_time": p.entry_time,
                    "exit_time": int(t15[last_idx]),
                    "entry_price": float(p.entry_price),
                    "exit_price": float(c15[last_idx]),
                    "volume": float(p.volume),
                    "pnl": float(pnl),
                    "conf": int(p.conf),
                    "patterns": p.patterns,
                    "reason": "forced_close_end",
                }
            )
            self.position = None

    def _reset_window_state(self) -> None:
        self.balance = float(self.initial_balance)
        self.eq_peak = float(self.initial_balance)
        self.max_dd = 0.0
        self.halted = False
        self.halt_reason = ""
        self.position = None
        self.trades = []

    def _collect_window_result(self, start_dt: datetime, end_dt: datetime, window_name: str, train_info: Dict[str, Any]) -> Dict[str, Any]:
        total = len(self.trades)
        wins = sum(1 for t in self.trades if float(t["pnl"]) > 0)
        losses = sum(1 for t in self.trades if float(t["pnl"]) < 0)
        gross_profit = sum(float(t["pnl"]) for t in self.trades if float(t["pnl"]) > 0)
        gross_loss = -sum(float(t["pnl"]) for t in self.trades if float(t["pnl"]) < 0)
        total_pnl = self.balance - self.initial_balance
        win_rate = (wins / total) if total > 0 else 0.0
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float("inf") if gross_profit > 0 else 0.0
        avg_trade = (total_pnl / total) if total > 0 else 0.0
        ret_pct = (total_pnl / self.initial_balance * 100.0) if self.initial_balance > 0 else 0.0
        pnl_arr = np.array([float(t["pnl"]) for t in self.trades], dtype=np.float64) if self.trades else np.array([])
        sharpe = 0.0
        sortino = 0.0
        if pnl_arr.size > 1:
            std = float(np.std(pnl_arr))
            if std > 0:
                sharpe = float(np.mean(pnl_arr) / std * math.sqrt(pnl_arr.size))
            downside = pnl_arr[pnl_arr < 0]
            if downside.size > 0:
                dstd = float(np.std(downside))
                if dstd > 0:
                    sortino = float(np.mean(pnl_arr) / dstd * math.sqrt(pnl_arr.size))
        calmar = float((ret_pct / self.max_dd) if self.max_dd > 0 else 0.0)
        avg_win = (gross_profit / wins) if wins > 0 else 0.0
        avg_loss = -(gross_loss / losses) if losses > 0 else 0.0
        largest_win = max((float(t["pnl"]) for t in self.trades), default=0.0)
        largest_loss = min((float(t["pnl"]) for t in self.trades), default=0.0)

        return {
            "name": window_name,
            "period": {
                "start_date": start_dt.strftime("%Y-%m-%d"),
                "end_date": end_dt.strftime("%Y-%m-%d"),
                "timeframe": "M15",
            },
            "execution": {
                "assumed_spread": self.spread,
                "initial_balance": self.initial_balance,
                "final_balance": self.balance,
                "halted": self.halted,
                "halt_reason": self.halt_reason,
                "train_bars": train_info.get("train_bars", 0),
                "ml_enabled": bool(train_info.get("ml_enabled", False)),
                "ml_val_acc": float(train_info.get("ml_val_acc", 0.0)),
            },
            "metrics": {
                "total_trades": total,
                "winning_trades": wins,
                "losing_trades": losses,
                "win_rate": win_rate,
                "total_pnl": total_pnl,
                "gross_profit": gross_profit,
                "gross_loss": gross_loss,
                "profit_factor": profit_factor,
                "avg_trade_pnl": avg_trade,
                "max_drawdown_pct": self.max_dd,
                "return_pct": ret_pct,
            },
            "stats": {
                "sharpe_ratio": sharpe,
                "sortino_ratio": sortino,
                "calmar_ratio": calmar,
                "avg_win_pnl": avg_win,
                "avg_loss_pnl": avg_loss,
                "largest_win": largest_win,
                "largest_loss": largest_loss,
            },
            "trades": list(self.trades),
        }

    def _run_window(self, start_dt: datetime, end_dt: datetime, window_name: str, train_info: Dict[str, Any]) -> Dict[str, Any]:
        self._reset_window_state()
        buffer_start = start_dt - timedelta(days=120)
        rates_m15 = self._rates_range(mt5.TIMEFRAME_M15, buffer_start, end_dt)
        rates_h1 = self._rates_range(mt5.TIMEFRAME_H1, buffer_start - timedelta(days=20), end_dt)
        rates_h4 = self._rates_range(mt5.TIMEFRAME_H4, buffer_start - timedelta(days=40), end_dt)
        rates_d1 = self._rates_range(mt5.TIMEFRAME_D1, start_dt - timedelta(days=900), end_dt)
        self._simulate(rates_m15, rates_h1, rates_h4, rates_d1, start_dt, end_dt)
        return self._collect_window_result(start_dt, end_dt, window_name, train_info)

    def run(self) -> Dict[str, Any]:
        self._load_pattern_edges()
        self._mt5_init()
        try:
            train_info = self._prepare_training_model()
            validation_result = self._run_window(self.valid_start_dt, self.valid_end_dt, "validation", train_info)
            backtest_result = self._run_window(self.test_start_dt, self.test_end_dt, "backtest", train_info)
        finally:
            mt5.shutdown()

        m = backtest_result["metrics"]
        stats = backtest_result["stats"]
        total = int(m["total_trades"])
        wins = int(m["winning_trades"])
        losses = int(m["losing_trades"])
        win_rate = float(m["win_rate"])
        total_pnl = float(m["total_pnl"])
        profit_factor = float(m["profit_factor"])
        avg_trade = float(m["avg_trade_pnl"])
        max_dd = float(m["max_drawdown_pct"])

        raw_result = {
            "strategy": "expert_tm_v75_agent",
            "symbol": self.cfg.symbol,
            "split_integrity": {
                "train_validation_no_overlap": self.train_end_dt < self.valid_start_dt,
                "validation_test_no_overlap": self.valid_end_dt < self.test_start_dt,
            },
            "training_period": {
                "start_date": self.train_start_dt.strftime("%Y-%m-%d"),
                "end_date": self.train_end_dt.strftime("%Y-%m-%d"),
                "timeframe": "M15",
            },
            "validation_period": validation_result["period"],
            "period": backtest_result["period"],
            "config": asdict(self.cfg),
            "execution": backtest_result["execution"],
            "metrics": m,
            "validation": {
                "execution": validation_result["execution"],
                "metrics": validation_result["metrics"],
                "stats": validation_result["stats"],
                "trades": validation_result["trades"],
            },
            "backtest": {
                "execution": backtest_result["execution"],
                "metrics": backtest_result["metrics"],
                "stats": backtest_result["stats"],
                "trades": backtest_result["trades"],
            },
            "trades": backtest_result["trades"],
        }

        # Dashboard-compatible schema used by the existing Streamlit app.
        strategy_key = "ExpertTMV75Agent"
        dashboard_trades = []
        for t in backtest_result["trades"]:
            entry_ts = int(t["entry_time"])
            exit_ts = int(t["exit_time"])
            pnl_val = float(t["pnl"])
            dashboard_trades.append(
                {
                    "entry_time": datetime.fromtimestamp(entry_ts, tz=UTC).isoformat(),
                    "entry_price": float(t["entry_price"]),
                    "exit_time": datetime.fromtimestamp(exit_ts, tz=UTC).isoformat(),
                    "exit_price": float(t["exit_price"]),
                    "direction": "long" if str(t["side"]).upper() == "BUY" else "short",
                    "position_size": float(t["volume"]),
                    "pnl": pnl_val,
                    "pnl_percent": (pnl_val / self.initial_balance) if self.initial_balance > 0 else 0.0,
                    "exit_reason": t.get("reason", ""),
                    "ml_confidence": float(t.get("conf", 0.0)) / 100.0,
                }
            )

        strategy_payload = {
            "symbol": self.cfg.symbol,
            "strategy_name": strategy_key,
            "total_trades": total,
            "winning_trades": wins,
            "losing_trades": losses,
            "win_rate": win_rate,
            "total_pnl": total_pnl,
            "adjusted_total_pnl": total_pnl,
            "max_drawdown": max_dd / 100.0,
            "sharpe_ratio": float(stats["sharpe_ratio"]),
            "sortino_ratio": float(stats["sortino_ratio"]),
            "calmar_ratio": float(stats["calmar_ratio"]),
            "profit_factor": profit_factor,
            "avg_trade_pnl": avg_trade,
            "avg_win_pnl": float(stats["avg_win_pnl"]),
            "avg_loss_pnl": float(stats["avg_loss_pnl"]),
            "largest_win": float(stats["largest_win"]),
            "largest_loss": float(stats["largest_loss"]),
            "initial_capital": self.initial_balance,
            "compensated_trades": 0,
            "compensation_ratio": 0.0,
            "trades": dashboard_trades,
            "training_period": raw_result["training_period"],
            "validation_period": raw_result["validation_period"],
            "test_period": raw_result["period"],
        }

        dashboard_symbol = {"symbol": self.cfg.symbol, "strategies": {strategy_key: strategy_payload}}
        dashboard_global = {
            "timestamp": datetime.now(UTC).isoformat(),
            "total_symbols": 1,
            "period": raw_result["period"],
            "training_period": raw_result["training_period"],
            "validation_period": raw_result["validation_period"],
            "metrics": {"total_pnl": total_pnl, "total_trades": total, "avg_win_rate": win_rate * 100.0},
            "strategy": strategy_key,
        }

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(json.dumps(raw_result, indent=2, ensure_ascii=False), encoding="utf-8")

        dashboard_dir = self.base / "TRADER-HEIKEN-ML-VERSION-5.0" / "descarga_datos" / "data" / "dashboard_results"
        dashboard_dir.mkdir(parents=True, exist_ok=True)
        # Remove stale symbol snapshots so dashboard always reflects this run.
        for old in dashboard_dir.glob("*_results.json"):
            try:
                old.unlink()
            except Exception:
                pass
        (dashboard_dir / f"{self.cfg.symbol}_results.json").write_text(
            json.dumps(dashboard_symbol, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (dashboard_dir / "global_summary.json").write_text(
            json.dumps(dashboard_global, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return raw_result


def parse_args():
    ap = argparse.ArgumentParser(description="Backtest for expert_tm_v75_agent strategy")
    ap.add_argument("--symbol", default=None, help="MT5 symbol (default from env/agent config)")
    ap.add_argument("--train-start-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--train-end-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--valid-start-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--valid-end-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--initial-balance", type=float, default=1000.0)
    ap.add_argument("--spread", type=float, default=0.05, help="Assumed absolute spread in price units")
    ap.add_argument("--risk", type=float, default=None, help="Risk per trade (fraction, e.g. 0.015)")
    ap.add_argument("--max-dd", type=float, default=None, help="Max equity drawdown percent before halt")
    ap.add_argument("--spread-max", type=float, default=None, help="Max allowed spread to open trades")
    ap.add_argument("--sl-atr", type=float, default=None, help="Stop loss ATR multiplier")
    ap.add_argument("--tp-atr", type=float, default=None, help="Take profit ATR multiplier")
    ap.add_argument("--be-r", type=float, default=None, help="Break-even trigger in R multiples")
    ap.add_argument("--tr-atr", type=float, default=None, help="Trailing stop ATR multiplier")
    ap.add_argument("--min-rr", type=float, default=None, help="Minimum RR ratio gate")
    ap.add_argument("--conf-align", type=int, default=None, help="Confidence threshold when aligned with D1 trend")
    ap.add_argument("--conf-counter", type=int, default=None, help="Confidence threshold when counter D1 trend")
    ap.add_argument("--min-ml-edge", type=float, default=None, help="Minimum ML edge abs(p_buy-p_sell)")
    ap.add_argument("--min-ml-quality", type=float, default=None, help="Minimum ML validation accuracy to use ML")
    ap.add_argument("--ml-score-weight", type=float, default=None, help="ML score contribution weight (positive and negative)")
    ap.add_argument("--min-ml-prob-align", type=float, default=None, help="Minimum ML probability when side aligned with D1")
    ap.add_argument("--min-ml-prob-counter", type=float, default=None, help="Minimum ML probability when side counter to D1")
    ap.add_argument("--ml-unqualified-conf-penalty", type=int, default=None, help="Extra confidence threshold when ML is unqualified")
    ap.add_argument("--require-ml-for-entry", type=int, choices=[0, 1], default=None, help="Require qualified ML to allow entries")
    ap.add_argument("--min-trend-votes", type=int, default=None, help="Minimum aligned trend votes across M15/H1/H4/D1")
    ap.add_argument("--ha-impulse-mult", type=float, default=None, help="Min HA body multiplier versus rolling avg20")
    ap.add_argument("--max-bars-since-ha-flip", type=int, default=None, help="Max bars allowed since last HA color flip")
    ap.add_argument("--min-range20-atr", type=float, default=None, help="Minimum 20-bar range / ATR ratio to avoid lateral market")
    ap.add_argument("--rsi-sideways-band", type=float, default=None, help="RSI neutral band around 50 considered sideways")
    ap.add_argument("--require-h4-alignment", type=int, choices=[0, 1], default=None, help="Require H4 trend alignment (1=yes,0=no)")
    ap.add_argument("--require-m15-ema200-alignment", type=int, choices=[0, 1], default=None, help="Require M15 EMA50/EMA200 trend alignment (1=yes,0=no)")
    ap.add_argument("--max-rsi-buy", type=float, default=None, help="Block BUY entries when RSI is above this level")
    ap.add_argument("--min-rsi-sell", type=float, default=None, help="Block SELL entries when RSI is below this level")
    ap.add_argument("--min-ema-gap", type=float, default=None, help="Min EMA20/EMA50 gap ratio on M15")
    ap.add_argument("--min-atr-ratio", type=float, default=None, help="Min ATR regime ratio")
    ap.add_argument("--max-atr-ratio", type=float, default=None, help="Max ATR regime ratio")
    ap.add_argument("--max-spread-atr-ratio", type=float, default=None, help="Max spread/ATR ratio gate")
    ap.add_argument("--trail-usd-trigger", type=float, default=None, help="USD profit trigger for lock/trailing")
    ap.add_argument("--trail-usd-step", type=float, default=None, help="USD lock step once trigger is reached")
    ap.add_argument("--pattern-min-samples", type=int, default=None, help="Min samples for pattern edge bonus")
    ap.add_argument("--allowed-hours-utc", type=str, default=None, help="Comma-separated UTC hours allowed for entries")
    ap.add_argument(
        "--output",
        default="descarga_datos/data/dashboard_results/expert_tm_v75_backtest_results.json",
        help="Output JSON path (relative to project root)",
    )
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    base = Path(__file__).resolve().parents[2]
    load_env(base)
    cfg = Cfg()
    cfg.symbol = args.symbol or os.getenv("AGENT_SYMBOL", cfg.symbol)
    cfg.risk = float(os.getenv("AGENT_RISK_PER_TRADE", str(cfg.risk)))
    cfg.max_dd = float(os.getenv("AGENT_MAX_DD_PCT", str(cfg.max_dd)))
    cfg.spread_max = float(os.getenv("AGENT_SPREAD_MAX", str(cfg.spread_max)))
    cfg.sl_atr = float(os.getenv("AGENT_SL_ATR", str(cfg.sl_atr)))
    cfg.tp_atr = float(os.getenv("AGENT_TP_ATR", str(cfg.tp_atr)))
    cfg.be_r = float(os.getenv("AGENT_BE_R", str(cfg.be_r)))
    cfg.tr_atr = float(os.getenv("AGENT_TR_ATR", str(cfg.tr_atr)))
    cfg.conf_align = int(os.getenv("AGENT_CONF_ALIGN", str(cfg.conf_align)))
    cfg.conf_counter = int(os.getenv("AGENT_CONF_COUNTER", str(cfg.conf_counter)))
    cfg.min_rr = float(os.getenv("AGENT_MIN_RR", str(cfg.min_rr)))
    cfg.min_ml_edge = float(os.getenv("AGENT_MIN_ML_EDGE", str(cfg.min_ml_edge)))
    cfg.min_ml_quality = float(os.getenv("AGENT_MIN_ML_QUALITY", str(cfg.min_ml_quality)))
    cfg.ml_score_weight = float(os.getenv("AGENT_ML_SCORE_WEIGHT", str(cfg.ml_score_weight)))
    cfg.min_ml_prob_align = float(os.getenv("AGENT_MIN_ML_PROB_ALIGN", str(cfg.min_ml_prob_align)))
    cfg.min_ml_prob_counter = float(os.getenv("AGENT_MIN_ML_PROB_COUNTER", str(cfg.min_ml_prob_counter)))
    cfg.ml_unqualified_conf_penalty = int(os.getenv("AGENT_ML_UNQUALIFIED_CONF_PENALTY", str(cfg.ml_unqualified_conf_penalty)))
    cfg.require_ml_for_entry = os.getenv(
        "AGENT_REQUIRE_ML_FOR_ENTRY",
        "1" if cfg.require_ml_for_entry else "0",
    ).strip().lower() not in ("0", "false", "no")
    cfg.min_trend_votes = int(os.getenv("AGENT_MIN_TREND_VOTES", str(cfg.min_trend_votes)))
    cfg.ha_impulse_mult = float(os.getenv("AGENT_HA_IMPULSE_MULT", str(cfg.ha_impulse_mult)))
    cfg.max_bars_since_ha_flip = int(os.getenv("AGENT_MAX_BARS_SINCE_HA_FLIP", str(cfg.max_bars_since_ha_flip)))
    cfg.min_range20_atr = float(os.getenv("AGENT_MIN_RANGE20_ATR", str(cfg.min_range20_atr)))
    cfg.rsi_sideways_band = float(os.getenv("AGENT_RSI_SIDEWAYS_BAND", str(cfg.rsi_sideways_band)))
    cfg.require_h4_alignment = os.getenv(
        "AGENT_REQUIRE_H4_ALIGNMENT",
        "1" if cfg.require_h4_alignment else "0",
    ).strip().lower() not in ("0", "false", "no")
    cfg.require_m15_ema200_alignment = os.getenv(
        "AGENT_REQUIRE_M15_EMA200_ALIGNMENT",
        "1" if cfg.require_m15_ema200_alignment else "0",
    ).strip().lower() not in ("0", "false", "no")
    cfg.max_rsi_buy = float(os.getenv("AGENT_MAX_RSI_BUY", str(cfg.max_rsi_buy)))
    cfg.min_rsi_sell = float(os.getenv("AGENT_MIN_RSI_SELL", str(cfg.min_rsi_sell)))
    cfg.min_ema_gap = float(os.getenv("AGENT_MIN_EMA_GAP", str(cfg.min_ema_gap)))
    cfg.min_atr_ratio = float(os.getenv("AGENT_MIN_ATR_RATIO", str(cfg.min_atr_ratio)))
    cfg.max_atr_ratio = float(os.getenv("AGENT_MAX_ATR_RATIO", str(cfg.max_atr_ratio)))
    cfg.max_spread_atr_ratio = float(os.getenv("AGENT_MAX_SPREAD_ATR_RATIO", str(cfg.max_spread_atr_ratio)))
    cfg.trail_usd_trigger = float(os.getenv("AGENT_TRAIL_USD_TRIGGER", str(cfg.trail_usd_trigger)))
    cfg.trail_usd_step = float(os.getenv("AGENT_TRAIL_USD_STEP", str(cfg.trail_usd_step)))
    cfg.pattern_min_samples = int(os.getenv("AGENT_PATTERN_MIN_SAMPLES", str(cfg.pattern_min_samples)))
    cfg.allowed_hours_utc = os.getenv("AGENT_ALLOWED_HOURS_UTC", str(cfg.allowed_hours_utc))

    if args.risk is not None:
        cfg.risk = float(args.risk)
    if args.max_dd is not None:
        cfg.max_dd = float(args.max_dd)
    if args.spread_max is not None:
        cfg.spread_max = float(args.spread_max)
    if args.sl_atr is not None:
        cfg.sl_atr = float(args.sl_atr)
    if args.tp_atr is not None:
        cfg.tp_atr = float(args.tp_atr)
    if args.be_r is not None:
        cfg.be_r = float(args.be_r)
    if args.tr_atr is not None:
        cfg.tr_atr = float(args.tr_atr)
    if args.min_rr is not None:
        cfg.min_rr = float(args.min_rr)
    if args.conf_align is not None:
        cfg.conf_align = int(args.conf_align)
    if args.conf_counter is not None:
        cfg.conf_counter = int(args.conf_counter)
    if args.min_ml_edge is not None:
        cfg.min_ml_edge = float(args.min_ml_edge)
    if args.min_ml_quality is not None:
        cfg.min_ml_quality = float(args.min_ml_quality)
    if args.ml_score_weight is not None:
        cfg.ml_score_weight = float(args.ml_score_weight)
    if args.min_ml_prob_align is not None:
        cfg.min_ml_prob_align = float(args.min_ml_prob_align)
    if args.min_ml_prob_counter is not None:
        cfg.min_ml_prob_counter = float(args.min_ml_prob_counter)
    if args.ml_unqualified_conf_penalty is not None:
        cfg.ml_unqualified_conf_penalty = int(args.ml_unqualified_conf_penalty)
    if args.require_ml_for_entry is not None:
        cfg.require_ml_for_entry = bool(int(args.require_ml_for_entry))
    if args.min_trend_votes is not None:
        cfg.min_trend_votes = int(args.min_trend_votes)
    if args.ha_impulse_mult is not None:
        cfg.ha_impulse_mult = float(args.ha_impulse_mult)
    if args.max_bars_since_ha_flip is not None:
        cfg.max_bars_since_ha_flip = int(args.max_bars_since_ha_flip)
    if args.min_range20_atr is not None:
        cfg.min_range20_atr = float(args.min_range20_atr)
    if args.rsi_sideways_band is not None:
        cfg.rsi_sideways_band = float(args.rsi_sideways_band)
    if args.require_h4_alignment is not None:
        cfg.require_h4_alignment = bool(int(args.require_h4_alignment))
    if args.require_m15_ema200_alignment is not None:
        cfg.require_m15_ema200_alignment = bool(int(args.require_m15_ema200_alignment))
    if args.max_rsi_buy is not None:
        cfg.max_rsi_buy = float(args.max_rsi_buy)
    if args.min_rsi_sell is not None:
        cfg.min_rsi_sell = float(args.min_rsi_sell)
    if args.min_ema_gap is not None:
        cfg.min_ema_gap = float(args.min_ema_gap)
    if args.min_atr_ratio is not None:
        cfg.min_atr_ratio = float(args.min_atr_ratio)
    if args.max_atr_ratio is not None:
        cfg.max_atr_ratio = float(args.max_atr_ratio)
    if args.max_spread_atr_ratio is not None:
        cfg.max_spread_atr_ratio = float(args.max_spread_atr_ratio)
    if args.trail_usd_trigger is not None:
        cfg.trail_usd_trigger = float(args.trail_usd_trigger)
    if args.trail_usd_step is not None:
        cfg.trail_usd_step = float(args.trail_usd_step)
    if args.pattern_min_samples is not None:
        cfg.pattern_min_samples = int(args.pattern_min_samples)
    if args.allowed_hours_utc is not None:
        cfg.allowed_hours_utc = str(args.allowed_hours_utc)

    windows = build_non_overlapping_windows(
        train_start_date=args.train_start_date,
        train_end_date=args.train_end_date,
        valid_start_date=args.valid_start_date,
        valid_end_date=args.valid_end_date,
        test_start_date=args.start_date,
        test_end_date=args.end_date,
    )
    train_start_dt = windows["train"]["start"]
    train_end_dt = windows["train"]["end"]
    valid_start_dt = windows["validation"]["start"]
    valid_end_dt = windows["validation"]["end"]
    start_dt = windows["test"]["start"]
    end_dt = windows["test"]["end"]
    output_path = (base / args.output).resolve()

    bt = ExpertTMV75Backtester(
        base=base,
        cfg=cfg,
        train_start_dt=train_start_dt,
        train_end_dt=train_end_dt,
        valid_start_dt=valid_start_dt,
        valid_end_dt=valid_end_dt,
        test_start_dt=start_dt,
        test_end_dt=end_dt,
        initial_balance=float(args.initial_balance),
        spread=float(args.spread),
        output_path=output_path,
    )
    result = bt.run()
    m = result["metrics"]
    vm = result["validation"]["metrics"]
    print("Backtest completed:")
    print(f"  Symbol: {result['symbol']}")
    print(f"  Train:  {result['training_period']['start_date']} -> {result['training_period']['end_date']}")
    print(f"  Valid:  {result['validation_period']['start_date']} -> {result['validation_period']['end_date']}")
    print(f"  Period: {result['period']['start_date']} -> {result['period']['end_date']}")
    print(f"  Validation trades: {vm['total_trades']} | Win rate: {vm['win_rate']*100:.2f}% | PnL: {vm['total_pnl']:.2f}")
    print(f"  Trades: {m['total_trades']}")
    print(f"  Win rate: {m['win_rate']*100:.2f}%")
    print(f"  PnL: {m['total_pnl']:.2f}")
    print(f"  Max DD: {m['max_drawdown_pct']:.2f}%")
    print(f"  Output: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
