# Expert TM_V75 Agent — v3.5 Volatility Improved

Bot de trading algorítmico para **TM_VOLATILITY_75** (índice sintético Deriv/ThinkMarkets)
con estrategia Heiken-Ashi multi-timeframe y gestión de riesgo dinámica.

## Arquitectura

```
descarga_datos/scripts/expert_tm_v75_agent.py   ← Agente principal v3.5
monitor_maestro.py                               ← Bot paralelo v2 (MAGIC=202600002)
CREDENCIALES_DEMO.local.env                      ← Config local (NO commitear)
descarga_datos/logs/expert_tm_v75_agent.log      ← Log de producción
descarga_datos/logs/expert_tm_v75_state.json     ← Estado persistente
```

## Estrategia v3.5

### Scoring Heiken-Ashi multi-TF

| Timeframe | Señal | Puntos |
|-----------|-------|--------|
| M15 HA | bull run ≥2 velas | +15 |
| M15 | patrón bull_engulf/break_up | +20 |
| M15 RSI | 45–72 zona | +10 |
| H1 HA | bull/bear | ±15 |
| **H4 HA** | **bull/bear** (filtro general) | **±20** |
| D1 HA | bull/bear (contexto) | +5 |

**Umbral para entrar**: `conf ≥ 48` (aligned con H4 HA) ó `conf ≥ 35` (counter-trend)

### Puertas de entrada (gates)

| Gate | Condición de bloqueo |
|------|----------------------|
| `ha_dir` | M15 HA color ≠ dirección señal |
| `ha_stale` | Último flip > 12 barras |
| `conf` | Score < umbral |
| `spread_atr` | Spread > 18% ATR |
| `atr_regime` | ATR fuera de [0.65×, 2.40×] mediana |
| `trend_votes` | Menos de 2/4 TFs alineados |
| `rsi_extreme` | RSI SELL < 8 (sobrevendido extremo) |
| `sideways` | Rango20 < 2.5×ATR + RSI neutral |
| `cooldown` | < 180 min desde última operación |

### Gestión de riesgo

- **Riesgo/trade**: 0.5% equity
- **SL**: 1.8 × ATR(M15)
- **TP**: 2.2 × ATR(M15) → RR mínimo ≈ 1.22
- **Breakeven**: activado en 0.5R
- **Trailing**: $8 step desde +$8 de ganancia
- **Max DD**: 15% → halt automático

## Instalación y ejecución

### Requisitos
```
Python 3.11 (venv en TRADER-HEIKEN-ML-VERSION-5.0/venv311/)
MetaTrader5 Python API
scikit-learn, numpy, python-dotenv
```

### Arrancar el agente
```powershell
cd "d:\javie\bot nueva estarategia"
Start-Process -FilePath "TRADER-HEIKEN-ML-VERSION-5.0\venv311\Scripts\python.exe" `
  -ArgumentList "-X utf8 descarga_datos/scripts/expert_tm_v75_agent.py --poll 20" `
  -RedirectStandardOutput "descarga_datos\logs\expert_tm_v75_stdout.log" `
  -RedirectStandardError "descarga_datos\logs\expert_tm_v75_err.log" `
  -WindowStyle Hidden
```

### Monitorear
```powershell
# Log en tiempo real
Get-Content "descarga_datos\logs\expert_tm_v75_agent.log" -Wait -Tail 20

# Estado del proceso
Get-Process python* | Where-Object { ... -like "*expert_tm*" }
```

### Variables de entorno clave (CREDENCIALES_DEMO.local.env)

```env
# Conexión MT5
MT5_LOGIN=...
MT5_PASSWORD=...
MT5_SERVER=...

# Agente
AGENT_SYMBOL=TM_VOLATILITY_75
AGENT_MAGIC=750015
AGENT_CONF_ALIGN=48
AGENT_ML_UNQUALIFIED_CONF_PENALTY=0
AGENT_HA_IMPULSE_MULT=0.0
AGENT_MAX_BARS_SINCE_HA_FLIP=12
AGENT_MIN_RSI_SELL=8
AGENT_RISK_PER_TRADE=0.005
AGENT_MAX_DD_PCT=15
```

## Notas importantes

- ⚠️ `monitor_maestro.py` (MAGIC=202600002) corre en paralelo — **NO detener**
- ⚠️ El archivo `.local.env` contiene credenciales — **NO commitear**
- El ML (SGDClassifier) con `val_acc≈0.44` no califica → `ml_qualified=False` es normal
- TM_VOLATILITY_75 es índice sintético 24/7 → RSI permanece en zonas extremas por >100 barras

## Changelog

Ver [CHANGELOG.md](CHANGELOG.md)
