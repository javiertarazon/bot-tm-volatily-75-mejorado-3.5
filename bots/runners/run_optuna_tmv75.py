#!/usr/bin/env python3
"""Runner: Optuna TM_VOLATILITY_75 (params + hyper)"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # bots/runners/ -> bots/ -> project root
py = str(ROOT / "TRADER-HEIKEN-ML-VERSION-5.0" / "venv311" / "Scripts" / "python.exe")
script = str(ROOT / "bots" / "optuna_optimizer_mt.py")
out = str(ROOT / "bots" / "resultados" / "parametros_aprobados" / "optuna_TM_VOLATILITY_75.json")

cmd = [
    py, script,
    "--symbol",       "TM_VOLATILITY_75",
    "--train-start",  "2025-03-14",
    "--train-end",    "2025-08-31",
    "--valid-start",  "2025-09-01",
    "--valid-end",    "2025-11-30",
    "--test-start",   "2025-12-01",
    "--test-end",     "2026-02-28",
    # --allowed-hours omitido -> usa default "" (24h, todos los horarios)
    "--min-trades",   "5",
    "--n-trials",     "300",
    "--hyper-trials", "100",
    "--phase",        "both",
    "--output",       out,
]

print("Iniciando Optuna TM_VOLATILITY_75...")
print(" ".join(cmd))
result = subprocess.run(cmd, cwd=str(ROOT / "bots"), capture_output=False)
sys.exit(result.returncode)
