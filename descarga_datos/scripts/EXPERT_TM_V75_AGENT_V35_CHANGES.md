# Expert TM_V75 Agent v3.5 — Documentación Técnica de Cambios

**Rama**: `feat/volatility-v3.5`  
**Fecha**: 2026-03-02  
**Estado**: Producción — activo en cuenta ThinkMarkets Demo 174873

---

## 1. Problema Raíz Diagnosticado

El agente operó toda una noche sin ejecutar **ni una sola orden** (conf=27 constante).

### Causa 1 — Sistema de scoring con EMA trend (lag severo)

El agente usaba `d1s['trend']` (EMA 20/50) como filtro principal. En TM_VOLATILITY_75:
- La D1 EMA permanece "bullish" incluso cuando precio lleva 80+ velas bajando
- Resultado: al intentar SELL con D1 EMA bullish → penalización -20 en scoring
- `conf_align=65` nunca se alcanzaba con el scoring penalizado

### Causa 2 — Posición bloqueante de otro robot (magic=27893)

```python
# CÓDIGO ANTIGUO (buggy):
open_positions = mt5.positions_get(symbol=self.cfg.symbol) or []
if len(open_positions) >= 1:
    return False  # ← BLOQUEABA aunque era de otro bot
```

Había un robot externo con `magic=27893` posición de 100 lotes SELL.

### Causa 3 — Penalización ML injusta

El ML (`SGDClassifier val_acc≈0.44`) nunca alcanza `min_ml_quality=0.53` en TM_V75.
Con `ml_unqualified_conf_penalty=8` → umbral real = 65+8 = **73 inalcanzable**.

---

## 2. Cambios Implementados

### 2.1 `side_score()` — Heiken-Ashi en lugar de EMA trend

**Archivo**: `descarga_datos/scripts/expert_tm_v75_agent.py` (~línea 1158)

```python
# ANTES — usaba d1s['trend'] EMA (lag de días):
if d1s['trend'] == 'bullish': s -= 20  # penalización severa

# AHORA — usa colores HA (reactivo, sin lag):
if h1s['ha'] == 'bear': s += 15   # H1 HA bear confirma
if h4s['ha'] == 'bear': s += 20   # H4 HA bear = tendencia general PRINCIPAL
if h4s['ha'] == 'bull': s -= 10   # H4 contrario = penalización moderada
if d1s['ha'] == 'bear': s += 5    # D1 HA = contexto de menor peso
```

### 2.2 Filtro `aligned` — H4 Heiken-Ashi como tendencia general

**Archivo**: `descarga_datos/scripts/expert_tm_v75_agent.py` (~línea 1195)

```python
# ANTES:
aligned = (side == 'BUY' and d1s['trend'] == 'bullish') or (side == 'SELL' and d1s['trend'] == 'bearish')

# AHORA:
aligned = (side == 'BUY' and h4s['ha'] == 'bull') or (side == 'SELL' and h4s['ha'] == 'bear')
```

**Razón**: H4 HA cambia en 4-8 horas vs D1 EMA que tarda 1-3 días.
Para TM_V75 sintético 24/7 esto es crítico.

### 2.3 `trend_votes` — 4 TF todos en Heiken-Ashi

```python
# ANTES — mezcla EMA y HA:
trend_votes_sell = int((m15['ha']=='bear') + (h1s['trend']=='bearish') + (d1s['trend']=='bearish') + ...)

# AHORA — consistente, todos HA:
trend_votes_sell = int(
    (m15['ha'] == 'bear') +
    (h1s['ha'] == 'bear') +
    (h4s['ha'] == 'bear') +
    (d1s['ha'] == 'bear')
)
```

### 2.4 Magic filter — `cycle()` y `_order()`

**Archivo**: `descarga_datos/scripts/expert_tm_v75_agent.py`

```python
# EN cycle() ~línea 1571:
own_open = [p for p in open_positions if p.magic == self.cfg.magic]
if len(own_open) > 0:
    ...

# EN _order() ~línea 1397:
own_positions = [p for p in (mt5.positions_get(symbol=self.cfg.symbol) or [])
                 if p.magic == self.cfg.magic]
if len(own_positions) >= 1:
    self.log.info('Skip open: max 1 position (own magic)')
    return False
```

### 2.5 Tracking de tendencia con H4 HA en `state.daily`

```python
# EN cycle() ~línea 1553:
h4_ha_now = s['h4']['ha']   # 'bull' o 'bear'
if h4_ha_now != self.state.daily:
    old = self.state.daily
    self.state.daily = h4_ha_now
    self._save_state()
    self._mail(f'[AGENTE] Trend H4 Change {self.cfg.symbol}', f'{old} -> {h4_ha_now}')
```

---

## 3. Configuración .env Optimizada (CREDENCIALES_DEMO.local.env)

```env
# Scoring / entrada
AGENT_CONF_ALIGN=48                    # umbral alineado (sin penalidad ML = 48 real)
AGENT_CONF_COUNTER=35                  # umbral contra-tendencia
AGENT_ML_UNQUALIFIED_CONF_PENALTY=0   # ML no califica en TM_V75, no penalizar

# Heiken-Ashi gates
AGENT_HA_IMPULSE_MULT=0.0             # desactivado: ha_dir ya filtra dirección
AGENT_MAX_BARS_SINCE_HA_FLIP=12       # tendencias establecidas de hasta 12 barras M15

# RSI — TM_V75 sintético
AGENT_MIN_RSI_SELL=8                  # TM_V75 permanece RSI<25 por >100 barras

# Gestión de riesgo
AGENT_RISK_PER_TRADE=0.005            # 0.5% por operación
AGENT_MAX_DD_PCT=15                   # halt en 15% DD
AGENT_SL_ATR=1.8
AGENT_TP_ATR=2.2
AGENT_BE_R=0.5
AGENT_TRAIL_USD_TRIGGER=8
AGENT_TRAIL_USD_STEP=8

# Filtros adicionales desactivados
AGENT_REQUIRE_H4_ALIGNMENT=0          # H4 HA ya en scoring, no gate adicional
AGENT_REQUIRE_M15_EMA200_ALIGNMENT=0
AGENT_ALLOWED_HOURS_UTC=              # 24/7 (sintético no cierra)
AGENT_MIN_TREND_VOTES=2
AGENT_MIN_RANGE20_ATR=2.5
```

---

## 4. Resultado de Validación

Ciclo de producción final (2026-03-02 07:45 UTC):
```
conf=73 | gates=ha_impulse,ha_dir
trends m15/h1/h4/d1=bearish/neutral/bullish/bullish
```

Con config v3.5:
- `conf=73 > umbral=48` ✅ — el gate `conf` ya NO bloquea
- `ha_dir` bloquea porque M15 HA tiene vela verde (pullback momentáneo) ✅ correcto
- Bot espera la próxima vela roja M15 para ejecutar SELL

---

## 5. Cómo correr en producción

```powershell
# Desde la raíz del workspace
cd "d:\javie\bot nueva estarategia"

# 1. Arrancar agente (único proceso, venv311)
$p = Start-Process -PassThru `
  -FilePath "TRADER-HEIKEN-ML-VERSION-5.0\venv311\Scripts\python.exe" `
  -ArgumentList "-X utf8 descarga_datos/scripts/expert_tm_v75_agent.py --poll 20" `
  -RedirectStandardOutput "descarga_datos\logs\expert_tm_v75_stdout.log" `
  -RedirectStandardError "descarga_datos\logs\expert_tm_v75_err.log" `
  -WindowStyle Hidden
Write-Host "PID=$($p.Id)"

# 2. Monitor en vivo
Get-Content "descarga_datos\logs\expert_tm_v75_agent.log" -Wait -Tail 20

# 3. Parar limpiamente
Stop-Process -Id <PID> -Force
```

---

## 6. Tests relacionados

```
descarga_datos/scripts/backtest_expert_tm_v75_agent.py  — backtest completo
descarga_datos/scripts/walkforward_expert_tm_v75_agent.py — walk-forward
bots/tests/                                              — tests unitarios
```
