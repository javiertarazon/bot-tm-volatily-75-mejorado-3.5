# CHANGELOG — Expert TM_V75 Agent

---

## [3.5.0] - 2026-03-02 — Volatility Improved

### Resumen
Versión de producción con correcciones críticas de filtros, sistema de scoring por Heiken-Ashi
y filtro de tendencia general por H4 HA. Corrige el problema de "0 operaciones en toda la noche".

### Cambios críticos (bugs corregidos)

#### `_order()` y `cycle()` — Filtro por magic
- **Problema**: `positions_get()` devolvía posiciones de otros bots (magic=27893, 100 lotes)
  bloqueando todas las entradas del agente.
- **Fix**: Ambos métodos ahora filtran `p.magic == self.cfg.magic` antes de contar posiciones.

#### `side_score()` — Scoring por Heiken-Ashi en lugar de EMA trend
- **Problema**: EMA trend en H1/H4/D1 tiene lag severo → penalizaciones fantasma cuando
  el precio ya cambió pero la EMA no.
- **Fix BUY**: `h1['ha']=='bull' +15`, `h4['ha']=='bull' +20`, `h4['ha']=='bear' -10`, `d1['ha']=='bull' +5`
- **Fix SELL**: `h1['ha']=='bear' +15`, `h4['ha']=='bear' +20`, `h4['ha']=='bull' -10`, `d1['ha']=='bear' +5`

### Nuevas funcionalidades

#### Filtro de tendencia general por H4 Heiken-Ashi
- Variable `aligned` ahora usa `h4s['ha']` (bull/bear) en lugar de `d1s['trend']` (EMA)
- Beneficio: H4 HA reacciona en horas vs D1 EMA que tarda días

#### `trend_votes` con 4 TF Heiken-Ashi
- Nuevo: `votes = (m15_ha + h1_ha + h4_ha + d1_ha)` todos en colores HA
- Antes: mezcla de HA y EMA que daba lecturas inconsistentes

#### Tracking de H4 HA en `state.daily`
- `state.daily` ahora guarda el color H4 HA actual (antes guardaba trend D1 EMA)
- Notificación de cambio de tendencia más oportuna

### Configuración (.env) optimizada para TM_VOLATILITY_75

| Variable | Valor anterior | Valor v3.5 | Razón |
|---|---|---|---|
| `AGENT_CONF_ALIGN` | 65 | **48** | TM_V75 sintético, menos ruido de mercado |
| `AGENT_CONF_COUNTER` | 75 | **35** | Permitir counter-trend con alta volatilidad |
| `AGENT_ML_UNQUALIFIED_CONF_PENALTY` | 8 | **0** | ML nunca califica (acc≈0.44), penalidad injusta |
| `AGENT_HA_IMPULSE_MULT` | 1.35 | **0.0** | `ha_dir` gate ya controla la dirección |
| `AGENT_MAX_BARS_SINCE_HA_FLIP` | 3 | **12** | Tendencias establecidas válidas |
| `AGENT_MIN_RSI_SELL` | 25 | **8** | TM_V75 permanece en RSI<25 muchas barras |
| `AGENT_REQUIRE_H4_ALIGNMENT` | 1 | **0** | H4 HA ya integrado en scoring |

### Diagnóstico del problema raíz (0 trades en toda la noche)

1. `conf=27` constante — D1 EMA bullish mientras precio caía → penalización -20 en SELL
2. Posición externa (magic=27893, 100 lotes SELL) bloqueaba `len(positions_get()) >= 1`
3. Umbral efectivo = `conf_align(65) + ml_penalty(8) = 73`, conf nunca llegaba a 73

### Señal esperada después de la corrección
```
conf=73 | gates= (ninguno) | SELL OPEN | side=SELL | H4_HA=bear | M15_HA=bear
```

---

## [3.0.0] - 2026-03-01

- Versión base con ML (SGDClassifier), gestión de riesgo dinámica, trailing stop ATR
- Multi-timeframe: M15 + H1 + H4 + D1
- Heiken-Ashi + RSI + ADX + EMA 20/50/200

---

## [2.0.0] — monitor_maestro.py (MAGIC=202600002)

- Bot independiente con lógica simplificada, meta $100/día
- SL mínimo 80 pips, trailing 0.7×ATR desde BE+50 pips
- **No modificar** — corre en paralelo con el agente v3.5

---
