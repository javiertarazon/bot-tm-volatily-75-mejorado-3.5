# INFORME DE ANÁLISIS — TRADER-HEIKEN-ML-VERSION-5.0
**Generado por**: openclaw-local-agent  
**Fecha**: 2026-02-19  
**Ruta del proyecto**: `D:\javie\bot nueva estaregia\TRADER-HEIKEN-ML-VERSION-5.0`

---

## 1. DESCRIPCIÓN GENERAL

Bot de trading automatizado que combina **velas Heikin Ashi** con **Machine Learning (Random Forest)** para generar señales de alta precisión. Opera en modo live 24/7 sobre MetaTrader 5 (Deriv) y soporte adicional para exchanges crypto vía CCXT.

| Campo | Valor |
|-------|-------|
| Versión activa | 5.0 (rama `4.11`) |
| Plataforma principal | MetaTrader 5 (Deriv) |
| Plataforma crypto | CCXT (Kraken, Binance) |
| Estado | ✅ Live operativo 24/7 |
| Dashboard | `http://localhost:8520` |
| Ciclo de ejecución | Cada 5 segundos |

---

## 2. ESTRUCTURA DEL PROYECTO

```
bot nueva estaregia/
├── TRADER-HEIKEN-ML-VERSION-5.0/          ← Proyecto principal (git repo)
│   ├── SNIPER_ML_STRATEGY/                ← Módulo ML Sniper
│   │   ├── sniper_bot.py                  ← Bot principal (entry point)
│   │   ├── strategy_sniper.py             ← Heikin Ashi + features
│   │   ├── strategy_live_sniper.py        ← Versión live
│   │   ├── ml_pipeline.py                 ← Reentrenamiento del modelo
│   │   ├── backtest_engine.py             ← Motor de backtesting
│   │   ├── config.py                      ← Activos + parámetros de riesgo
│   │   └── tests/                         ← Tests unitarios (4 archivos)
│   └── descarga_datos/                    ← Sistema modular principal
│       ├── core/                          ← Orquestadores live
│       │   ├── live_trading_orchestrator.py   (MT5, 1203 líneas)
│       │   ├── ccxt_live_trading_orchestrator.py
│       │   ├── tick_live_trading_orchestrator.py
│       │   ├── mt5_live_data.py
│       │   ├── mt5_order_executor.py
│       │   └── ccxt_order_executor.py
│       ├── risk_management/               ← Gestión de riesgo avanzada
│       │   ├── risk_management.py         (686 líneas)
│       │   ├── advanced_risk_manager.py
│       │   ├── trailing_stop_manager.py
│       │   └── scaled_take_profit.py
│       ├── indicators/                    ← Indicadores técnicos
│       │   ├── technical_indicators.py
│       │   └── candlestick_patterns.py
│       ├── models/                        ← Gestión de modelos ML
│       │   └── model_manager.py
│       ├── backtesting/                   ← Motor de backtesting avanzado
│       │   ├── backtester.py
│       │   ├── advanced_backtest.py
│       │   └── backtesting_orchestrator.py
│       ├── optimizacion/                  ← Optimización y entrenamiento
│       │   ├── ml_trainer.py
│       │   └── strategy_optimizer.py
│       ├── config/                        ← Configuración centralizada
│       │   ├── config.py
│       │   └── config_loader.py
│       └── mt5/                           ← Conexión MT5
│           ├── mt5_connection.py
│           ├── mt5_live_trader.py
│           └── mt5_data_downloader.py
├── estaregia/TRADER-HEIKEN-ML-VERSION-5.0 ← Copia/referencia del proyecto
├── nueva/                                 ← Entorno virtual Python (venv)
└── .codex-agent/                          ← Control de tareas (openclaw)
```

---

## 3. ARQUITECTURA Y FLUJO DE OPERACIÓN

### 3.1 Flujo de señal (ciclo de 5 segundos)

```
MT5 / CCXT (datos en tiempo real)
        ↓
Heikin Ashi Transformation  [strategy_sniper.py]
  → HA_Close = (O+H+L+C)/4
  → HA_Open = (prev_HA_Open + prev_HA_Close)/2
  → HA_Color: 1=alcista, -1=bajista
  → HA_Size = |HA_Close - HA_Open|
        ↓
Feature Engineering
  → Retorno = close.pct_change()
  → Hora del día
  → Feature_Extra = volumen relativo (si usa_volumen) o rango relativo
        ↓
Random Forest Classifier  [sklearn]
  → Input: [HA_Size, Retorno, Hora, Feature_Extra]
  → Output: confianza (0.0 – 1.0)
        ↓
Filtro de entrada (should_trigger)
  → confianza >= UMBRAL_ML (68%)
  → HA_Size > media_20_barras * 1.5  ← Vela grande = señal fuerte
        ↓
Gestión de riesgo
  → Tamaño de lote = (balance * 0.5%) / (SL_pips * tick_value)
  → Límite diario: máximo 2% de pérdida del balance
  → Kelly Criterion + VaR 95% + trailing stop
        ↓
Ejecución de orden en MT5
  → Market order BUY/SELL
  → TP y SL automáticos por activo
  → Position tracking en tiempo real
        ↓
Reentrenamiento continuo  [ml_pipeline.py]
  → Lee operaciones históricas del CSV
  → Reentrena con los últimos errores
  → Guarda modelo actualizado vía ModelManager
```

### 3.2 Cadena de componentes activos

```
sniper_bot.py (UniversalSniper)
    └── strategy_sniper.py   → heikin_ashi(), build_features(), should_trigger()
    └── ml_pipeline.py       → reentrenar_modelo_con_errores()
    └── config.py            → ASSETS, RIESGO_DIARIO_MAX, RIESGO_POR_OP, UMBRAL_ML
    └── MT5 API              → copy_rates_from_pos(), order_send()

live_trading_orchestrator.py (LiveTradingOrchestrator)
    └── mt5_live_data.py         → proveedor de datos en tiempo real
    └── mt5_order_executor.py    → envío y gestión de órdenes
    └── risk_management.py       → apply_risk_management()
    └── indexed_position_monitor → v4.11: 6.25x speedup en monitoreo posiciones
```

---

## 4. ACTIVOS CONFIGURADOS

| Símbolo | Tipo | TP (pips) | SL (pips) | Spread máx | Magic |
|---------|------|-----------|-----------|------------|-------|
| EURUSD | Forex | 3.0 | 5.0 | 0.5 | 1001 |
| NAS100 | Índice | 10.0 | 15.0 | 1.5 | 1002 |
| XAUUSD | Commodity | 0.5 | 1.0 | 0.3 | 1004 |
| BTCUSD | Crypto | 50.0 | 100.0 | 10.0 | 1003 |
| Volatility 100 Index | Sintético (Deriv) | 5.0 | 10.0 | 2.0 | 1005 |

---

## 5. PARÁMETROS DE RIESGO

| Parámetro | Valor | Descripción |
|-----------|-------|-------------|
| `RIESGO_DIARIO_MAX` | 2% | Pérdida máxima diaria antes de detener el bot |
| `RIESGO_POR_OP` | 0.5% | Riesgo por operación sobre el balance |
| `UMBRAL_ML` | 68% | Confianza mínima del Random Forest para ejecutar |
| Risk/Reward teórico | 1:2.5 | Configuración TP/SL general |

### Gestión de riesgo avanzada (risk_management.py, 686 líneas)
- **Kelly Criterion**: dimensionamiento óptimo de posición
- **Value at Risk (VaR 95%)**: estimación de pérdida máxima estadística
- **Sharpe Ratio**: tracking de rendimiento ajustado al riesgo
- **Trailing Stop Manager**: stop dinámico que sigue el precio
- **Scaled Take Profit**: toma de ganancias escalonada en múltiples niveles
- **Drawdown monitoring**: control en tiempo real del drawdown

---

## 6. RESULTADOS DE BACKTESTING

### Backtest principal (README v4.9)
| Métrica | Valor |
|---------|-------|
| Total operaciones | 7,896 trades |
| Win Rate | **79.9%** ✅ |
| P&L Total | **$5,272.97** |
| Retorno | **627%** |
| Risk/Reward | 1:2.50 |
| Errores detectados | 0 |

### Backtest verificado (24 octubre 2025, BTC/USDT)
| Métrica | Valor |
|---------|-------|
| Total operaciones | 1,593 trades |
| Win Rate | **76.6%** ✅ |
| P&L Total | **$2,879.75** |
| Velas analizadas | 27,317 |
| Período | 2025-01-01 a 2025-10-16 |
| Duración del backtest | 47.55 segundos |

---

## 7. TECNOLOGÍA Y DEPENDENCIAS

### Stack tecnológico
| Componente | Tecnología |
|------------|------------|
| Lenguaje | Python 3.x |
| ML Model | `sklearn.RandomForestClassifier` (100 estimadores, max_depth=5) |
| Estrategia base | Heikin Ashi + filtro de tamaño de vela |
| Broker MT5 | Deriv (sintéticos) / cualquier broker MT5 |
| Crypto exchange | CCXT (multi-exchange: Kraken, Binance) |
| Dashboard | Servidor HTTP local, puerto 8520 |
| BD | SQLite (datos históricos + operaciones) |
| Entorno virtual | `nueva/` (venv Python, Windows) |

### Módulos Python clave
```
MetaTrader5, ccxt, pandas, numpy, sklearn
sqlite3, threading, queue, dataclasses
```

---

## 8. MÓDULOS DE SOPORTE

| Módulo | Función |
|--------|---------|
| `core/downloader.py` | Descarga datos históricos genérica |
| `core/mt5_downloader.py` | Descarga específica MT5 |
| `core/base_data_handler.py` | Handler base para todos los proveedores |
| `core/cache_manager.py` | Caché de datos para reducir peticiones |
| `core/orchestrator_alert_integration.py` | Integración de alertas en orquestador |
| `indicators/technical_indicators.py` | RSI, MACD, Bollinger, etc. |
| `indicators/candlestick_patterns.py` | Patrones de velas japonesas |
| `models/model_manager.py` | Guardar, cargar y versionar modelos ML |
| `optimizacion/ml_trainer.py` | Entrenamiento de modelos |
| `optimizacion/strategy_optimizer.py` | Optimización de parámetros |
| `debug_signals.py` | Diagnóstico de señales generadas |
| `check_sqlite.py` / `check_tables.py` | Diagnóstico de BD |

---

## 9. TESTS

El proyecto incluye 4 tests unitarios en `SNIPER_ML_STRATEGY/tests/`:
- `test_backtest_engine.py`
- `test_ml_pipeline.py`
- `test_strategy_live_sniper.py`
- `test_strategy_sniper.py`

Configuración: `.pytest_cache/` presente — pytest está configurado.

---

## 10. OBSERVACIONES Y PUNTOS DE MEJORA

### Puntos fuertes
1. Arquitectura modular bien separada (datos, estrategia, riesgo, ejecución)
2. Gestión de riesgo avanzada (Kelly, VaR, trailing stop, TP escalonado)
3. Reentrenamiento continuo del modelo con operaciones reales
4. Soporte multi-activo y multi-plataforma (MT5 + CCXT)
5. Tests unitarios presentes
6. Dashboard de monitoreo operativo

### Puntos a revisar
1. **Modelo inicial aleatorio** — `inicializar_modelo_dummy()` entrena el RF con datos random antes de tener operaciones reales; las primeras señales del bot en un despliegue nuevo son de baja calidad hasta que se acumulen operaciones reales
2. **Features limitadas** — Solo 4 features (HA_Size, Retorno, Hora, Feature_Extra); añadir RSI, MACD o Bollinger como features mejoraría la precisión
3. **Umbral ML fijo** — `UMBRAL_ML=0.68` es estático; un umbral adaptativo por activo o por volatilidad de mercado sería más robusto
4. **Carpeta duplicada** — `estaregia/TRADER-HEIKEN-ML-VERSION-5.0` parece ser una copia del proyecto; verificar si está sincronizada o es legacy
5. **Entorno virtual Windows** — `nueva/` es un venv Windows; en WSL/Linux puede haber incompatibilidades con la ruta al Python correcto

---

## 11. CÓMO EJECUTAR

```bash
# 1. Activar entorno virtual (Windows)
nueva\Scripts\activate

# 2. Iniciar el bot Sniper (MT5 debe estar abierto con AutoTrading activado)
cd TRADER-HEIKEN-ML-VERSION-5.0/SNIPER_ML_STRATEGY
python sniper_bot.py

# 3. Iniciar orquestador completo (sistema modular)
cd TRADER-HEIKEN-ML-VERSION-5.0/descarga_datos
python main.py

# 4. Ejecutar backtest
python run_backtest.py

# 5. Dashboard en http://localhost:8520
```

---

*Informe generado automáticamente por **openclaw-local-agent** el 2026-02-19.*  
*Archivos analizados: 60+ archivos Python, documentación técnica y métricas de backtesting.*

---

## 12. PLAN DE OPTIMIZACION PARA RENTABILIDAD (2026-02-28)

### 12.1 Diagnostico actual (base real)
- `expert_tm_v75_agent`: no rentable en validacion y test OOS recientes.
- `SNIPER_ML_STRATEGY` (`NAS100`, no-overlap):
  - validacion: PF < 1, PnL negativo
  - test: PF < 1, PnL negativo
- Contaminacion de aprendizaje detectada por historicos con `side=UNKNOWN` y metadatos incompletos.

### 12.2 Objetivo de aceptacion (go/no-go)
- Go live solo si se cumple en OOS:
  - `profit_factor >= 1.20`
  - `return_pct > 0`
  - `max_drawdown <= 12%`
  - estabilidad en al menos 3 ventanas walk-forward consecutivas.

### 12.3 Backlog de tareas priorizadas

1. Tarea P0 - Integridad de datos y etiquetas
- Limpiar historicos de trades (`UNKNOWN`, duplicados, metadatos faltantes).
- Forzar snapshot completo de contexto al abrir y cerrar trade.
- Criterio: 100% de trades nuevos con `side`, `m15_ha`, `h4_trend`, `ml_probs`, `gates`.

2. Tarea P0 - Auditoria de decisiones (explicabilidad)
- Guardar para cada vela: score BUY/SELL, gates activados, umbral de confianza usado.
- Exportar reporte diario de "por que entro / por que no entro".
- Criterio: trazabilidad completa por trade y por no-trade.

3. Tarea P0 - Pipeline de evaluacion sin solapamiento
- Estandarizar train/valid/test no-overlap para ambas estrategias.
- Ejecutar walk-forward rolling (minimo 3 folds OOS).
- Criterio: reporte consolidado por fold con PF, WR, DD, PnL.

4. Tarea P1 - Rebalanceo de filtros de entrada
- Ajustar filtros anti-lateralidad y sincronizacion HA/H4/M15-EMA200.
- Mantener bloqueos duros a contra-tendencia en H4 salvo excepcion estadistica validada.
- Criterio: reducir operaciones de baja calidad sin colapsar frecuencia util.

5. Tarea P1 - ML como filtro principal
- Subir relevancia ML (score + gates por probabilidad minima).
- Calibrar probabilidades (Platt/Isotonic) y revisar drift semanal.
- Criterio: mejora de PF OOS vs baseline en al menos 2/3 folds.

6. Tarea P1 - Gestion de salida (SL/TP/Trailing)
- Ajustar dinamicamente por regimen (volatilidad/ATR) y hora/sesion.
- Test A/B de trailing por ATR vs trailing por USD.
- Criterio: menor DD y mejora de expectancy por trade.

7. Tarea P2 - Segmentacion por simbolo y sesion
- Parametros por activo (NAS100, XAUUSD, BTCUSD, etc.) y por franja horaria.
- Bloquear sesiones historicamente perdedoras.
- Criterio: cada activo debe ser rentable OOS individualmente.

8. Tarea P2 - Guardas de riesgo de produccion
- Kill-switch por perdida diaria/semanal y por racha.
- Max operaciones por hora y bloqueo por spread anomalo.
- Criterio: caidas extremas contenidas en simulacion y live.

### 12.4 Orden de ejecucion recomendado (sprint)
- Sprint 1: tareas 1, 2, 3.
- Sprint 2: tareas 4, 5.
- Sprint 3: tareas 6, 7, 8 y decision go/no-go.

### 12.5 Entregables minimos por sprint
- JSON de resultados OOS + resumen markdown.
- Tabla comparativa contra baseline (PF, WR, DD, PnL, #trades).
- Lista de cambios de parametros con impacto cuantificado.

## 13. TAREAS DE INTEGRACION: FOREX HEIKIN-ASHI MULTI-TEMPORALIDAD (2026-02-28)

### 13.1 Alcance integrado
- Estrategia fuente integrada desde:
  - `bots/estrategia_forex_heikin_ashi.py` (documento base de reglas)
  - `bots/Estrategia_Forex_Heikin_Ashi_Multi_Temporalidad.pdf` (especificacion funcional)
- Motor de backtest no-overlap implementado en:
  - `bots/backtest_forex_heikin_ashi_mt.py`

### 13.2 Backlog de integracion y validacion
1. Tarea I0 - Validar conectividad y simbolos MT5 para estrategia Forex
- Verificar disponibilidad historica por simbolo y timeframe (M5, M15, H4).
- Criterio: datos suficientes para train/valid/test sin solapamiento.

2. Tarea I0 - Normalizar reglas del documento a logica ejecutable
- Tendencia H4 por EMA200 + color Heikin Ashi.
- Trigger en M15 por flip de color HA.
- Confirmacion de fuerza con 3 velas M5 consecutivas.
- Criterio: trazabilidad de cada filtro en salida de backtest.

3. Tarea I0 - Backtest no-overlap inicial
- Ejecutar train/validation/test con optimizacion en train y congelamiento en OOS.
- Criterio: JSON con `train_metrics`, `validation_metrics`, `backtest_metrics`.

4. Tarea I1 - Walk-forward rolling
- Extender a multiples folds OOS para medir estabilidad.
- Criterio: al menos 3 folds con metricas comparables (PF, WR, DD, PnL).

5. Tarea I1 - Control de sesgo y sobreajuste
- Restringir seleccion de parametros por minimo de operaciones.
- Penalizar configuraciones con baja frecuencia o DD alto.
- Criterio: evitar perfiles "rentables" con pocas operaciones.

6. Tarea I2 - Integracion live (paper primero)
- Ejecutar paper/live con auditoria por vela y razones de entrada/no entrada.
- Criterio: consistencia entre decisiones live y reglas del backtest.

### 13.3 Criterio de aceptacion para go-live
- `profit_factor >= 1.20`
- `return_pct > 0`
- `max_drawdown <= 12%`
- Estabilidad: 3 folds OOS consecutivos cumpliendo criterio.
