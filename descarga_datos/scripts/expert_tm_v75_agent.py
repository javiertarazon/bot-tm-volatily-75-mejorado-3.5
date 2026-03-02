#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, logging, math, os, signal, smtplib, sys, time
from dataclasses import dataclass, asdict
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Tuple
import MetaTrader5 as mt5
import numpy as np

try:
    from sklearn.linear_model import SGDClassifier
    from sklearn.preprocessing import StandardScaler
    ML_OK = True
except Exception:
    ML_OK = False


def load_env(base: Path) -> None:
    for p in [base / '.env', base / 'CREDENCIALES_DEMO.local.env', base / 'CREDENCIALES_DEMO.env']:
        if not p.exists():
            continue
        for line in p.read_text(encoding='utf-8', errors='ignore').splitlines():
            s = line.strip()
            if not s or s.startswith('#') or '=' not in s:
                continue
            k, v = s.split('=', 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and v and k not in os.environ:
                os.environ[k] = v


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


def atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    o = np.full_like(c, np.nan, dtype=np.float64)
    if c.size <= n:
        return o
    tr = np.zeros_like(c, dtype=np.float64)
    tr[0] = h[0] - l[0]
    for i in range(1, c.size):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    o[n] = np.mean(tr[1 : n + 1])
    for i in range(n + 1, c.size):
        o[i] = ((o[i - 1] * (n - 1)) + tr[i]) / n
    return o


def ha(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    hc = (o + h + l + c) / 4.0
    ho = np.zeros_like(hc)
    ho[0] = (o[0] + c[0]) / 2.0
    for i in range(1, c.size):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2.0
    return ho, hc


def adx(h: np.ndarray, l: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    """Wilder ADX (0-100). Returns array aligned with c; early values = NaN."""
    size = c.size
    out = np.full(size, np.nan, dtype=np.float64)
    if size < 2 * n + 2:
        return out
    tr   = np.zeros(size, dtype=np.float64)
    pdm  = np.zeros(size, dtype=np.float64)
    ndm  = np.zeros(size, dtype=np.float64)
    for i in range(1, size):
        tr[i]  = max(h[i] - l[i], abs(h[i] - c[i-1]), abs(l[i] - c[i-1]))
        up     = h[i] - h[i-1]
        down   = l[i-1] - l[i]
        pdm[i] = up   if (up > down and up > 0)   else 0.0
        ndm[i] = down if (down > up and down > 0) else 0.0
    atr_s = float(np.sum(tr[1:n+1]))
    pdm_s = float(np.sum(pdm[1:n+1]))
    ndm_s = float(np.sum(ndm[1:n+1]))
    dx = np.full(size, np.nan, dtype=np.float64)
    def _dx(p, q, a):
        if a == 0: return 0.0
        di_p = 100.0 * p / a
        di_n = 100.0 * q / a
        den  = di_p + di_n
        return 100.0 * abs(di_p - di_n) / den if den != 0 else 0.0
    dx[n] = _dx(pdm_s, ndm_s, atr_s)
    for i in range(n + 1, size):
        atr_s = atr_s - atr_s / n + tr[i]
        pdm_s = pdm_s - pdm_s / n + pdm[i]
        ndm_s = ndm_s - ndm_s / n + ndm[i]
        dx[i] = _dx(pdm_s, ndm_s, atr_s)
    seed_end = n + n
    if seed_end >= size:
        return out
    adx_val = float(np.nanmean(dx[n:seed_end]))
    out[seed_end - 1] = adx_val
    for i in range(seed_end, size):
        adx_val = (adx_val * (n - 1) + dx[i]) / n
        out[i] = adx_val
    return out


def trend(last: float, e20: float, e50: float) -> str:
    if np.isnan(e20) or np.isnan(e50):
        return 'neutral'
    if last > e20 > e50:
        return 'bullish'
    if last < e20 < e50:
        return 'bearish'
    return 'neutral'


def patt(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray) -> set[str]:
    if c.size < 2:
        return set()
    i = c.size - 1
    j = i - 1
    out = set()
    if c[j] < o[j] and c[i] > o[i] and min(o[i], c[i]) <= min(o[j], c[j]) and max(o[i], c[i]) >= max(o[j], c[j]):
        out.add('bull_engulf')
    if c[j] > o[j] and c[i] < o[i] and min(o[i], c[i]) <= min(o[j], c[j]) and max(o[i], c[i]) >= max(o[j], c[j]):
        out.add('bear_engulf')
    if c[i] > h[j]:
        out.add('break_up')
    if c[i] < l[j]:
        out.add('break_down')
    return out


@dataclass
class Cfg:
    symbol: str = 'TM_VOLATILITY_75'
    risk: float = 0.005          # Reducido de 1.5% → 0.5% (max ~$24 por trade en $4.8k)
    max_dd: float = 15.0         # Halt total a -15% (era 25%)
    dd_soft: float = 6.0         # Empieza a reducir riesgo desde -6% (era 12%)
    dd_hard: float = 12.0        # Risk_factor mínimo desde -12% (era 22%)
    min_risk_factor: float = 0.35
    spread_max: float = 0.20
    max_spread_atr_ratio: float = 0.18
    sl_atr: float = 1.8          # SL más holgado: 1.8 ATR (era 1.2) para TM_V75
    tp_atr: float = 3.6          # TP = 3.6 ATR → RR exacto 2.0 (era 1.9, RR=1.58)
    min_rr: float = 1.8          # RR mínimo 1.8 (era 1.25)
    min_trend_votes: int = 3
    ha_impulse_mult: float = 1.35
    min_ema_gap: float = 0.0008
    max_bars_since_ha_flip: int = 2
    min_range20_atr: float = 4.8
    rsi_sideways_band: float = 6.0
    require_h4_alignment: bool = True
    require_m15_ema200_alignment: bool = True
    max_rsi_buy: float = 75.0
    min_rsi_sell: float = 25.0
    min_ml_quality: float = 0.53
    ml_score_weight: float = 90.0
    min_ml_prob_align: float = 0.57
    min_ml_prob_counter: float = 0.63
    ml_unqualified_conf_penalty: int = 8
    require_ml_for_entry: bool = False
    be_r: float = 0.7            # BE más temprano: al ganar 0.7R (era 1.0R)
    tr_atr: float = 0.85
    trail_usd_trigger: float = 15.0  # Trail arranca desde $15 profit (era $25)
    trail_usd_step: float = 15.0     # Escalones de $15 (era $25)
    conf_align: int = 65
    conf_counter: int = 85
    min_ml_edge: float = 0.06
    min_atr_ratio: float = 0.65
    max_atr_ratio: float = 2.4
    loss_streak_pause: int = 3
    cooldown_minutes: int = 180
    magic: int = 750015
    poll: int = 20
    mail_to: str = 'javiertarazon@gmail.com'
    pattern_min_samples: int = 8
    decision_audit_enabled: bool = True
    decision_audit_retention_days: int = 45
    allowed_hours_utc: str = ''


@dataclass
class State:
    eq_peak: float = 0.0
    halted: bool = False
    last_bar: int = 0
    daily: str = 'neutral'
    ml_bar: int = 0
    last_deal_time_msc: int = 0
    last_hourly_review_ts: int = 0
    loss_streak: int = 0
    cooldown_until: int = 0
    last_audit_bar: int = 0
    tickets: dict[str, dict[str, Any]] = None

    def __post_init__(self):
        if self.tickets is None:
            self.tickets = {}
        # Backward compatibility: old state used float risk_distance as value.
        normalized: dict[str, dict[str, Any]] = {}
        for key, value in self.tickets.items():
            if isinstance(value, dict):
                normalized[str(key)] = value
            else:
                normalized[str(key)] = {'risk_distance': float(value)}
        self.tickets = normalized

class Agent:
    def __init__(self, base: Path, cfg: Cfg, state_path: Path, dry: bool = False):
        self.base = base
        self.cfg = cfg
        self.state_path = state_path
        self.dry = dry
        self.stop = False
        self.scaler = None
        self.model = None
        self.ml_val_acc = 0.0
        self.log = self._logger()
        self.state = self._load_state()
        self.base_risk = float(cfg.risk)
        self.base_conf_align = int(cfg.conf_align)
        self.base_conf_counter = int(cfg.conf_counter)
        self.base_min_trend_votes = int(cfg.min_trend_votes)
        self.base_ha_impulse_mult = float(cfg.ha_impulse_mult)
        logs_dir = self.base / 'descarga_datos' / 'logs'
        self.closed_trades_file = logs_dir / 'expert_tm_v75_closed_trades.jsonl'
        self.closed_trades_rejected_file = logs_dir / 'expert_tm_v75_closed_trades_rejected.jsonl'
        self.decision_audit_file = logs_dir / 'expert_tm_v75_decision_audit.jsonl'
        self.decision_daily_report_file = logs_dir / 'expert_tm_v75_decision_daily_report.json'
        self.pattern_report_file = logs_dir / 'expert_tm_v75_pattern_report.json'
        self.pattern_edges: Dict[str, Dict[str, float]] = {}
        self.allowed_hours_utc = self._parse_allowed_hours(self.cfg.allowed_hours_utc)
        self.mt5_ready = False
        signal.signal(signal.SIGINT, self._sig)
        signal.signal(signal.SIGTERM, self._sig)

    def _sig(self, *_):
        self.stop = True

    def _logger(self) -> logging.Logger:
        lg = logging.getLogger('expert_tm_v75')
        lg.setLevel(logging.INFO)
        lg.handlers.clear()
        f = self.base / 'descarga_datos' / 'logs' / 'expert_tm_v75_agent.log'
        f.parent.mkdir(parents=True, exist_ok=True)
        fm = logging.Formatter('%(asctime)s | %(levelname)s | %(message)s')
        fh = logging.FileHandler(f, encoding='utf-8')
        fh.setFormatter(fm)
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fm)
        lg.addHandler(fh)
        lg.addHandler(sh)
        return lg

    def _load_state(self) -> State:
        if not self.state_path.exists():
            return State()
        try:
            return State(**json.loads(self.state_path.read_text(encoding='utf-8')))
        except Exception:
            return State()

    def _save_state(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(asdict(self.state), indent=2), encoding='utf-8')

    def _append_jsonl(self, path: Path, payload: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as f:
            f.write(json.dumps(payload, ensure_ascii=True) + '\n')

    def _read_jsonl(self, path: Path) -> List[Dict[str, Any]]:
        if not path.exists():
            return []
        out: List[Dict[str, Any]] = []
        for line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
            raw = line.strip()
            if not raw:
                continue
            try:
                out.append(json.loads(raw))
            except Exception:
                continue
        return out

    def _write_jsonl(self, path: Path, rows: List[Dict[str, Any]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', encoding='utf-8') as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=True) + '\n')

    def _as_float(self, value: Any, default: float = 0.0) -> float:
        try:
            return float(value)
        except Exception:
            return default

    def _parse_allowed_hours(self, raw: str) -> set[int]:
        out: set[int] = set()
        if not str(raw).strip():
            return out
        for part in str(raw).split(','):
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

    def _normalize_closed_trade_row(self, row: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(row)
        if 'ml_probs' not in out:
            out['ml_probs'] = {
                'buy': self._as_float(out.get('ml_buy', 0.5), 0.5),
                'sell': self._as_float(out.get('ml_sell', 0.5), 0.5),
            }
        if 'gates' not in out:
            if isinstance(out.get('entry_gates'), list):
                out['gates'] = list(out.get('entry_gates', []))
            else:
                out['gates'] = []
        return out

    def _validate_closed_trade_row(self, row: Dict[str, Any]) -> Tuple[bool, str]:
        if not isinstance(row, dict):
            return False, 'row_not_dict'
        side = str(row.get('side', '')).upper()
        if side not in ('BUY', 'SELL'):
            return False, 'invalid_side'
        if not str(row.get('closed_at', '')).strip():
            return False, 'missing_closed_at'
        if str(row.get('m15_ha', '')).lower() not in ('bull', 'bear', 'doji'):
            return False, 'invalid_m15_ha'
        if str(row.get('h4_trend', '')).lower() not in ('bullish', 'bearish', 'neutral'):
            return False, 'invalid_h4_trend'
        ml_probs = row.get('ml_probs', {})
        if not isinstance(ml_probs, dict):
            return False, 'invalid_ml_probs'
        ml_buy = self._as_float(ml_probs.get('buy', row.get('ml_buy', float('nan'))), float('nan'))
        ml_sell = self._as_float(ml_probs.get('sell', row.get('ml_sell', float('nan'))), float('nan'))
        if np.isnan(ml_buy) or np.isnan(ml_sell):
            return False, 'missing_ml_probs'
        if ml_buy < 0.0 or ml_buy > 1.0 or ml_sell < 0.0 or ml_sell > 1.0:
            return False, 'ml_probs_out_of_range'
        gates = row.get('gates')
        if not isinstance(gates, list):
            return False, 'invalid_gates'
        return True, ''

    def _sanitize_closed_trades_history(self) -> None:
        rows = self._read_jsonl(self.closed_trades_file)
        if not rows:
            return
        accepted: List[Dict[str, Any]] = []
        rejected: List[Dict[str, Any]] = []
        seen_deals: set[int] = set()
        for idx, raw in enumerate(rows):
            row = self._normalize_closed_trade_row(raw if isinstance(raw, dict) else {})
            deal_ticket = int(self._as_float(row.get('deal_ticket', 0), 0.0))
            if deal_ticket > 0 and deal_ticket in seen_deals:
                rejected.append({'reason': 'duplicate_deal_ticket', 'index': idx, 'row': row})
                continue
            valid, reason = self._validate_closed_trade_row(row)
            if not valid:
                rejected.append({'reason': reason, 'index': idx, 'row': row})
                continue
            if deal_ticket > 0:
                seen_deals.add(deal_ticket)
            row['side'] = str(row.get('side', '')).upper()
            row['ml_buy'] = self._as_float(row.get('ml_buy', row.get('ml_probs', {}).get('buy', 0.5)), 0.5)
            row['ml_sell'] = self._as_float(row.get('ml_sell', row.get('ml_probs', {}).get('sell', 0.5)), 0.5)
            accepted.append(row)
        if len(accepted) != len(rows):
            self._write_jsonl(self.closed_trades_file, accepted)
        if rejected:
            for item in rejected:
                self._append_jsonl(self.closed_trades_rejected_file, item)
        self.log.info(
            'Closed trades sanitation | total=%s accepted=%s rejected=%s',
            len(rows),
            len(accepted),
            len(rejected),
        )

    def _phi_corr(self, xs: List[int], ys: List[int]) -> float:
        # Phi coefficient for binary x/y.
        if not xs or len(xs) != len(ys):
            return 0.0
        a = b = c = d = 0
        for x, y in zip(xs, ys):
            if x == 1 and y == 1:
                a += 1
            elif x == 1 and y == 0:
                b += 1
            elif x == 0 and y == 1:
                c += 1
            else:
                d += 1
        denom = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
        if denom <= 0:
            return 0.0
        return float((a * d - b * c) / denom)

    def _refresh_pattern_report(self) -> None:
        trades = self._read_jsonl(self.closed_trades_file)
        if not trades:
            self.pattern_edges = {}
            empty_report = {
                'generated_at': datetime.now(UTC).isoformat(),
                'symbol': self.cfg.symbol,
                'total_closed_trades': 0,
                'global_win_rate': 0.0,
                'pattern_stats': {},
                'side_pattern_stats': {},
                'best_patterns': [],
            }
            self.pattern_report_file.write_text(json.dumps(empty_report, indent=2), encoding='utf-8')
            return

        wins = [1 if float(t.get('pnl', 0.0)) > 0 else 0 for t in trades]
        all_patterns = sorted({p for t in trades for p in t.get('patterns', [])})
        pattern_stats: Dict[str, Dict[str, Any]] = {}
        side_pattern_stats: Dict[str, Dict[str, Any]] = {}

        for p in all_patterns:
            xs = [1 if p in t.get('patterns', []) else 0 for t in trades]
            selected = [t for t in trades if p in t.get('patterns', [])]
            n = len(selected)
            if n == 0:
                continue
            wr = sum(1 for t in selected if float(t.get('pnl', 0.0)) > 0) / n
            avg_pnl = sum(float(t.get('pnl', 0.0)) for t in selected) / n
            pattern_stats[p] = {
                'trades': n,
                'win_rate': wr,
                'avg_pnl': avg_pnl,
                'phi_corr_win': self._phi_corr(xs, wins),
            }

        for side in ('BUY', 'SELL'):
            side_trades = [t for t in trades if t.get('side') == side]
            if not side_trades:
                continue
            side_wins = [1 if float(t.get('pnl', 0.0)) > 0 else 0 for t in side_trades]
            side_patterns = sorted({p for t in side_trades for p in t.get('patterns', [])})
            for p in side_patterns:
                key = f'{side}:{p}'
                xs = [1 if p in t.get('patterns', []) else 0 for t in side_trades]
                selected = [t for t in side_trades if p in t.get('patterns', [])]
                n = len(selected)
                if n == 0:
                    continue
                wr = sum(1 for t in selected if float(t.get('pnl', 0.0)) > 0) / n
                avg_pnl = sum(float(t.get('pnl', 0.0)) for t in selected) / n
                side_pattern_stats[key] = {
                    'trades': n,
                    'win_rate': wr,
                    'avg_pnl': avg_pnl,
                    'phi_corr_win': self._phi_corr(xs, side_wins),
                }

        best_patterns = sorted(
            [x for x in pattern_stats.items() if x[1].get('trades', 0) >= self.cfg.pattern_min_samples],
            key=lambda x: (x[1]['win_rate'], x[1]['avg_pnl']),
            reverse=True,
        )[:10]

        report = {
            'generated_at': datetime.now(UTC).isoformat(),
            'symbol': self.cfg.symbol,
            'total_closed_trades': len(trades),
            'global_win_rate': (sum(wins) / len(wins)) if wins else 0.0,
            'pattern_stats': pattern_stats,
            'side_pattern_stats': side_pattern_stats,
            'best_patterns': [{**{'pattern': k}, **v} for k, v in best_patterns],
        }
        self.pattern_report_file.write_text(json.dumps(report, indent=2), encoding='utf-8')

        # Cached edges used by scoring.
        self.pattern_edges = {
            k: v
            for k, v in side_pattern_stats.items()
            if v.get('trades', 0) >= self.cfg.pattern_min_samples
        }

    def _pattern_bonus(self, side: str, patterns: set[str]) -> int:
        bonus = 0
        for p in patterns:
            key = f'{side}:{p}'
            stats = self.pattern_edges.get(key)
            if not stats:
                continue
            edge = float(stats.get('win_rate', 0.5)) - 0.5
            # Cap pattern impact to avoid overfitting spikes.
            bonus += int(max(-8, min(8, edge * 30)))
        return bonus

    def _infer_side_from_exit_deal(self, deal_type: Any) -> str:
        try:
            d_type = int(deal_type)
        except Exception:
            return 'UNKNOWN'
        deal_buy = int(getattr(mt5, 'DEAL_TYPE_BUY', 0))
        deal_sell = int(getattr(mt5, 'DEAL_TYPE_SELL', 1))
        if d_type == deal_buy:
            return 'SELL'
        if d_type == deal_sell:
            return 'BUY'
        return 'UNKNOWN'

    def _sync_closed_trades(self, open_positions: List[Any]) -> None:
        open_ids = {str(p.ticket) for p in open_positions}
        start_msc = int(self.state.last_deal_time_msc or 0)
        if start_msc > 0:
            start_dt = datetime.fromtimestamp(max(0, (start_msc // 1000) - 120), tz=UTC)
        else:
            start_dt = datetime.now(UTC) - timedelta(days=30)
        end_dt = datetime.now(UTC) + timedelta(minutes=1)
        deals = mt5.history_deals_get(start_dt, end_dt)
        if deals is None:
            return

        seen_deal_tickets: set[int] = set()
        for row in self._read_jsonl(self.closed_trades_file):
            try:
                seen_deal_tickets.add(int(row.get('deal_ticket', 0)))
            except Exception:
                continue

        max_seen = start_msc
        closed_changed = False

        for deal in sorted(deals, key=lambda x: int(x.time_msc if hasattr(x, 'time_msc') else 0)):
            d = deal._asdict()
            d_time_msc = int(d.get('time_msc') or (int(d.get('time', 0)) * 1000))
            if d_time_msc > max_seen:
                max_seen = d_time_msc
            if d_time_msc <= start_msc:
                continue
            if int(d.get('entry', -1)) != int(mt5.DEAL_ENTRY_OUT):
                continue
            if str(d.get('symbol', '')) != self.cfg.symbol:
                continue
            if int(d.get('magic', 0)) != self.cfg.magic:
                continue

            deal_ticket = int(d.get('ticket', 0) or 0)
            if deal_ticket in seen_deal_tickets:
                continue

            position_id = str(d.get('position_id') or d.get('position') or '')
            if not position_id:
                continue
            if position_id in open_ids:
                continue

            meta = self.state.tickets.pop(position_id, {})
            pnl = (
                float(d.get('profit', 0.0))
                + float(d.get('swap', 0.0))
                + float(d.get('commission', 0.0))
                + float(d.get('fee', 0.0))
            )
            win = 1 if pnl > 0 else 0
            side = str(meta.get('side', 'UNKNOWN')).upper()
            if side not in ('BUY', 'SELL'):
                side = self._infer_side_from_exit_deal(d.get('type'))
            patterns = list(meta.get('patterns', []))
            ml_buy = float(meta.get('ml_buy', 0.5)) if meta else 0.5
            ml_sell = float(meta.get('ml_sell', 0.5)) if meta else 0.5
            gates = list(meta.get('entry_gates', [])) if meta else []

            row = {
                'closed_at': datetime.fromtimestamp(d_time_msc / 1000.0, tz=UTC).isoformat(),
                'position_id': position_id,
                'deal_ticket': deal_ticket,
                'side': side,
                'confidence': int(meta.get('confidence', 0)) if meta else 0,
                'patterns': patterns,
                'd1_trend': meta.get('d1_trend', 'neutral') if meta else 'neutral',
                'h1_trend': meta.get('h1_trend', 'neutral') if meta else 'neutral',
                'h4_trend': meta.get('h4_trend', 'neutral') if meta else 'neutral',
                'm15_ha': meta.get('m15_ha', 'doji') if meta else 'doji',
                'm15_run': int(meta.get('m15_run', 0)) if meta else 0,
                'm15_bars_since_flip': int(meta.get('m15_bars_since_flip', 999)) if meta else 999,
                'm15_range20_atr': float(meta.get('m15_range20_atr', 0.0)) if meta else 0.0,
                'm15_rsi': float(meta.get('m15_rsi', 50.0)) if meta else 50.0,
                'm15_trend': meta.get('m15_trend', 'neutral') if meta else 'neutral',
                'm15_trend200': meta.get('m15_trend200', 'neutral') if meta else 'neutral',
                'h4_aligned': bool(meta.get('h4_aligned', False)) if meta else False,
                'sideways_detected': bool(meta.get('sideways_detected', False)) if meta else False,
                'ml_buy': ml_buy,
                'ml_sell': ml_sell,
                'ml_probs': {'buy': ml_buy, 'sell': ml_sell},
                'gates': gates,
                'pnl': pnl,
                'win': win,
            }
            self._append_jsonl(self.closed_trades_file, row)
            seen_deal_tickets.add(deal_ticket)
            if win == 1:
                self.state.loss_streak = 0
            else:
                self.state.loss_streak = int(self.state.loss_streak) + 1
                if self.state.loss_streak >= int(self.cfg.loss_streak_pause):
                    until_ts = int(datetime.now(UTC).timestamp()) + int(self.cfg.cooldown_minutes) * 60
                    if until_ts > int(self.state.cooldown_until or 0):
                        self.state.cooldown_until = until_ts
                        self.log.warning(
                            'Cooldown activated | loss_streak=%s until=%s',
                            self.state.loss_streak,
                            datetime.fromtimestamp(until_ts, tz=UTC).isoformat(),
                        )
                        self._mail(
                            f'[AGENTE] COOLDOWN {self.cfg.symbol}',
                            f'Racha de perdidas={self.state.loss_streak}. Pausa hasta {datetime.fromtimestamp(until_ts, tz=UTC).isoformat()}',
                        )

            # Online update with realized trade outcome.
            features = meta.get('ml_features') if isinstance(meta, dict) else None
            if side in ('BUY', 'SELL') and ML_OK and isinstance(features, list) and len(features) == 14:
                x = np.array([features], dtype=np.float64)
                y = np.array([win], dtype=np.int32)
                if self.scaler is None:
                    self.scaler = StandardScaler()
                    self.scaler.partial_fit(x)
                else:
                    self.scaler.partial_fit(x)
                x_s = self.scaler.transform(x)
                classes = np.array([0, 1], dtype=np.int32)
                try:
                    if self.model is None:
                        self.model = SGDClassifier(loss='log_loss', random_state=42, max_iter=1200, class_weight=None)
                    self.model.partial_fit(x_s, y, classes=classes)
                except Exception as e:
                    self.log.error('Online ML update failed: %s', e)
                    # Guardar datos para reintentar actualización
                    if not hasattr(self, 'ml_failed_updates'):
                        self.ml_failed_updates = []
                    self.ml_failed_updates.append((x_s, y))
                    self._mail('[AGENTE][ALERTA] ML update fallida', f'Error: {e}\nDatos: {x_s.tolist()}, {y.tolist()}')
                # Reintentar actualizaciones fallidas si existen
                if hasattr(self, 'ml_failed_updates') and self.ml_failed_updates:
                    for x_failed, y_failed in self.ml_failed_updates[:]:
                        try:
                            self.model.partial_fit(x_failed, y_failed, classes=classes)
                            self.ml_failed_updates.remove((x_failed, y_failed))
                        except Exception as e:
                            self.log.error('Retry ML update failed: %s', e)
                            continue

            self.log.warning(
                'Closed trade learned | pos=%s side=%s pnl=%.2f win=%s patterns=%s',
                position_id, side, pnl, win, patterns,
            )
            self._mail(
                f'[AGENTE] CLOSE {self.cfg.symbol}',
                f'Posicion {position_id} cerrada. Side={side} PnL={pnl:.2f} Win={win} Patterns={patterns}',
            )
            closed_changed = True

        self.state.last_deal_time_msc = max_seen
        if closed_changed:
            self._sanitize_closed_trades_history()
            self._refresh_pattern_report()
        self._save_state()

    def _mail(self, sub: str, msg: str):
        host = os.getenv('SMTP_HOST', '').strip()
        user = os.getenv('SMTP_USER', '').strip()
        pwd = os.getenv('SMTP_PASSWORD', '').strip()
        from_ = os.getenv('ALERT_EMAIL_FROM', '').strip()
        to_ = os.getenv('ALERT_EMAIL_TO', self.cfg.mail_to).strip()
        if not (host and user and pwd and from_ and to_):
            self.log.warning('Email omitido: falta SMTP env')
            return
        try:
            m = EmailMessage()
            m['Subject'] = sub
            m['From'] = from_
            m['To'] = to_
            m.set_content(msg)
            with smtplib.SMTP(host, int(os.getenv('SMTP_PORT', '587')), timeout=20) as s:
                s.starttls(); s.login(user, pwd); s.send_message(m)
        except Exception as e:
            self.log.error('Email error: %s', e)

    def _recent_closed_trades(self, minutes: int = 60) -> List[Dict[str, Any]]:
        trades = self._read_jsonl(self.closed_trades_file)
        if not trades:
            return []
        cutoff = datetime.now(UTC) - timedelta(minutes=int(minutes))
        out: List[Dict[str, Any]] = []
        for t in trades:
            raw = t.get('closed_at')
            if not raw:
                continue
            try:
                dt = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
            except Exception:
                continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            if dt >= cutoff:
                out.append(t)
        return out

    def _loss_causes(self, trades: List[Dict[str, Any]]) -> Dict[str, Any]:
        losses = [t for t in trades if float(t.get('pnl', 0.0)) < 0]
        if not losses:
            return {
                'worst_side': 'n/a',
                'top_pattern': 'n/a',
                'avg_conf_loss': 0.0,
                'ha_mismatch_losses': 0,
                'h4_mismatch_losses': 0,
                'sideways_losses': 0,
            }
        sides: Dict[str, int] = {}
        patterns: Dict[str, int] = {}
        confs: List[float] = []
        ha_mismatch_losses = 0
        h4_mismatch_losses = 0
        sideways_losses = 0
        for t in losses:
            side = str(t.get('side', 'UNKNOWN'))
            sides[side] = sides.get(side, 0) + 1
            confs.append(float(t.get('confidence', 0)))
            for p in t.get('patterns', []) or []:
                patterns[str(p)] = patterns.get(str(p), 0) + 1
            side_u = side.upper()
            m15_ha = str(t.get('m15_ha', '')).lower()
            if (side_u == 'BUY' and m15_ha != 'bull') or (side_u == 'SELL' and m15_ha != 'bear'):
                ha_mismatch_losses += 1
            h4_tr = str(t.get('h4_trend', 'neutral')).lower()
            if (side_u == 'BUY' and h4_tr != 'bullish') or (side_u == 'SELL' and h4_tr != 'bearish'):
                h4_mismatch_losses += 1
            sideways_flag = bool(t.get('sideways_detected', False))
            try:
                range20_atr = float(t.get('m15_range20_atr', float('nan')))
            except Exception:
                range20_atr = float('nan')
            if sideways_flag or ((not np.isnan(range20_atr)) and range20_atr < float(self.cfg.min_range20_atr)):
                sideways_losses += 1
        worst_side = max(sides.items(), key=lambda x: x[1])[0] if sides else 'n/a'
        top_pattern = max(patterns.items(), key=lambda x: x[1])[0] if patterns else 'n/a'
        avg_conf_loss = float(np.mean(confs)) if confs else 0.0
        return {
            'worst_side': worst_side,
            'top_pattern': top_pattern,
            'avg_conf_loss': avg_conf_loss,
            'ha_mismatch_losses': ha_mismatch_losses,
            'h4_mismatch_losses': h4_mismatch_losses,
            'sideways_losses': sideways_losses,
        }

    def _auto_correct(self, pnl_1h: float, win_rate_1h: float, loss_causes: Dict[str, Any]) -> None:
        changed = False
        old = {
            'risk': float(self.cfg.risk),
            'conf_align': int(self.cfg.conf_align),
            'conf_counter': int(self.cfg.conf_counter),
            'min_trend_votes': int(self.cfg.min_trend_votes),
            'ha_impulse_mult': float(self.cfg.ha_impulse_mult),
        }
        if pnl_1h < 0:
            self.cfg.risk = max(0.002, float(self.cfg.risk) * 0.90)
            self.cfg.conf_align = min(95, int(self.cfg.conf_align) + 2)
            self.cfg.conf_counter = min(99, int(self.cfg.conf_counter) + 2)
            if win_rate_1h < 0.45:
                self.cfg.min_trend_votes = min(4, int(self.cfg.min_trend_votes) + 1)
                self.cfg.ha_impulse_mult = min(1.8, float(self.cfg.ha_impulse_mult) + 0.05)
            changed = True
        elif pnl_1h > 0 and win_rate_1h >= 0.60:
            self.cfg.risk = min(self.base_risk, float(self.cfg.risk) * 1.05)
            self.cfg.conf_align = max(self.base_conf_align, int(self.cfg.conf_align) - 1)
            self.cfg.conf_counter = max(self.base_conf_counter, int(self.cfg.conf_counter) - 1)
            self.cfg.min_trend_votes = max(self.base_min_trend_votes, int(self.cfg.min_trend_votes) - 1)
            self.cfg.ha_impulse_mult = max(self.base_ha_impulse_mult, float(self.cfg.ha_impulse_mult) - 0.02)
            changed = True
        if changed:
            self.log.warning(
                'AUTO_CORRECT | pnl_1h=%.2f wr_1h=%.2f causes=%s | risk %.4f->%.4f conf %s/%s->%s/%s votes %s->%s ha_mult %.2f->%.2f',
                pnl_1h,
                win_rate_1h,
                loss_causes,
                old['risk'],
                self.cfg.risk,
                old['conf_align'],
                old['conf_counter'],
                self.cfg.conf_align,
                self.cfg.conf_counter,
                old['min_trend_votes'],
                self.cfg.min_trend_votes,
                old['ha_impulse_mult'],
                self.cfg.ha_impulse_mult,
            )

    def _append_decision_audit(self, s: Dict[str, Any], executed: bool) -> None:
        if not bool(self.cfg.decision_audit_enabled):
            return
        bar_ts = int(s.get('time', 0) or 0)
        if bar_ts <= 0:
            return
        if bar_ts <= int(self.state.last_audit_bar or 0):
            return
        side = str(s.get('side', 'NONE')).upper()
        gates = list(s.get('gates', []))
        payload = {
            'bar_time': datetime.fromtimestamp(bar_ts, tz=UTC).isoformat(),
            'symbol': self.cfg.symbol,
            'decision': 'ENTER' if executed else 'NO_TRADE',
            'side': side,
            'confidence': int(s.get('conf', 0)),
            'buy_score': int(s.get('buy_score', 0)),
            'sell_score': int(s.get('sell_score', 0)),
            'threshold': int(s.get('threshold', 0)),
            'ml_prob_used': self._as_float(s.get('ml_prob_used', 0.5), 0.5),
            'ml_prob_buy': self._as_float(s.get('mlb', 0.5), 0.5),
            'ml_prob_sell': self._as_float(s.get('mls', 0.5), 0.5),
            'ml_qualified': bool(s.get('ml_qualified', False)),
            'ml_edge': self._as_float(s.get('ml_edge', 0.0), 0.0),
            'ml_prob_threshold': self._as_float(s.get('ml_prob_threshold', 0.0), 0.0),
            'aligned_with_d1': bool(s.get('aligned_with_d1', False)),
            'trend_votes': int(s.get('trend_votes', 0)),
            'gates': gates,
            'spread': self._as_float(s.get('spread', 0.0), 0.0),
            'spread_atr_ratio': self._as_float(s.get('spread_atr_ratio', 0.0), 0.0),
            'atr_ratio': self._as_float(s.get('atr_ratio', 1.0), 1.0),
            'h4_aligned': bool(s.get('h4_aligned', False)),
            'sideways_detected': bool(s.get('sideways_detected', False)),
            'm15_ha': s.get('m15', {}).get('ha', 'doji'),
            'm15_trend': s.get('m15', {}).get('trend', 'neutral'),
            'h1_trend': s.get('h1', {}).get('trend', 'neutral'),
            'h4_trend': s.get('h4', {}).get('trend', 'neutral'),
            'd1_trend': s.get('d1', {}).get('trend', 'neutral'),
        }
        self._append_jsonl(self.decision_audit_file, payload)
        self.state.last_audit_bar = bar_ts
        self._save_state()

    def _decision_daily_report(self) -> None:
        if not self.decision_audit_file.exists():
            return
        keep_days = max(7, int(self.cfg.decision_audit_retention_days))
        rows = self._read_jsonl(self.decision_audit_file)
        if not rows:
            return
        cutoff = datetime.now(UTC) - timedelta(days=keep_days)
        kept_rows: List[Dict[str, Any]] = []
        for row in rows:
            try:
                dt = datetime.fromisoformat(str(row.get('bar_time', '')).replace('Z', '+00:00'))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=UTC)
            except Exception:
                continue
            if dt >= cutoff:
                kept_rows.append(row)
        if len(kept_rows) != len(rows):
            self._write_jsonl(self.decision_audit_file, kept_rows)
        day = datetime.now(UTC).date().isoformat()
        rows_today = [r for r in kept_rows if str(r.get('bar_time', '')).startswith(day)]
        gate_counts: Dict[str, int] = {}
        for row in rows_today:
            for g in row.get('gates', []) or []:
                gate = str(g)
                gate_counts[gate] = gate_counts.get(gate, 0) + 1
        sorted_gates = sorted(gate_counts.items(), key=lambda x: x[1], reverse=True)
        report = {
            'generated_at': datetime.now(UTC).isoformat(),
            'symbol': self.cfg.symbol,
            'date': day,
            'audited_bars': len(rows_today),
            'entries': sum(1 for r in rows_today if str(r.get('decision', '')) == 'ENTER'),
            'no_trades': sum(1 for r in rows_today if str(r.get('decision', '')) == 'NO_TRADE'),
            'top_blockers': [{'gate': g, 'count': c} for g, c in sorted_gates[:10]],
        }
        self.decision_daily_report_file.write_text(json.dumps(report, indent=2), encoding='utf-8')

    def _hourly_review(self) -> None:
        now_ts = int(datetime.now(UTC).timestamp())
        last_ts = int(self.state.last_hourly_review_ts or 0)
        if last_ts > 0 and (now_ts - last_ts) < 3600:
            return
        self._decision_daily_report()
        trades_1h = self._recent_closed_trades(minutes=60)
        n = len(trades_1h)
        wins = sum(1 for t in trades_1h if float(t.get('pnl', 0.0)) > 0)
        losses = sum(1 for t in trades_1h if float(t.get('pnl', 0.0)) < 0)
        pnl_1h = float(sum(float(t.get('pnl', 0.0)) for t in trades_1h))
        wr_1h = (wins / n) if n > 0 else 0.0
        open_pos = list(mt5.positions_get(symbol=self.cfg.symbol) or [])
        open_profit = float(sum(float(getattr(p, 'profit', 0.0)) for p in open_pos))
        causes = self._loss_causes(trades_1h)
        self.log.warning(
            'HOURLY_REVIEW | closed_1h=%s wins=%s losses=%s wr=%.2f pnl_1h=%.2f | open=%s open_profit=%.2f | risk=%.4f conf=%s/%s votes=%s ha_mult=%.2f causes=%s',
            n,
            wins,
            losses,
            wr_1h,
            pnl_1h,
            len(open_pos),
            open_profit,
            self.cfg.risk,
            self.cfg.conf_align,
            self.cfg.conf_counter,
            self.cfg.min_trend_votes,
            self.cfg.ha_impulse_mult,
            causes,
        )
        if n > 0 and pnl_1h < 0:
            self._auto_correct(pnl_1h, wr_1h, causes)
        self.state.last_hourly_review_ts = now_ts
        self._save_state()

    def _mt5_init(self):
        login = os.getenv('DERIV_LOGIN') or os.getenv('MT5_LOGIN')
        password = os.getenv('DERIV_PASSWORD') or os.getenv('MT5_PASSWORD')
        server = os.getenv('DERIV_SERVER') or os.getenv('MT5_SERVER')
        mt5_path = os.getenv('MT5_PATH', '').strip()
        timeout_ms = int(os.getenv('AGENT_MT5_INIT_TIMEOUT_MS', '20000'))
        portable = os.getenv('AGENT_MT5_PORTABLE', '0').strip().lower() in ('1', 'true', 'yes')
        init_kwargs: Dict[str, Any] = {'timeout': timeout_ms, 'portable': portable}
        if mt5_path:
            init_kwargs['path'] = mt5_path
        ok = False
        if login and password and server:
            ok = mt5.initialize(login=int(login), password=password, server=server, **init_kwargs)
        if not ok:
            ok = mt5.initialize(**init_kwargs)
        if not ok:
            raise RuntimeError(f'MT5 init failed: {mt5.last_error()}')
        if not mt5.symbol_select(self.cfg.symbol, True):
            raise RuntimeError(f'Symbol select failed: {mt5.last_error()}')
        a = mt5.account_info(); t = mt5.terminal_info()
        self.log.info('Connected account=%s server=%s trade_terminal=%s trade_account=%s', getattr(a, 'login', None), getattr(a, 'server', None), getattr(t, 'trade_allowed', None), getattr(a, 'trade_allowed', None))
        self.mt5_ready = True

    def _mt5_shutdown(self):
        try:
            mt5.shutdown()
        except Exception:
            pass
        self.mt5_ready = False

    def _ensure_mt5(self, max_attempts: int = 0, retry_delay: int = 10) -> bool:
        if self.mt5_ready:
            info = mt5.terminal_info()
            if info is not None:
                return True
            self.log.warning('MT5 link lost, reconnecting...')
            self._mt5_shutdown()

        attempt = 0
        while not self.stop:
            attempt += 1
            try:
                self._mt5_init()
                return True
            except Exception as e:
                self.log.error('MT5 init attempt %s failed: %s', attempt, e)
                self.mt5_ready = False
                if max_attempts > 0 and attempt >= max_attempts:
                    return False
                time.sleep(max(1, retry_delay))
        return False

    def _rates(self, tf: int, n: int):
        r = mt5.copy_rates_from_pos(self.cfg.symbol, tf, 0, n)
        if r is None or len(r) < 120:
            raise RuntimeError(f'No rates tf={tf}')
        return r['time'].astype(np.int64), r['open'].astype(np.float64), r['high'].astype(np.float64), r['low'].astype(np.float64), r['close'].astype(np.float64)

    def _ml_train(self, t, o, h, l, c):
        if not ML_OK or c.size < 500:
            self.ml_val_acc = 0.0
            return
        e20, e50, rs, at = ema(c, 20), ema(c, 50), rsi(c, 14), atr(h, l, c, 14)
        ad = adx(h, l, c, 14)
        ho, hc = ha(o, h, l, c)
        # Pre-compute HA color (-1/0/1) y run consecutivo
        ha_col = np.where(hc > ho, 1.0, np.where(hc < ho, -1.0, 0.0))
        ha_run = np.ones(c.size, dtype=np.float64)
        for _k in range(1, c.size):
            if ha_col[_k] == ha_col[_k-1] and ha_col[_k] != 0.0:
                ha_run[_k] = ha_run[_k-1] + 1.0
        X, y = [], []
        for i in range(55, c.size - 4):
            if np.isnan(e20[i]) or np.isnan(e50[i]) or np.isnan(rs[i]) or np.isnan(at[i]) or at[i] <= 0:
                continue
            if c[i] == 0 or c[i-1] == 0 or c[i-4] == 0 or c[i-10] == 0:
                continue
            # ---- features originales ----
            r1  = (c[i]-c[i-1])/c[i-1]
            r4  = (c[i]-c[i-4])/c[i-4]
            eg  = (e20[i]-e50[i])/c[i]
            rn  = rs[i]/100.0
            ar  = at[i]/c[i]
            hb  = (hc[i]-ho[i])/c[i]
            # ---- nuevas features ----
            # 7: cambio color HA (flip)
            hf  = 1.0 if (ha_col[i] != ha_col[i-1] and ha_col[i] != 0.0) else 0.0
            # 8: run consecutivo HA normalizado (cap 10)
            hr  = min(ha_run[i], 10.0) / 10.0
            # 9: ADX normalizado
            adxn = ad[i]/100.0 if not np.isnan(ad[i]) else 0.5
            # 10: ratio cuerpo vela real (0=doji, 1=vela sólida)
            crange = h[i] - l[i]
            br   = abs(c[i]-o[i]) / crange if crange > 0 else 0.0
            # 11-12: distancia a máx/mín de 20 barras (soporte/resistencia)
            h20  = float(np.max(h[i-20:i+1]))
            l20  = float(np.min(l[i-20:i+1]))
            dh   = (h20 - c[i]) / c[i]          # dist a resistencia
            dl   = (c[i] - l20) / c[i]          # dist a soporte
            # 13: posición precio en rango 20 barras (S/R proxy)
            r20  = h20 - l20
            pp   = (c[i] - l20) / r20 if r20 > 0 else 0.5
            # 14: momentum 10 velas
            m10  = (c[i]-c[i-10])/c[i-10]
            X.append([r1, r4, eg, rn, ar, hb, hf, hr, adxn, br, dh, dl, pp, m10])
            y.append(1 if c[i+4] > c[i] + 0.25*at[i] else 0)
        if len(X) < 150:
            self.ml_val_acc = 0.0
            return
        X = np.array(X); y = np.array(y)
        split = int(len(X) * 0.8)
        self.scaler = StandardScaler().fit(X[:split])
        self.model = SGDClassifier(loss='log_loss', random_state=42, max_iter=2500, class_weight='balanced')
        self.model.fit(self.scaler.transform(X[:split]), y[:split])
        acc = float(np.mean(self.model.predict(self.scaler.transform(X[split:])) == y[split:])) if len(X[split:]) else 0.0
        self.ml_val_acc = acc
        self.state.ml_bar = int(t[-1])
        self.log.info('ML retrained samples=%s val_acc=%.3f qualified=%s', len(X), acc, acc >= float(self.cfg.min_ml_quality))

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
        p = self.model.predict_proba(self.scaler.transform(x))[0, 1]
        return float(p), float(1.0 - p), feat

    def _score(self):
        t15,o15,h15,l15,c15 = self._rates(mt5.TIMEFRAME_M15, 1200)
        t1,o1,h1,l1,c1 = self._rates(mt5.TIMEFRAME_H1, 700)
        t4,o4,h4,l4,c4 = self._rates(mt5.TIMEFRAME_H4, 700)
        td,od,hd,ld,cd = self._rates(mt5.TIMEFRAME_D1, 700)
        if ML_OK and (self.model is None or (int(t15[-1]) - self.state.ml_bar) >= 24*15*60):
            self._ml_train(t15, o15, h15, l15, c15)

        def snap(o,h,l,c):
            e20, e50, e200, rs, at = ema(c,20), ema(c,50), ema(c,200), rsi(c,14), atr(h,l,c,14)
            ho, hc = ha(o,h,l,c)
            col = 'bull' if hc[-1] > ho[-1] else 'bear' if hc[-1] < ho[-1] else 'doji'
            run = 1
            for k in range(len(c)-2, -1, -1):
                colk = 'bull' if hc[k] > ho[k] else 'bear' if hc[k] < ho[k] else 'doji'
                if colk == col:
                    run += 1
                else:
                    break
            ha_body = np.abs(hc - ho)
            ha_avg = float(np.nanmean(ha_body[-20:])) if ha_body.size >= 20 else float(np.nanmean(ha_body))
            ema_gap = float(abs(e20[-1] - e50[-1]) / c[-1]) if c[-1] != 0 and (not np.isnan(e20[-1])) and (not np.isnan(e50[-1])) else 0.0
            bars_since_flip = max(0, int(run - 1))
            range20_atr = float('nan')
            if len(c) >= 20 and (not np.isnan(at[-1])) and at[-1] > 0:
                range20 = float(np.max(h[-20:]) - np.min(l[-20:]))
                range20_atr = range20 / float(at[-1])
            return {
                'trend': trend(c[-1], e20[-1], e50[-1]),
                'trend200': trend(c[-1], e50[-1], e200[-1]),
                'rsi': rs[-1],
                'atr': at[-1],
                'ha': col,
                'run': run,
                'bars_since_flip': bars_since_flip,
                'close': c[-1],
                'ema_gap': ema_gap,
                'ha_size': float(ha_body[-1]) if ha_body.size else 0.0,
                'ha_size_avg20': ha_avg if (not np.isnan(ha_avg)) else 0.0,
                'range20_atr': range20_atr,
            }

        m15, h1s, h4s, d1s = snap(o15,h15,l15,c15), snap(o1,h1,l1,c1), snap(o4,h4,l4,c4), snap(od,hd,ld,cd)
        p = patt(o15,h15,l15,c15)
        ml_buy, ml_sell, ml_features = self._ml_probs(o15,h15,l15,c15)
        ml_qualified = (
            self.model is not None
            and self.scaler is not None
            and float(self.ml_val_acc) >= float(self.cfg.min_ml_quality)
        )
        tick = mt5.symbol_info_tick(self.cfg.symbol)
        spread = abs(tick.ask - tick.bid) if tick else 999

        def side_score(side: str):
            s = 0
            if side == 'BUY':
                if m15['ha'] == 'bull' and m15['run'] >= 2: s += 15
                if 'bull_engulf' in p or 'break_up' in p: s += 20
                if 45 <= m15['rsi'] <= 72: s += 10
                if m15['trend'] == 'bullish': s += 8
                if m15['trend'] == 'bearish': s -= 8
                if h1s['ha'] == 'bull': s += 15
                # H4 HA es el filtro de TENDENCIA GENERAL (reemplaza D1 EMA - mas responsivo para TM_V75)
                if h4s['ha'] == 'bull': s += 20
                if h4s['ha'] == 'bear': s -= 10
                # D1 solo como contexto secundario de muy largo plazo (peso reducido)
                if d1s['ha'] == 'bull': s += 5
                # ML contributes in both directions: penalize low probability, reward high probability.
                s += int((ml_buy - 0.5) * float(self.cfg.ml_score_weight))
                s += self._pattern_bonus('BUY', p)
                return s, ml_buy
            if m15['ha'] == 'bear' and m15['run'] >= 2: s += 15
            if 'bear_engulf' in p or 'break_down' in p: s += 20
            if 28 <= m15['rsi'] <= 55: s += 10
            if m15['trend'] == 'bearish': s += 8
            if m15['trend'] == 'bullish': s -= 8
            if h1s['ha'] == 'bear': s += 15
            # H4 HA es el filtro de TENDENCIA GENERAL (reemplaza D1 EMA - mas responsivo para TM_V75)
            if h4s['ha'] == 'bear': s += 20
            if h4s['ha'] == 'bull': s -= 10
            # D1 solo como contexto secundario de muy largo plazo (peso reducido)
            if d1s['ha'] == 'bear': s += 5
            s += int((ml_sell - 0.5) * float(self.cfg.ml_score_weight))
            s += self._pattern_bonus('SELL', p)
            return s, ml_sell

        bs, bp = side_score('BUY')
        ss, sp = side_score('SELL')
        side, conf, prob = ('BUY', bs, bp) if bs >= ss else ('SELL', ss, sp)
        # H4 HA es el filtro de tendencia general (mas responsivo que D1 EMA para TM_V75 sintetico 24/7)
        aligned = (side == 'BUY' and h4s['ha'] == 'bull') or (side == 'SELL' and h4s['ha'] == 'bear')
        th = self.cfg.conf_align if aligned else self.cfg.conf_counter
        if (not ml_qualified) and (not bool(self.cfg.require_ml_for_entry)):
            th += int(self.cfg.ml_unqualified_conf_penalty)
        if (not aligned) and prob < 0.62:
            th += 8
        # trend_votes: M15 + H1 + H4 HA + D1 HA (4 TF responsivos)
        trend_votes_buy = int((m15['ha'] == 'bull') + (h1s['ha'] == 'bull') + (h4s['ha'] == 'bull') + (d1s['ha'] == 'bull'))
        trend_votes_sell = int((m15['ha'] == 'bear') + (h1s['ha'] == 'bear') + (h4s['ha'] == 'bear') + (d1s['ha'] == 'bear'))
        trend_votes = trend_votes_buy if side == 'BUY' else trend_votes_sell
        ml_edge = abs(ml_buy - ml_sell)
        atr_hist = atr(h15, l15, c15, 14)
        atr_valid = atr_hist[~np.isnan(atr_hist)]
        atr_median = float(np.median(atr_valid[-192:])) if atr_valid.size >= 40 else float('nan')
        atr_ratio = (m15['atr'] / atr_median) if (not np.isnan(m15['atr']) and not np.isnan(atr_median) and atr_median > 0) else 1.0
        spread_atr_ratio = (spread / m15['atr']) if (m15['atr'] and (not np.isnan(m15['atr'])) and m15['atr'] > 0) else float('inf')
        gates: List[str] = []
        ml_prob_th = float('nan')
        bar_hour_utc = datetime.fromtimestamp(int(t15[-1]), tz=UTC).hour
        if self.allowed_hours_utc and bar_hour_utc not in self.allowed_hours_utc:
            gates.append('session')
        if spread > self.cfg.spread_max:
            gates.append('spread_abs')
        if conf < th:
            gates.append('conf')
        if ml_qualified and ml_edge < self.cfg.min_ml_edge:
            gates.append('ml_edge')
        if ml_qualified:
            ml_prob_th = float(self.cfg.min_ml_prob_align) if aligned else float(self.cfg.min_ml_prob_counter)
            if prob < ml_prob_th:
                gates.append('ml_prob')
        elif bool(self.cfg.require_ml_for_entry):
            gates.append('ml_unqualified')
        if atr_ratio < self.cfg.min_atr_ratio or atr_ratio > self.cfg.max_atr_ratio:
            gates.append('atr_regime')
        if spread_atr_ratio > self.cfg.max_spread_atr_ratio:
            gates.append('spread_atr')
        if trend_votes < int(self.cfg.min_trend_votes):
            gates.append('trend_votes')
        if m15.get('ema_gap', 0.0) < float(self.cfg.min_ema_gap):
            gates.append('ema_gap')
        ha_avg20 = float(m15.get('ha_size_avg20', 0.0))
        if ha_avg20 > 0 and float(m15.get('ha_size', 0.0)) < (ha_avg20 * float(self.cfg.ha_impulse_mult)):
            gates.append('ha_impulse')
        expected_ha = 'bull' if side == 'BUY' else 'bear'
        if m15.get('ha') != expected_ha:
            gates.append('ha_dir')
        if int(m15.get('bars_since_flip', 999)) > int(self.cfg.max_bars_since_ha_flip):
            gates.append('ha_stale')
        if bool(self.cfg.require_m15_ema200_alignment):
            if (side == 'BUY' and m15.get('trend200') != 'bullish') or (side == 'SELL' and m15.get('trend200') != 'bearish'):
                gates.append('m15_ema200')
        range20_atr = float(m15.get('range20_atr', float('nan')))
        rsi_now = float(m15.get('rsi', float('nan')))
        if (side == 'BUY' and (not np.isnan(rsi_now)) and rsi_now > float(self.cfg.max_rsi_buy)) or (
            side == 'SELL' and (not np.isnan(rsi_now)) and rsi_now < float(self.cfg.min_rsi_sell)
        ):
            gates.append('rsi_extreme')
        sideways_range = (not np.isnan(range20_atr)) and (range20_atr < float(self.cfg.min_range20_atr))
        sideways_rsi = (
            (not np.isnan(rsi_now))
            and (abs(rsi_now - 50.0) <= float(self.cfg.rsi_sideways_band))
            and (m15.get('trend') == 'neutral')
            and (h1s.get('trend') == 'neutral')
        )
        sideways_detected = bool(sideways_range or sideways_rsi)
        if sideways_detected:
            gates.append('sideways')
        h4_aligned = ((side == 'BUY') and (h4s.get('trend') == 'bullish')) or ((side == 'SELL') and (h4s.get('trend') == 'bearish'))
        if bool(self.cfg.require_h4_alignment) and (not h4_aligned):
            gates.append('h4_align')
        if gates:
            side = 'NONE'
        return {
            'side': side,
            'conf': conf,
            'spread': spread,
            'spread_atr_ratio': spread_atr_ratio,
            'atr_ratio': atr_ratio,
            'ml_edge': ml_edge,
            'ml_qualified': ml_qualified,
            'trend_votes': trend_votes,
            'gates': gates,
            'm15': m15,
            'h1': h1s,
            'h4': h4s,
            'd1': d1s,
            'time': int(t15[-1]),
            'mlb': ml_buy,
            'mls': ml_sell,
            'buy_score': int(bs),
            'sell_score': int(ss),
            'threshold': int(th),
            'ml_prob_threshold': ml_prob_th if not np.isnan(ml_prob_th) else 0.0,
            'ml_prob_used': float(prob),
            'aligned_with_d1': bool(aligned),
            'entry_hour_utc': int(bar_hour_utc),
            'patterns': sorted(list(p)),
            'ml_features': ml_features,
            'h4_aligned': h4_aligned,
            'sideways_detected': sideways_detected,
        }

    def _drawdown_pct(self, equity: float | None = None) -> float:
        if equity is None:
            acc = mt5.account_info()
            if not acc:
                return 0.0
            equity = float(getattr(acc, 'equity', 0.0) or 0.0)
        peak = float(self.state.eq_peak or 0.0)
        if equity <= 0:
            return 0.0
        if peak <= 0:
            peak = equity
        return max(0.0, ((peak - equity) / peak) * 100.0)

    def _risk_factor(self, dd_pct: float) -> float:
        soft = float(self.cfg.dd_soft)
        hard = float(self.cfg.dd_hard)
        min_factor = max(0.05, min(1.0, float(self.cfg.min_risk_factor)))
        if hard <= soft:
            return min_factor if dd_pct >= soft else 1.0
        if dd_pct <= soft:
            return 1.0
        if dd_pct >= hard:
            return min_factor
        frac = (dd_pct - soft) / (hard - soft)
        return max(min_factor, 1.0 - frac * (1.0 - min_factor))

    def _volume(self, entry: float, sl: float, side: str) -> float:
        info, acc = mt5.symbol_info(self.cfg.symbol), mt5.account_info()
        if not info or not acc:
            return 0.0
        equity = float(getattr(acc, 'equity', 0.0) or 0.0)
        if equity <= 0:
            equity = float(getattr(acc, 'balance', 0.0) or 0.0)
        dd_pct = self._drawdown_pct(equity)
        risk_factor = self._risk_factor(dd_pct)
        risk_money = equity * self.cfg.risk * risk_factor
        dist = abs(entry - sl)
        tv = float(info.trade_tick_value or 0)
        ts = float(info.trade_tick_size or 0)
        if dist <= 0 or tv <= 0 or ts <= 0:
            return 0.0
        mlot = (dist / ts) * tv
        if mlot <= 0:
            return 0.0
        raw = risk_money / mlot
        step = float(info.volume_step or 0.1)
        if step <= 0:
            step = 0.1
        v = math.floor(raw / step) * step
        vmin = float(info.volume_min or step)
        vmax = float(info.volume_max or v)
        if v < vmin:
            v = vmin
        v = min(vmax, v)
        step_s = f'{step:.10f}'.rstrip('0')
        vol_dec = len(step_s.split('.')[1]) if '.' in step_s else 0
        v = round(v, vol_dec)
        tick = mt5.symbol_info_tick(self.cfg.symbol)
        price_for_margin = entry
        if tick:
            price_for_margin = tick.ask if side == 'BUY' else tick.bid
        order_type = mt5.ORDER_TYPE_BUY if side == 'BUY' else mt5.ORDER_TYPE_SELL
        margin = mt5.order_calc_margin(order_type, self.cfg.symbol, v, float(price_for_margin))
        free_margin = float(getattr(acc, 'margin_free', 0.0) or 0.0)
        if margin is not None and margin > 0 and free_margin > 0:
            max_usable_margin = free_margin * 0.80
            if margin > max_usable_margin:
                scaled = math.floor((v * (max_usable_margin / margin)) / step) * step
                if scaled < vmin:
                    self.log.warning('Skip open: margin too tight (needed=%.2f free=%.2f)', margin, free_margin)
                    return 0.0
                v = round(min(vmax, scaled), vol_dec)
        return float(v)

    def _sl_for_locked_profit(self, side: str, entry: float, volume: float, lock_usd: float, current_price: float) -> float | None:
        """
        Compute a SL that guarantees approximately `lock_usd` of profit.
        """
        if lock_usd <= 0 or volume <= 0:
            return None
        info = mt5.symbol_info(self.cfg.symbol)
        if not info:
            return None
        tick_value = float(info.trade_tick_value or 0.0)
        tick_size = float(info.trade_tick_size or 0.0)
        if tick_value <= 0 or tick_size <= 0:
            return None
        # profit_usd = price_move * volume * (tick_value / tick_size)
        usd_per_price = volume * (tick_value / tick_size)
        if usd_per_price <= 0:
            return None
        price_move = lock_usd / usd_per_price
        if side == 'BUY':
            sl = entry + price_move
            if sl >= current_price:
                return None
            return float(sl)
        sl = entry - price_move
        if sl <= current_price:
            return None
        return float(sl)

    def _order(self, side: str, sl: float, tp: float, conf: int, signal_ctx: Dict[str, Any]) -> bool:
        # Solo contar posiciones abiertas por ESTE agente (magic propio) para no bloquear con posiciones de otros bots
        own_positions = [p for p in (mt5.positions_get(symbol=self.cfg.symbol) or []) if p.magic == self.cfg.magic]
        if len(own_positions) >= 1:
            self.log.info('Skip open: max 1 position (own magic)')
            return False
        ti, ai = mt5.terminal_info(), mt5.account_info()
        if not ti or not ai or not ti.trade_allowed or not ai.trade_allowed:
            self.log.warning('Skip open: AutoTrading disabled terminal/account')
            return False
        tick = mt5.symbol_info_tick(self.cfg.symbol)
        if not tick:
            return False
        price = tick.ask if side == 'BUY' else tick.bid
        vol = self._volume(price, sl, side=side)
        if vol <= 0:
            self.log.warning('Skip open: volume <= 0')
            return False
        req = {
            'action': mt5.TRADE_ACTION_DEAL,
            'symbol': self.cfg.symbol,
            'volume': vol,
            'type': mt5.ORDER_TYPE_BUY if side == 'BUY' else mt5.ORDER_TYPE_SELL,
            'price': float(price),
            'sl': float(sl),
            'tp': float(tp),
            'deviation': 30,
            'magic': self.cfg.magic,
            'comment': f'expert_tmv75 c{conf}',
            'type_time': mt5.ORDER_TIME_GTC,
            'type_filling': mt5.ORDER_FILLING_FOK,
        }
        if self.dry:
            self.log.info('DRY order %s', req)
            return True
        res = mt5.order_send(req)
        if not res or res.retcode != mt5.TRADE_RETCODE_DONE:
            self.log.error('Order fail ret=%s err=%s', getattr(res, 'retcode', None), mt5.last_error())
            return False
        pos_id = str(int(res.order))
        current_pos = list(mt5.positions_get(symbol=self.cfg.symbol) or [])
        if current_pos:
            pos_id = str(current_pos[0].ticket)
        self.state.tickets[pos_id] = {
            'risk_distance': float(abs(price - sl)),
            'side': side,
            'confidence': int(conf),
            'patterns': list(signal_ctx.get('patterns', [])),
            'd1_trend': signal_ctx.get('d1', {}).get('trend', 'neutral'),
            'h1_trend': signal_ctx.get('h1', {}).get('trend', 'neutral'),
            'h4_trend': signal_ctx.get('h4', {}).get('trend', 'neutral'),
            'm15_ha': signal_ctx.get('m15', {}).get('ha', 'doji'),
            'm15_run': int(signal_ctx.get('m15', {}).get('run', 0)),
            'm15_bars_since_flip': int(signal_ctx.get('m15', {}).get('bars_since_flip', 999)),
            'm15_range20_atr': float(signal_ctx.get('m15', {}).get('range20_atr', 0.0)),
            'm15_rsi': float(signal_ctx.get('m15', {}).get('rsi', 50.0)),
            'm15_trend': signal_ctx.get('m15', {}).get('trend', 'neutral'),
            'm15_trend200': signal_ctx.get('m15', {}).get('trend200', 'neutral'),
            'h4_aligned': bool(signal_ctx.get('h4_aligned', False)),
            'sideways_detected': bool(signal_ctx.get('sideways_detected', False)),
            'ml_buy': float(signal_ctx.get('mlb', 0.5)),
            'ml_sell': float(signal_ctx.get('mls', 0.5)),
            'ml_features': list(signal_ctx.get('ml_features', [])),
            'buy_score': int(signal_ctx.get('buy_score', 0)),
            'sell_score': int(signal_ctx.get('sell_score', 0)),
            'threshold': int(signal_ctx.get('threshold', 0)),
            'ml_prob_threshold': float(signal_ctx.get('ml_prob_threshold', 0.0)),
            'aligned_with_d1': bool(signal_ctx.get('aligned_with_d1', False)),
            'entry_gates': list(signal_ctx.get('gates', [])),
            'opened_at': datetime.now(UTC).isoformat(),
        }
        self._save_state()
        msg = f'Apertura {side} {self.cfg.symbol} ticket={pos_id} vol={vol} entry={price:.5f} sl={sl:.5f} tp={tp:.5f} conf={conf}'
        self.log.warning(msg)
        self._mail(f'[AGENTE] OPEN {side} {self.cfg.symbol}', msg)
        return True

    def _mod_sl(self, pos, sl_new: float):
        req = {'action': mt5.TRADE_ACTION_SLTP, 'symbol': self.cfg.symbol, 'position': pos.ticket, 'sl': float(sl_new), 'tp': float(pos.tp), 'magic': self.cfg.magic, 'comment': 'expert_manage'}
        r = mt5.order_send(req)
        return bool(r and r.retcode == mt5.TRADE_RETCODE_DONE)

    def _manage(self, atr15: float):
        pos = list(mt5.positions_get(symbol=self.cfg.symbol) or [])
        for p in pos:
            meta = self.state.tickets.get(str(p.ticket), {})
            rd = float(meta.get('risk_distance', abs(p.price_open - p.sl) if p.sl > 0 else 0))
            if rd <= 0 or atr15 <= 0:
                continue
            profit_usd = float(getattr(p, 'profit', 0.0))
            if p.type == mt5.POSITION_TYPE_BUY:
                g = p.price_current - p.price_open
                be = p.price_open + 0.05 * rd
                if g >= self.cfg.be_r * rd and (p.sl <= 0 or p.sl < be):
                    if (not self.dry) and self._mod_sl(p, be): self.log.info('BE BUY ticket=%s', p.ticket)
                candidates: List[float] = []
                tr = p.price_current - self.cfg.tr_atr * atr15
                if (g >= 1.2 * rd or profit_usd >= self.cfg.trail_usd_trigger) and tr > p.sl and tr < p.price_current:
                    candidates.append(float(tr))
                if profit_usd >= self.cfg.trail_usd_trigger:
                    step = max(1.0, float(self.cfg.trail_usd_step))
                    lock_usd = math.floor(profit_usd / step) * step
                    lock_sl = self._sl_for_locked_profit('BUY', float(p.price_open), float(p.volume), lock_usd, float(p.price_current))
                    if lock_sl is not None and lock_sl > p.sl:
                        candidates.append(float(lock_sl))
                if candidates:
                    new_sl = max(candidates)
                    if new_sl > p.sl and new_sl < p.price_current:
                        if (not self.dry) and self._mod_sl(p, new_sl):
                            self.log.info('TR BUY ticket=%s sl=%.5f profit_usd=%.2f', p.ticket, new_sl, profit_usd)
            else:
                g = p.price_open - p.price_current
                be = p.price_open - 0.05 * rd
                if g >= self.cfg.be_r * rd and (p.sl <= 0 or p.sl > be):
                    if (not self.dry) and self._mod_sl(p, be): self.log.info('BE SELL ticket=%s', p.ticket)
                candidates: List[float] = []
                tr = p.price_current + self.cfg.tr_atr * atr15
                if (g >= 1.2 * rd or profit_usd >= self.cfg.trail_usd_trigger) and (p.sl <= 0 or tr < p.sl) and tr > p.price_current:
                    candidates.append(float(tr))
                if profit_usd >= self.cfg.trail_usd_trigger:
                    step = max(1.0, float(self.cfg.trail_usd_step))
                    lock_usd = math.floor(profit_usd / step) * step
                    lock_sl = self._sl_for_locked_profit('SELL', float(p.price_open), float(p.volume), lock_usd, float(p.price_current))
                    if lock_sl is not None and (p.sl <= 0 or lock_sl < p.sl):
                        candidates.append(float(lock_sl))
                if candidates:
                    new_sl = min(candidates)
                    if (p.sl <= 0 or new_sl < p.sl) and new_sl > p.price_current:
                        if (not self.dry) and self._mod_sl(p, new_sl):
                            self.log.info('TR SELL ticket=%s sl=%.5f profit_usd=%.2f', p.ticket, new_sl, profit_usd)
        self._save_state()

    def _risk_guard(self) -> bool:
        a = mt5.account_info()
        if not a:
            return False
        eq = float(a.equity)
        if self.state.eq_peak <= 0:
            self.state.eq_peak = eq
        if eq > self.state.eq_peak:
            self.state.eq_peak = eq
        dd = 0.0 if self.state.eq_peak <= 0 else ((self.state.eq_peak - eq) / self.state.eq_peak) * 100.0
        if dd >= self.cfg.max_dd:
            if not self.state.halted:
                self.state.halted = True
                self.log.error('EMERGENCY STOP: DD %.2f%% >= %.2f%%', dd, self.cfg.max_dd)
                self._mail('[AGENTE] EMERGENCY STOP', f'Drawdown {dd:.2f}% supero limite {self.cfg.max_dd:.2f}%')
            self._save_state()
            return False
        self._save_state()
        return True

    def cycle(self):
        if not self._risk_guard():
            return
        s = self._score()
        # Notificar cambio de tendencia en H4 HA (filtro general activo)
        h4_ha_now = s['h4']['ha']
        if h4_ha_now != self.state.daily:
            old = self.state.daily
            self.state.daily = h4_ha_now
            self._save_state()
            self._mail(f'[AGENTE] Trend H4 Change {self.cfg.symbol}', f'{old} -> {h4_ha_now}')
        open_positions = list(mt5.positions_get(symbol=self.cfg.symbol) or [])
        self._sync_closed_trades(open_positions)
        self._hourly_review()
        self._manage(s['m15']['atr'])
        open_positions = list(mt5.positions_get(symbol=self.cfg.symbol) or [])
        # Solo considerar posiciones del magic propio para no bloquear con bots terceros
        own_open = [p for p in open_positions if p.magic == self.cfg.magic]
        if len(own_open) > 0:
            self.log.info('Position active | side=%s conf=%s', s['side'], s['conf'])
            audit_signal = dict(s)
            audit_signal['side'] = 'NONE'
            audit_signal['gates'] = list(s.get('gates', [])) + ['position_open']
            self._append_decision_audit(audit_signal, executed=False)
            self.state.last_bar = s['time']; self._save_state(); return
        if s['time'] <= self.state.last_bar:
            return
        self.state.last_bar = s['time']; self._save_state()
        now_ts = int(datetime.now(UTC).timestamp())
        if int(self.state.cooldown_until or 0) > now_ts:
            remaining = int(self.state.cooldown_until) - now_ts
            self.log.info('Cooldown active | remaining_sec=%s | loss_streak=%s', remaining, self.state.loss_streak)
            audit_signal = dict(s)
            audit_signal['side'] = 'NONE'
            audit_signal['gates'] = list(s.get('gates', [])) + ['cooldown']
            self._append_decision_audit(audit_signal, executed=False)
            return
        if s['side'] == 'NONE':
            gates_str = ','.join(s.get('gates', [])) if s.get('gates') else 'none'
            self.log.info(
                'No trade | gates=%s | spread=%.5f spread_atr=%.3f atr_ratio=%.3f ml_edge=%.3f votes=%s | trends m15/h1/h4/d1=%s/%s/%s/%s | conf=%s',
                gates_str,
                s['spread'],
                float(s.get('spread_atr_ratio', 0.0)),
                float(s.get('atr_ratio', 1.0)),
                float(s.get('ml_edge', 0.0)),
                int(s.get('trend_votes', 0)),
                s['m15']['trend'],
                s['h1']['trend'],
                s['h4']['trend'],
                s['d1']['trend'],
                s['conf'],
            )
            self._append_decision_audit(s, executed=False)
            return
        tick = mt5.symbol_info_tick(self.cfg.symbol)
        if not tick:
            audit_signal = dict(s)
            audit_signal['side'] = 'NONE'
            audit_signal['gates'] = list(s.get('gates', [])) + ['no_tick']
            self._append_decision_audit(audit_signal, executed=False)
            return
        entry = tick.ask if s['side'] == 'BUY' else tick.bid
        if np.isnan(s['m15']['atr']) or s['m15']['atr'] <= 0:
            audit_signal = dict(s)
            audit_signal['side'] = 'NONE'
            audit_signal['gates'] = list(s.get('gates', [])) + ['atr_invalid']
            self._append_decision_audit(audit_signal, executed=False)
            return
        sd = s['m15']['atr'] * self.cfg.sl_atr
        td = s['m15']['atr'] * self.cfg.tp_atr
        rr = (td / sd) if sd > 0 else 0.0
        if rr < float(self.cfg.min_rr):
            self.log.info('No trade | rr=%.3f below min_rr=%.3f', rr, float(self.cfg.min_rr))
            audit_signal = dict(s)
            audit_signal['side'] = 'NONE'
            audit_signal['gates'] = list(s.get('gates', [])) + ['rr']
            self._append_decision_audit(audit_signal, executed=False)
            return
        sl = entry - sd if s['side'] == 'BUY' else entry + sd
        tp = entry + td if s['side'] == 'BUY' else entry - td
        opened = self._order(s['side'], sl, tp, int(s['conf']), s)
        self._append_decision_audit(s, executed=bool(opened))

    def run(self, once: bool = False):
        self._sanitize_closed_trades_history()
        self._refresh_pattern_report()
        self.log.info(
            'Agent started | symbol=%s risk=%.2f%% dd_soft/hard=%.2f/%.2f min_risk_factor=%.2f max_dd=%.2f%% spread_max=%.5f spread_atr_max=%.3f ml_edge_min=%.3f atr_ratio=[%.2f,%.2f] cooldown=%sm dry=%s',
            self.cfg.symbol,
            self.cfg.risk * 100,
            self.cfg.dd_soft,
            self.cfg.dd_hard,
            self.cfg.min_risk_factor,
            self.cfg.max_dd,
            self.cfg.spread_max,
            self.cfg.max_spread_atr_ratio,
            self.cfg.min_ml_edge,
            self.cfg.min_atr_ratio,
            self.cfg.max_atr_ratio,
            self.cfg.cooldown_minutes,
            self.dry,
        )
        retry_delay = max(5, min(30, int(self.cfg.poll)))
        try:
            while not self.stop:
                max_attempts = 3 if once else 0
                if not self._ensure_mt5(max_attempts=max_attempts, retry_delay=retry_delay):
                    if once:
                        raise RuntimeError('MT5 initialization failed after retries')
                    continue
                try:
                    self.cycle()
                except Exception as e:
                    self.log.exception('Cycle error, forcing MT5 reconnect: %s', e)
                    self._mail('[AGENTE][ALERTA] Error crítico en ciclo', f'Error: {e}')
                    self._save_state()
                    self._mt5_shutdown()
                    # Intentar recuperación inteligente antes de reconectar
                    if hasattr(self, 'try_recovery'):
                        try:
                            self.try_recovery()
                        except Exception as rec_e:
                            self.log.error('Recovery attempt failed: %s', rec_e)
                    if once:
                        raise
                if once:
                    break
                time.sleep(self.cfg.poll)
        finally:
            self._save_state(); self._mt5_shutdown(); self.log.info('Agent stopped')


def parse_args():
    ap = argparse.ArgumentParser(description='Expert TM_V75 Agent')
    ap.add_argument('--once', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--sanitize-only', action='store_true', help='Run data sanitation/report tasks and exit')
    ap.add_argument('--poll', type=int, default=20)
    ap.add_argument('--spread-max', type=float, default=None)
    ap.add_argument('--state-file', type=str, default='descarga_datos/logs/expert_tm_v75_state.json')
    return ap.parse_args()


def main() -> int:
    a = parse_args()
    base = Path(__file__).resolve().parents[2]
    load_env(base)
    cfg = Cfg()
    cfg.symbol = os.getenv('AGENT_SYMBOL', cfg.symbol)
    cfg.risk = float(os.getenv('AGENT_RISK_PER_TRADE', str(cfg.risk)))
    cfg.max_dd = float(os.getenv('AGENT_MAX_DD_PCT', str(cfg.max_dd)))
    cfg.spread_max = float(os.getenv('AGENT_SPREAD_MAX', str(cfg.spread_max)))
    cfg.sl_atr = float(os.getenv('AGENT_SL_ATR', str(cfg.sl_atr)))
    cfg.tp_atr = float(os.getenv('AGENT_TP_ATR', str(cfg.tp_atr)))
    cfg.be_r = float(os.getenv('AGENT_BE_R', str(cfg.be_r)))
    cfg.tr_atr = float(os.getenv('AGENT_TR_ATR', str(cfg.tr_atr)))
    cfg.conf_align = int(os.getenv('AGENT_CONF_ALIGN', str(cfg.conf_align)))
    cfg.conf_counter = int(os.getenv('AGENT_CONF_COUNTER', str(cfg.conf_counter)))
    cfg.dd_soft = float(os.getenv('AGENT_DD_SOFT_PCT', str(cfg.dd_soft)))
    cfg.dd_hard = float(os.getenv('AGENT_DD_HARD_PCT', str(cfg.dd_hard)))
    cfg.min_risk_factor = float(os.getenv('AGENT_MIN_RISK_FACTOR', str(cfg.min_risk_factor)))
    cfg.min_rr = float(os.getenv('AGENT_MIN_RR', str(cfg.min_rr)))
    cfg.min_ml_edge = float(os.getenv('AGENT_MIN_ML_EDGE', str(cfg.min_ml_edge)))
    cfg.min_atr_ratio = float(os.getenv('AGENT_MIN_ATR_RATIO', str(cfg.min_atr_ratio)))
    cfg.max_atr_ratio = float(os.getenv('AGENT_MAX_ATR_RATIO', str(cfg.max_atr_ratio)))
    cfg.max_spread_atr_ratio = float(os.getenv('AGENT_MAX_SPREAD_ATR_RATIO', str(cfg.max_spread_atr_ratio)))
    cfg.min_trend_votes = int(os.getenv('AGENT_MIN_TREND_VOTES', str(cfg.min_trend_votes)))
    cfg.ha_impulse_mult = float(os.getenv('AGENT_HA_IMPULSE_MULT', str(cfg.ha_impulse_mult)))
    cfg.min_ema_gap = float(os.getenv('AGENT_MIN_EMA_GAP', str(cfg.min_ema_gap)))
    cfg.max_bars_since_ha_flip = int(os.getenv('AGENT_MAX_BARS_SINCE_HA_FLIP', str(cfg.max_bars_since_ha_flip)))
    cfg.min_range20_atr = float(os.getenv('AGENT_MIN_RANGE20_ATR', str(cfg.min_range20_atr)))
    cfg.rsi_sideways_band = float(os.getenv('AGENT_RSI_SIDEWAYS_BAND', str(cfg.rsi_sideways_band)))
    cfg.require_h4_alignment = os.getenv(
        'AGENT_REQUIRE_H4_ALIGNMENT',
        '1' if cfg.require_h4_alignment else '0',
    ).strip().lower() not in ('0', 'false', 'no')
    cfg.require_m15_ema200_alignment = os.getenv(
        'AGENT_REQUIRE_M15_EMA200_ALIGNMENT',
        '1' if cfg.require_m15_ema200_alignment else '0',
    ).strip().lower() not in ('0', 'false', 'no')
    cfg.max_rsi_buy = float(os.getenv('AGENT_MAX_RSI_BUY', str(cfg.max_rsi_buy)))
    cfg.min_rsi_sell = float(os.getenv('AGENT_MIN_RSI_SELL', str(cfg.min_rsi_sell)))
    cfg.min_ml_quality = float(os.getenv('AGENT_MIN_ML_QUALITY', str(cfg.min_ml_quality)))
    cfg.ml_score_weight = float(os.getenv('AGENT_ML_SCORE_WEIGHT', str(cfg.ml_score_weight)))
    cfg.min_ml_prob_align = float(os.getenv('AGENT_MIN_ML_PROB_ALIGN', str(cfg.min_ml_prob_align)))
    cfg.min_ml_prob_counter = float(os.getenv('AGENT_MIN_ML_PROB_COUNTER', str(cfg.min_ml_prob_counter)))
    cfg.ml_unqualified_conf_penalty = int(os.getenv('AGENT_ML_UNQUALIFIED_CONF_PENALTY', str(cfg.ml_unqualified_conf_penalty)))
    cfg.require_ml_for_entry = os.getenv(
        'AGENT_REQUIRE_ML_FOR_ENTRY',
        '1' if cfg.require_ml_for_entry else '0',
    ).strip().lower() not in ('0', 'false', 'no')
    cfg.loss_streak_pause = int(os.getenv('AGENT_LOSS_STREAK_PAUSE', str(cfg.loss_streak_pause)))
    cfg.cooldown_minutes = int(os.getenv('AGENT_COOLDOWN_MINUTES', str(cfg.cooldown_minutes)))
    cfg.trail_usd_trigger = float(os.getenv('AGENT_TRAIL_USD_TRIGGER', str(cfg.trail_usd_trigger)))
    cfg.trail_usd_step = float(os.getenv('AGENT_TRAIL_USD_STEP', str(cfg.trail_usd_step)))
    cfg.pattern_min_samples = int(os.getenv('AGENT_PATTERN_MIN_SAMPLES', str(cfg.pattern_min_samples)))
    cfg.decision_audit_enabled = os.getenv(
        'AGENT_DECISION_AUDIT_ENABLED',
        '1' if cfg.decision_audit_enabled else '0',
    ).strip().lower() not in ('0', 'false', 'no')
    cfg.decision_audit_retention_days = int(
        os.getenv('AGENT_DECISION_AUDIT_RETENTION_DAYS', str(cfg.decision_audit_retention_days))
    )
    cfg.allowed_hours_utc = os.getenv('AGENT_ALLOWED_HOURS_UTC', str(cfg.allowed_hours_utc))
    cfg.poll = int(a.poll)
    if a.spread_max is not None:
        cfg.spread_max = float(a.spread_max)
    cfg.mail_to = os.getenv('ALERT_EMAIL_TO', cfg.mail_to)
    st = base / a.state_file
    agent = Agent(base=base, cfg=cfg, state_path=st, dry=a.dry_run)
    if a.sanitize_only:
        try:
            agent._sanitize_closed_trades_history()
            agent._refresh_pattern_report()
            agent._decision_daily_report()
            agent.log.info('Sanitation-only run completed')
            return 0
        except Exception as e:
            agent.log.exception('Sanitation-only failed: %s', e)
            return 1
    try:
        agent.run(once=a.once)
        return 0
    except Exception as e:
        agent.log.exception('Fatal error: %s', e)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

