param(
    [switch]$DryRun,
    [int]$Poll = 20,
    [double]$SpreadMax = -1,
    [int]$RestartDelay = 15,
    [int]$MaxRestarts = 0,
    [switch]$Once
)

$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$runner = Join-Path $PSScriptRoot 'run_expert_tm_v75_agent.ps1'
$logPath = Join-Path $projectRoot 'descarga_datos\logs\expert_tm_v75_supervisor.log'

if (!(Test-Path $runner)) {
    throw "Runner no encontrado: $runner"
}

function Write-SupLog {
    param([string]$Message)
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    $line = "$ts | $Message"
    $dir = Split-Path -Parent $logPath
    if (!(Test-Path $dir)) { New-Item -Path $dir -ItemType Directory -Force | Out-Null }
    Add-Content -Path $logPath -Value $line -Encoding UTF8
    Write-Output $line
}

$restarts = 0
Write-SupLog "Supervisor start | DryRun=$DryRun Poll=$Poll SpreadMax=$SpreadMax RestartDelay=$RestartDelay MaxRestarts=$MaxRestarts Once=$Once"

while ($true) {
    $args = @(
        '-ExecutionPolicy', 'Bypass',
        '-File', $runner,
        '-Poll', "$Poll"
    )
    if ($DryRun) { $args += '-DryRun' }
    if ($SpreadMax -gt 0) { $args += @('-SpreadMax', "$SpreadMax") }
    if ($Once) { $args += '-Once' }

    Write-SupLog "Launching agent | args=$($args -join ' ')"
    & powershell @args
    $exitCode = $LASTEXITCODE
    Write-SupLog "Agent exited | code=$exitCode"

    if ($Once) {
        break
    }

    $restarts += 1
    if ($MaxRestarts -gt 0 -and $restarts -ge $MaxRestarts) {
        Write-SupLog "MaxRestarts reached ($MaxRestarts). Supervisor stop."
        break
    }

    Write-SupLog "Restarting in $RestartDelay seconds..."
    Start-Sleep -Seconds $RestartDelay
}

Write-SupLog "Supervisor stopped."
