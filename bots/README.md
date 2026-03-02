# Indice De Bots

Esta carpeta centraliza la organizacion por bot sin romper rutas legacy.

## Bots activos

- `expert_tm_v75`
  - Codigo principal: `descarga_datos/scripts/expert_tm_v75_agent.py`
  - Backtest: `descarga_datos/scripts/backtest_expert_tm_v75_agent.py`
  - Tests unitarios: `descarga_datos/tests/expert_tm_v75/`
  - Resultados de backtest: `descarga_datos/data/backtests/expert_tm_v75/`
- `forex_heikin_ashi_multi_temporalidad`
  - Documento origen: `bots/estrategia_forex_heikin_ashi.py` + `bots/Estrategia_Forex_Heikin_Ashi_Multi_Temporalidad.pdf`
  - Backtest no-overlap: `bots/backtest_forex_heikin_ashi_mt.py`
  - Tests unitarios: `bots/tests/test_backtest_forex_heikin_ashi_mt.py`
  - Resultados de backtest: `bots/resultados/`

## Nota de compatibilidad

Se mantienen las rutas originales en `descarga_datos/scripts` para no romper tareas programadas ni comandos existentes.
