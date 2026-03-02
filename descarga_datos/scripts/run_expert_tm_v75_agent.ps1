param(
    [switch]$Once,
    [switch]$DryRun,
    [int]$Poll = 20,
    [double]$SpreadMax = -1
)

$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$script = Join-Path $projectRoot 'descarga_datos\scripts\expert_tm_v75_agent.py'

$pythonCandidates = @(
    (Join-Path $projectRoot '.venv\Scripts\python.exe'),
    (Join-Path $projectRoot 'venv311\Scripts\python.exe'),
    (Join-Path $projectRoot 'TRADER-HEIKEN-ML-VERSION-5.0\venv311\Scripts\python.exe'),
    (Join-Path $projectRoot 'TRADER-HEIKEN-ML-VERSION-5.0\descarga_datos\venv311\Scripts\python.exe')
)

$py = $null
foreach ($cand in $pythonCandidates) {
    if (!(Test-Path $cand)) { continue }
    & $cand -c "import MetaTrader5 as mt5; print(mt5.__version__)" *> $null
    if ($LASTEXITCODE -eq 0) {
        $py = $cand
        break
    }
}

if (-not $py) {
    throw "No se encontro Python con MetaTrader5. Revisado: $($pythonCandidates -join ', ')"
}

if (!(Test-Path $script)) { throw "Script no encontrado en $script" }

$args = @($script, '--poll', "$Poll")
if ($Once) { $args += '--once' }
if ($DryRun) { $args += '--dry-run' }
if ($SpreadMax -gt 0) { $args += @('--spread-max', "$SpreadMax") }

& $py @args
