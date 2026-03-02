# Expert TM_V75 Agent - Quick Start

## Script
- `descarga_datos/scripts/expert_tm_v75_agent.py`
- `descarga_datos/scripts/run_expert_tm_v75_agent.ps1`

## Reglas implementadas
- Cuenta demo MT5 (usa credenciales de `.env` / `CREDENCIALES_DEMO*.env`)
- Simbolo: `TM_VOLATILITY_75`
- Entrada: `M15`
- Confirmaciones: `H1` y `H4`
- Sesgo diario: `D1` (contratendencia requiere mayor confianza)
- Maximo 1 posicion simultanea
- Largo y corto segun analisis
- Riesgo por trade: `1.5%`
- SL/TP: ATR dinamico
- Trailing stop + Break-even
- Filtro de spread maximo por defecto: `0.20`
- Parada de emergencia por drawdown: `25%`
- Alertas por email (apertura, cierre, cambio de tendencia) si SMTP esta configurado

## Variables opcionales
- `AGENT_SYMBOL=TM_VOLATILITY_75`
- `AGENT_RISK_PER_TRADE=0.015`
- `AGENT_MAX_DD_PCT=25`
- `AGENT_SPREAD_MAX=0.20`
- `AGENT_TRAIL_USD_TRIGGER=25`
- `AGENT_TRAIL_USD_STEP=25`
- `AGENT_PATTERN_MIN_SAMPLES=8`
- `ALERT_EMAIL_TO=javiertarazon@gmail.com`

## SMTP (obligatorio para enviar correo)
- `SMTP_HOST=smtp.gmail.com`
- `SMTP_PORT=587`
- `SMTP_USER=tu_correo@gmail.com`
- `SMTP_PASSWORD=tu_app_password`
- `ALERT_EMAIL_FROM=tu_correo@gmail.com`
- `ALERT_EMAIL_TO=javiertarazon@gmail.com`

## Ejecucion
- Prueba sin abrir ordenes:
  - `powershell -ExecutionPolicy Bypass -File descarga_datos/scripts/run_expert_tm_v75_agent.ps1 -Once -DryRun`
- Auto-trading continuo:
  - `powershell -ExecutionPolicy Bypass -File descarga_datos/scripts/run_expert_tm_v75_agent.ps1`

## Logs
- `descarga_datos/logs/expert_tm_v75_agent.log`
- `descarga_datos/logs/expert_tm_v75_state.json`
- `descarga_datos/logs/expert_tm_v75_closed_trades.jsonl`
- `descarga_datos/logs/expert_tm_v75_pattern_report.json`
