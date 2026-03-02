# Skill: algo-trading

## Descripción

Experto en trading algorítmico con enfoque en:
- Estrategias basadas en Heikin Ashi + ML
- Gestión de riesgo cuantitativa
- Integración de modelos ML en bots en vivo
- Backtesting, walk-forward y criterios de aprobación

---

## Cuándo aplicar

- El usuario pregunta cómo evaluar una estrategia (backtest, métricas, aprobación)
- El usuario pregunta sobre cálculo de lotes, SL/TP, drawdown o trailing
- El usuario quiere integrar un modelo ML (RF, SGD, GBT, MLP) en un bot
- El usuario necesita diseñar la arquitectura de un bot en vivo
- El usuario necesita criterios para decidir si una estrategia es rentable
- El usuario quiere fusionar módulos de varias estrategias en una sola

---

## Principios clave

### 1. Señal de entrada (HA-based)
- **Heikin Ashi** suaviza el ruido; la señal sólida requiere:
  - Cuerpo HA > umbral (ej. 0.4× ATR)
  - Sin sombra contraria (o sombra < 15% del cuerpo)
  - Confirmación con EMAs (rápida cruza lenta en dirección de HA)
- Filtros adicionales: ADX > 20 (tendencia), RSI 40–60 zona neutra excluida, VWAP (solo en forex no aplica directamente)

### 2. Gestión de riesgo avanzada

#### Cálculo de lotes por riesgo %
```
pip_value = tick_value * (pip_size / tick_size)
lots = (balance * risk_pct) / (sl_pips * pip_value)
lots = round(max(min_lot, min(max_lot, lots)) / lot_step) * lot_step
```

#### Drawdown diario (soft/hard stop)
```
soft_dd = equity_start_of_day * 0.03   # aviso, reducir tamaño
hard_dd = equity_start_of_day * 0.05   # stop total del día
```

#### Trailing stop ATR-based
```
atr = ATR(period=14)
trail_distance = atr * 1.5
if long:
    stop_new = current_price - trail_distance
    if stop_new > current_sl: actualizar SL
```

#### Break-even automático
```
if profit_pips >= be_trigger_pips:
    sl_nuevo = entry_price + spread + be_buffer_pips
```

#### Cooldown entre operaciones
```
if (now - last_close_time).seconds < cooldown_seconds:
    skip_signal()
```

#### Correlación y sobreexposición
- No abrir posición si ya hay N posiciones en activos correlacionados (r > 0.7)
- Límite de exposición total: `sum(lots_all) <= max_total_lots`

---

### 3. Integración ML en trading

#### Modelos recomendados
| Modelo | Uso | Ventaja |
|---|---|---|
| `RandomForestClassifier` | Batch, señal de dirección | Robusto, feature importance |
| `SGDClassifier` | Online learning incremental | Adaptable a mercado cambiante |
| `GradientBoostingClassifier` | Batch de alta precisión | Mejor AUC en muchos casos |
| `MLPClassifier` | Patrones no lineales | Captura relaciones complejas |

#### Online vs Batch
- **Batch**: entrena con ventana fija (ej. 6 meses), re-entrena mensual
- **Online (partial_fit)**: actualiza con cada nuevo dato; ideal para activos volátiles sintéticos (Volatility 75)
- Regla: si el mercado cambia régimen frecuentemente → online; si es estable → batch

#### Feature engineering para HA
```python
features = [
    ha_body_size,          # abs(ha_close - ha_open)
    ha_upper_shadow,       # ha_high - max(ha_open, ha_close)
    ha_lower_shadow,       # min(ha_open, ha_close) - ha_low
    ema_fast - ema_slow,   # momentum
    atr_normalized,        # atr / close
    rsi,
    body_ratio,            # body / (high - low)
    consecutive_same_color # racha de misma dirección
]
```

#### Validación del modelo
- **Accuracy**: mínimo 52% (mercado es ~50% ruido)
- **AUC-ROC**: > 0.55 para ser útil
- **Walk-forward**: entrenar en T1→T2, validar en T2→T3, repetir sin lookahead
- **Prevenir overfitting**:
  - No usar parámetros ajustados en el mismo período de test
  - Mínimo 200 trades en entrenamiento
  - Regularización: `max_depth`, `C`, `min_samples_leaf`

---

### 4. Arquitectura de un bot de trading

```
┌─────────────────────────────────────────────────────┐
│                   LOOP PRINCIPAL                    │
│  poll(30s) → conectar MT5 → obtener precio/candles  │
│  → generar señal → filtrar riesgo → ejecutar orden  │
│  → gestionar trailing/BE → auditar → esperar        │
└─────────────────────────────────────────────────────┘
```

#### Módulos
1. **Señal**: calcula HA, EMAs, ML score → retorna `(BUY|SELL|NONE, confianza)`
2. **Riesgo**: calcula lots, valida DD diario, cooldown, correlación
3. **Ejecución**: envía `order_send`, maneja errores, retry con backoff
4. **Trailing/BE**: corre en cada tick/poll sobre posiciones abiertas
5. **Auditoría**: registra cada decisión en JSON-lines con timestamp UTC

#### Persistencia de estado (JSON)
```json
{
  "last_signal": "BUY",
  "last_signal_time": "2026-03-01T12:00:00Z",
  "daily_pnl": -12.5,
  "daily_reset_equity": 10000.0,
  "consecutive_losses": 2,
  "hard_stop_triggered": false
}
```

#### Logging estructurado
```python
logger.info(json.dumps({
    "ts": datetime.utcnow().isoformat(),
    "event": "ORDER_SENT",
    "symbol": symbol,
    "type": "BUY",
    "lots": 0.2,
    "sl": 1234.5,
    "tp": 1238.5
}))
```

---

### 5. Criterios de rentabilidad

| Métrica | Mínimo viable | Objetivo |
|---|---|---|
| Profit Factor | > 1.5 | > 2.0 |
| Win Rate (RR=1) | > 50% | > 55% |
| Win Rate (RR=2) | > 35% | > 42% |
| Win Rate (RR=3) | > 26% | > 33% |
| Max Drawdown | < 10% | < 5% |
| Sharpe Ratio | > 1.0 | > 1.5 |
| Meses positivos | > 60% | > 70% |
| Trades mínimos (test) | ≥ 30 | ≥ 100 |

**Fórmula de win rate mínimo dado RR:**
$$WR_{min} = \frac{1}{1 + RR}$$

**Profit Factor:**
$$PF = \frac{\sum ganancias}{\sum pérdidas}$$

**Sharpe simplificado:**
$$Sharpe = \frac{E[R] - R_f}{\sigma_R} \approx \frac{mean\_return\_diario}{std\_return\_diario} \times \sqrt{252}$$

---

### 6. Síntesis de múltiples estrategias

#### Qué extraer de cada estrategia
1. **Señal**: elegir el módulo con mejor precision y recall — no el que tiene más features
2. **Filtros**: solo los que demuestren mejora estadística (A/B en backtest)
3. **Riesgo**: tomar el más conservador entre las estrategias
4. **Ejecución**: el que tenga mejor manejo de errores y reconnect
5. **Trailing**: el que preserve más ganancia sin cerrar prematuro

#### Qué descartar
- Indicadores redundantes (dos EMAs haciendo lo mismo)
- Features ML con importancia < 2%
- Filtros que reducen trades pero no mejoran PF
- Lógica "spaghetti" sin prueba estadística

#### Orden de integración
```
1. Señal base (HA + EMAs)
   ↓
2. Filtro de tendencia (ADX, slope)
   ↓
3. Score ML (confianza ≥ umbral)
   ↓
4. Validación de riesgo (DD diario, cooldown, correlación)
   ↓
5. Cálculo de lotes y envío de orden
   ↓
6. Trailing ATR + Break-even
   ↓
7. Log de auditoría
```

---

## Checklist de evaluación de estrategia

```
SEÑAL
[ ] ¿La señal tiene lógica clara y reproducible?
[ ] ¿Se probó en datos out-of-sample (walk-forward)?
[ ] ¿El número de trades es suficiente (≥30 en test)?

MÉTRICAS
[ ] Profit Factor > 1.5
[ ] Win Rate consistente con el RR objetivo
[ ] Max Drawdown < 10%
[ ] Sharpe > 1.0
[ ] ≥60% meses positivos

RIESGO
[ ] ¿Tiene SL definido antes de entrar?
[ ] ¿Los lotes se calculan por % de balance?
[ ] ¿Hay stop diario implementado?
[ ] ¿Se controla la sobreexposición?

ML (si aplica)
[ ] ¿Se validó con walk-forward?
[ ] ¿AUC > 0.55 en out-of-sample?
[ ] ¿Se previene lookahead bias?

LIVE
[ ] ¿Hay sistema de reconnect?
[ ] ¿Hay persistencia de estado entre reinicios?
[ ] ¿Hay log de auditoría completo?
[ ] ¿Se probó en demo antes de real?
```

---

## Plantilla de arquitectura

```python
class TradingBot:
    def __init__(self, symbol, config):
        self.symbol = symbol
        self.config = config
        self.state = self._load_state()
        self.signal_module = SignalModule(config)
        self.risk_module = RiskModule(config)
        self.execution = ExecutionModule(config)
        self.trailing = TrailingModule(config)
        self.audit = AuditLogger(config)

    def run(self):
        while True:
            try:
                self._reconnect_if_needed()
                self._reset_daily_if_new_day()
                if self.state["hard_stop_triggered"]:
                    time.sleep(60); continue

                signal, confidence = self.signal_module.get_signal()
                
                if signal != "NONE":
                    lots, sl, tp = self.risk_module.calculate(signal)
                    if lots > 0:
                        result = self.execution.send_order(signal, lots, sl, tp)
                        self.audit.log("ORDER", result)

                self.trailing.manage_positions()
                self._save_state()
                time.sleep(self.config["poll_seconds"])

            except Exception as e:
                self.audit.log("ERROR", str(e))
                time.sleep(30)
```

---

## Fórmulas críticas

```
# Lotes por riesgo
lots = (balance * risk_pct) / (sl_pips * pip_value)

# Win rate mínimo dado RR
wr_min = 1 / (1 + RR)

# Profit factor
PF = sum(wins) / sum(losses)

# Drawdown máximo
max_dd = (peak_equity - valley_equity) / peak_equity

# ATR normalizado
atr_pct = ATR(14) / close_price

# Break-even trigger
be_pips_needed = spread_pips + commission_pips + buffer_pips

# Posición size en sintéticos (Volatility 75)
pip_val = tick_value * (0.01 / tick_size)
lots = (balance * 0.005) / (sl_pips * pip_val)
```
