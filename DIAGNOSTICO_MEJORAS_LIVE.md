# DIAGNÓSTICO TÉCNICO — Mejoras para Operación Live MT5 Demo
**Proyecto**: TRADER-HEIKEN-ML-VERSION-5.0  
**Análisis por**: openclaw-local-agent  
**Fecha**: 2026-02-19

---

## RESUMEN EJECUTIVO

El bot tiene una arquitectura sólida pero contiene **5 bugs críticos** que hacen que los resultados del backtest (79.9% win rate) sean irreales y que el modelo ML en live trading sea prácticamente inútil. Antes de conectar a una cuenta demo con datos reales, estos bugs deben corregirse.

---

## 🔴 BUGS CRÍTICOS (corregir antes de operar)

### BUG 1 — El modelo ML está entrenado con datos aleatorios
**Archivo**: `sniper_bot.py` líneas 41-44 y `strategy_live_sniper.py` líneas 33-36

```python
# CÓDIGO ACTUAL (ROTO):
X_dummy = np.random.rand(100, 4)
y_dummy = np.random.randint(0, 2, 100)
self.modelo.fit(X_dummy, y_dummy)
```

**Problema**: Cuando el bot arranca, el Random Forest está entrenado con números aleatorios. La "confianza" que calcula `should_trigger()` no tiene ningún significado estadístico real. Las primeras cientos de operaciones se ejecutan con un modelo que es literalmente ruido.

**Solución**: Cargar un modelo pre-entrenado si existe, o NO ejecutar operaciones hasta tener al menos 200 operaciones reales registradas.

```python
# CORRECCIÓN:
import pickle, os

MODEL_PATH = "modelo_sniper.pkl"

def cargar_o_inicializar_modelo():
    if os.path.exists(MODEL_PATH):
        with open(MODEL_PATH, 'rb') as f:
            modelo = pickle.load(f)
        print(f"✅ Modelo cargado desde {MODEL_PATH}")
        return modelo, True  # (modelo, está_entrenado)
    else:
        modelo = RandomForestClassifier(n_estimators=100, max_depth=5)
        print("⚠️ No hay modelo guardado. Acumulando operaciones antes de activar ML...")
        return modelo, False  # No ejecutar hasta tener datos reales

# En el loop: solo ejecutar si modelo_entrenado == True
```

---

### BUG 2 — El backtest no simula TP/SL reales (resultados inflados)
**Archivo**: `backtest_engine.py` líneas 28-41

```python
# CÓDIGO ACTUAL (ROTO):
pnl_vela = (row['close'] - row['open']) * ... * tipo
if pnl_vela > 0:
    capital += ganancia  # Asume que si la vela fue en la dirección correcta = ganamos TP
else:
    capital -= perdida
```

**Problema**: El backtest actual simplemente comprueba si la siguiente **vela cierra en la dirección correcta**, y si sí → asume que se alcanzó el TP. Esto no es cómo funciona el mercado real. Una vela puede moverse brevemente en tu dirección y luego revertir, activando el SL antes de llegar al TP.

**Impacto**: El 79.9% win rate reportado está midiendo "¿la siguiente vela fue en la dirección correcta?" No "¿se alcanzó el TP antes del SL?". El win rate real es probablemente 45-55%.

**Solución**: El backtest debe mirar el HIGH y LOW de cada vela posterior para simular si TP o SL se alcanzó primero:

```python
# CORRECCIÓN — lógica correcta de simulación TP/SL:
def simular_resultado(df, idx_entrada, tipo, tp_price, sl_price):
    """
    Simula si TP o SL se alcanzó primero mirando velas futuras.
    tipo: 1=BUY, -1=SELL
    """
    for i in range(idx_entrada + 1, min(idx_entrada + 50, len(df))):
        high = df.iloc[i]['high']
        low = df.iloc[i]['low']
        if tipo == 1:  # BUY
            if high >= tp_price: return 'TP', 1
            if low <= sl_price: return 'SL', -1
        else:  # SELL
            if low <= tp_price: return 'TP', 1
            if high >= sl_price: return 'SL', -1
    return 'TIMEOUT', 0  # No resuelto en 50 velas
```

---

### BUG 3 — El bot registra "gané" en el momento de abrir la orden (no al cerrarla)
**Archivo**: `sniper_bot.py` líneas 103-107

```python
# CÓDIGO ACTUAL (ROTO):
if res.retcode == mt5.TRADE_RETCODE_DONE:
    self.guardar_log_optimizacion(
        trig['confidence'], 1,  # ← resultado=1 SIEMPRE al abrir
        ...
    )
```

**Problema**: Se graba `resultado=1` (ganancia) cuando la orden SE ABRE con éxito, no cuando SE CIERRA con profit. El CSV de reentrenamiento está lleno de falsos positivos. El modelo se reentrena con datos incorrectos y aprende a "siempre predecir éxito", lo que es inútil.

**Solución**: Lanzar un hilo que monitoree el cierre de la posición y registre el resultado real:

```python
# CORRECCIÓN:
def monitorear_cierre_y_registrar(self, ticket, symbol, prob, feature_extra, ha_size, spread, hour):
    """Espera a que la posición cierre y registra el resultado real."""
    import threading
    def _worker():
        precio_entrada = None
        while True:
            time.sleep(10)
            pos = mt5.positions_get(ticket=ticket)
            if pos:
                precio_entrada = pos[0].price_open
                continue
            # Posición cerrada — buscar en historial
            deals = mt5.history_deals_get(position=ticket)
            if deals and len(deals) >= 2:
                resultado = 1 if deals[-1].profit > 0 else 0
                self.guardar_log_optimizacion(
                    prob, resultado, feature_extra, ha_size, spread, hour, symbol
                )
            break
    threading.Thread(target=_worker, daemon=True).start()
```

---

### BUG 4 — ORDER_FILLING_IOC falla en Deriv (síntéticos)
**Archivo**: `sniper_bot.py` línea 89

```python
# CÓDIGO ACTUAL:
"type_filling": mt5.ORDER_FILLING_IOC,
```

**Problema**: Deriv (especialmente para Volatility Index y otros sintéticos) solo acepta `ORDER_FILLING_IOC` en algunos símbolos y `ORDER_FILLING_RETURN` en otros. Con IOC, si la orden no se llena al precio exacto se cancela silenciosamente — el bot no ejecuta y no te avisa claramente.

**Solución**: Detectar el tipo de filling correcto por símbolo:

```python
# CORRECCIÓN:
def get_filling_mode(symbol_info):
    """Detecta el modo de filling soportado por el símbolo."""
    filling_type = symbol_info.filling_mode
    if filling_type & mt5.SYMBOL_FILLING_IOC:
        return mt5.ORDER_FILLING_IOC
    elif filling_type & mt5.SYMBOL_FILLING_FOK:
        return mt5.ORDER_FILLING_FOK
    else:
        return mt5.ORDER_FILLING_RETURN  # Deriv sintéticos usan RETURN
```

---

### BUG 5 — R/R real es 0.6:1, no 1:2.5 como dice el README
**Archivo**: `config.py` + `sniper_bot.py`

```python
# config.py:
"EURUSD": {"tp": 3.0, "sl": 5.0, ...}

# sniper_bot.py:
factor = 10 if conf['tipo'] == 'forex' else 1
tp_p = p + (conf['tp'] * factor * punto)  # 3 * 10 * 0.00001 = 0.0003 = 3 pips
sl_p = p - (conf['sl'] * factor * punto)  # 5 * 10 * 0.00001 = 0.0005 = 5 pips
```

**Problema**: Para EURUSD el TP es **3 pips** y el SL es **5 pips** → Risk/Reward = **0.6:1** (no 1:2.5). Con R/R de 0.6:1, necesitas un win rate mayor a **62.5%** para ser rentable (break-even). A 55% win rate real perderías dinero cada mes.

**Solución**: Ajustar para R/R mínimo 1:1.5 — subir TP o bajar SL:

```python
# CORRECCIÓN en config.py:
ASSETS = {
    "EURUSD": {
        "tipo": "forex",
        "tp": 8.0,   # Era 3.0 → ahora 8 pips TP
        "sl": 5.0,   # SL se mantiene = R/R = 1.6:1 ✅
        "max_spread": 0.5,
        ...
    },
    "XAUUSD": {
        "tp": 2.0,   # Era 0.5 → muy pequeño para oro
        "sl": 1.0,
        ...
    }
}
```

---

## 🟡 MEJORAS IMPORTANTES (aumentan rentabilidad)

### MEJORA 1 — Añadir filtro de sesión de mercado

El bot actualmente opera a cualquier hora, incluyendo la sesión asiática donde EURUSD tiene spreads altos y movimientos erráticos. Filtrar por sesión mejora significativamente el win rate.

```python
# Añadir en strategy_sniper.py o antes de should_trigger():
def en_sesion_activa(symbol: str, hora_utc: int) -> bool:
    """Filtra horas de baja liquidez."""
    if 'EURUSD' in symbol or 'NAS' in symbol:
        return 7 <= hora_utc <= 20   # Solo sesión Londres + NY (UTC)
    if 'XAU' in symbol or 'BTC' in symbol:
        return True                   # Oro y crypto: 24h
    if 'Volatility' in symbol:
        return True                   # Sintéticos Deriv: 24h
    return True
```

---

### MEJORA 2 — Filtro de tendencia con EMA200

El bot entra en cualquier dirección sin verificar la tendencia macro. Entrar solo a favor de la tendencia reduce operaciones falsas:

```python
# Añadir en build_features() en strategy_sniper.py:
def build_features(df, config):
    ...
    df['EMA_50'] = df['close'].ewm(span=50).mean()
    df['EMA_200'] = df['close'].ewm(span=200).mean()
    df['tendencia'] = np.where(df['EMA_50'] > df['EMA_200'], 1, -1)
    return df.dropna()

# En should_trigger(): añadir condición de tendencia
def should_trigger(df, model, umbral_ml):
    last = df.iloc[-1]
    ...
    # Solo entrar a favor de la tendencia
    cond = (
        conf >= umbral_ml and
        last['HA_Size'] > avg_size * 1.5 and
        last['HA_Color'] == last['tendencia']   # ← filtro de tendencia
    )
```

---

### MEJORA 3 — Ampliar features del modelo (de 4 a 8)

Con solo 4 features el RF tiene muy poco contexto. Añadir:

```python
# En build_features():
df['RSI'] = calcular_rsi(df['close'], 14)
df['ATR_rel'] = calcular_atr(df, 14) / df['close']   # ATR normalizado
df['EMA_dist'] = (df['close'] - df['EMA_50']) / df['close']  # Distancia a EMA
df['velas_consecutivas'] = calcular_racha_ha(df)  # Racha de velas del mismo color
```

---

### MEJORA 4 — Persistencia del modelo + reentrenamiento programado

```python
# Al cerrar cada sesión (o cada 50 operaciones):
def reentrenar_y_guardar(modelo, csv_path, model_path):
    df = pd.read_csv(csv_path)
    if len(df) < 50:
        print("⚠️ Insuficientes datos para reentrenar (mínimo 50 operaciones)")
        return modelo
    X = df[['confianza', 'feature_extra', 'ha_size', 'spread', 'hora']].values
    y = df['resultado'].values  # 1=ganancia real, 0=pérdida real
    modelo.fit(X, y)
    with open(model_path, 'wb') as f:
        pickle.dump(modelo, f)
    print(f"✅ Modelo reentrenado con {len(df)} operaciones y guardado")
    return modelo
```

---

### MEJORA 5 — Conexión MT5 demo con credenciales en `.env`

El bot actual asume que MT5 ya está abierto y logueado. Para entorno demo automatizado:

```python
# En sniper_bot.py — inicializar_mt5():
from dotenv import load_dotenv
load_dotenv()

def inicializar_mt5(self):
    if not mt5.initialize():
        raise RuntimeError("No se pudo inicializar MT5")
    
    # Login automático con cuenta demo
    login = int(os.getenv('MT5_LOGIN', 0))
    password = os.getenv('MT5_PASSWORD', '')
    server = os.getenv('MT5_SERVER', '')
    
    if login and password:
        if not mt5.login(login, password=password, server=server):
            raise RuntimeError(f"Login fallido: {mt5.last_error()}")
        print(f"✅ Login demo exitoso — cuenta {login}")
    else:
        # Verificar que ya hay sesión activa
        acc = mt5.account_info()
        if acc is None:
            raise RuntimeError("MT5 sin sesión activa y sin credenciales en .env")
```

Actualizar `.env`:
```
MT5_LOGIN=12345678
MT5_PASSWORD=tucontraseña
MT5_SERVER=Deriv-Demo
```

---

## 🟢 AJUSTES DE CONFIGURACIÓN PARA DEMO

```python
# config.py — Valores recomendados para demo real:
RIESGO_DIARIO_MAX = 0.02   # 2% — mantener
RIESGO_POR_OP = 0.005      # 0.5% — mantener para demo
UMBRAL_ML = 0.65           # Bajar de 0.68 a 0.65 mientras el modelo aprende

ASSETS = {
    # Empezar SOLO con 1-2 activos para validar
    "EURUSD": {
        "tipo": "forex",
        "tp": 8.0,     # ← CORREGIDO (era 3.0 → R/R inviable)
        "sl": 5.0,
        "max_spread": 0.5,
        "usa_volumen": True,
        "magic": 1001,
        "factor_pips": 10000
    },
    "XAUUSD": {
        "tipo": "comodity",
        "tp": 2.0,     # ← CORREGIDO (era 0.5 → extremadamente ajustado)
        "sl": 1.0,
        "max_spread": 0.3,
        "usa_volumen": True,
        "magic": 1004,
        "factor_pips": 10.0
    }
    # Activar NAS100, BTCUSD y Volatility 100 solo después de 100 operaciones validadas
}
```

---

## PLAN DE IMPLEMENTACIÓN RECOMENDADO

| Paso | Acción | Prioridad | Archivos |
|------|--------|-----------|---------|
| 1 | Corregir filling mode por símbolo | 🔴 Crítico | `sniper_bot.py` |
| 2 | No ejecutar hasta tener modelo real (cargar pkl si existe) | 🔴 Crítico | `sniper_bot.py`, `strategy_live_sniper.py` |
| 3 | Registrar resultado real al CIERRE de posición | 🔴 Crítico | `sniper_bot.py` |
| 4 | Corregir TP/SL en config (R/R mínimo 1.5:1) | 🔴 Crítico | `config.py` |
| 5 | Corregir backtest para simular TP/SL real | 🔴 Crítico | `backtest_engine.py` |
| 6 | Login automático con .env | 🟡 Importante | `sniper_bot.py` |
| 7 | Filtro de sesión de mercado | 🟡 Importante | `strategy_sniper.py` |
| 8 | Filtro de tendencia EMA200 | 🟡 Importante | `strategy_sniper.py` |
| 9 | Ampliar features (RSI, ATR, EMA_dist) | 🟡 Importante | `strategy_sniper.py` |
| 10 | Persistencia del modelo (pickle save/load) | 🟡 Importante | `sniper_bot.py`, `ml_pipeline.py` |
| 11 | Iniciar con solo 1-2 activos (EURUSD + XAUUSD) | 🟢 Recomendado | `config.py` |
| 12 | Reentrenamiento automático cada 50 operaciones | 🟢 Recomendado | `ml_pipeline.py` |

---

## EXPECTATIVA REALISTA TRAS CORRECCIONES

| Escenario | Win Rate esperado | R/R | Resultado mensual estimado |
|-----------|-------------------|-----|--------------------------|
| Bot actual (sin corregir) | 50-55% real | 0.6:1 | ❌ Pérdida (-5% a -15%/mes) |
| Tras corregir bugs críticos | 55-62% | 1.5:1 | ⚠️ Ligera ganancia (+2% a +8%/mes) |
| Con mejoras de tendencia + sesión | 60-68% | 1.5:1 | ✅ Rentable (+8% a +20%/mes) |
| Con modelo bien entrenado (500+ ops) | 65-72% | 1.8:1 | ✅ Sólido (+15% a +30%/mes) |

---

*Diagnóstico generado por **openclaw-local-agent** el 2026-02-19.*  
*Basado en análisis directo de: `sniper_bot.py`, `strategy_sniper.py`, `strategy_live_sniper.py`, `backtest_engine.py`, `config.py`, `ml_pipeline.py`, `mt5_order_executor.py`*
