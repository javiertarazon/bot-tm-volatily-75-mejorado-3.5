#!/usr/bin/env python3
"""Runner: Optuna GBPUSD (params + hyper)"""
import subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # bots/runners/ -> bots/ -> project root
py = str(ROOT / "TRADER-HEIKEN-ML-VERSION-5.0" / "venv311" / "Scripts" / "python.exe")
script = str(ROOT / "bots" / "optuna_optimizer_mt.py")
out = str(ROOT / "bots" / "resultados" / "parametros_aprobados" / "optuna_GBPUSD.json")

cmd = [
    py, script,
    "--symbol",       "GBPUSD",
    "--train-start",  "2024-10-24",
    "--train-end",    "2025-03-31",
    "--valid-start",  "2025-04-01",
    "--valid-end",    "2025-08-31",
    "--test-start",   "2025-09-01",
    "--test-end",     "2026-02-27",
    "--allowed-hours","13,14,15,16,17",
    "--min-trades",   "5",
    "--n-trials",     "300",
    "--hyper-trials", "100",
    "--phase",        "both",
    "--output",       out,
]

print("Iniciando Optuna GBPUSD...")
print(" ".join(cmd))
result = subprocess.run(cmd, cwd=str(ROOT / "bots"), capture_output=False)
sys.exit(result.returncode)
