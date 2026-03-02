# Expert TM V75 - Mapa De Archivos

## Codigo

- `descarga_datos/scripts/expert_tm_v75_agent.py`: bot live (MT5).
- `descarga_datos/scripts/backtest_expert_tm_v75_agent.py`: backtest con separacion train/validation/test.
- `descarga_datos/scripts/run_expert_tm_v75_agent.ps1`: runner manual.
- `descarga_datos/scripts/supervise_expert_tm_v75_agent.ps1`: supervisor.
- `descarga_datos/scripts/install_expert_tm_v75_supervisor_task.ps1`: instalacion de tarea programada.

## Pruebas

- `descarga_datos/tests/expert_tm_v75/test_backtest_windows.py`: pruebas unitarias de integridad temporal y helpers base.

## Datos Y Resultados

- `descarga_datos/data/backtests/expert_tm_v75/`: resultados de backtests por corrida.
- `descarga_datos/data/dashboard_results/`: salida dashboard compatible.
- `descarga_datos/logs/`: logs runtime y estado del bot.

## Comandos Rapidos

```powershell
# Unit tests
& "D:\javie\bot nueva estarategia\TRADER-HEIKEN-ML-VERSION-5.0\venv311\Scripts\python.exe" -m pytest -q "D:\javie\bot nueva estarategia\descarga_datos\tests\expert_tm_v75\test_backtest_windows.py"

# Backtest sin solape train/validation/test
& "D:\javie\bot nueva estarategia\TRADER-HEIKEN-ML-VERSION-5.0\venv311\Scripts\python.exe" "D:\javie\bot nueva estarategia\descarga_datos\scripts\backtest_expert_tm_v75_agent.py" --symbol TM_VOLATILITY_75 --train-start-date 2025-01-01 --train-end-date 2025-02-28 --valid-start-date 2025-03-01 --valid-end-date 2025-03-31 --start-date 2025-04-01 --end-date 2025-04-30 --initial-balance 1000 --spread 0.102 --output "descarga_datos/data/backtests/expert_tm_v75/expert_tm_v75_tri_split_2025Q1Q2.json"
```
