param(
    [switch]$DryRun,
    [int]$Poll = 20,
    [int]$RestartDelay = 15,
    [double]$SpreadMax = -1
)

$taskName = 'Expert_TMV75_Supervisor'
$scriptPath = Join-Path $PSScriptRoot 'supervise_expert_tm_v75_agent.ps1'

if (!(Test-Path $scriptPath)) {
    throw "Supervisor script no encontrado: $scriptPath"
}

$args = "-ExecutionPolicy Bypass -File `"$scriptPath`" -Poll $Poll -RestartDelay $RestartDelay"
if ($DryRun) { $args += " -DryRun" }
if ($SpreadMax -gt 0) { $args += " -SpreadMax $SpreadMax" }

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $args
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

try {
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force -ErrorAction Stop | Out-Null
    Write-Output "Task creada/actualizada: $taskName"
} catch {
    Write-Error "No se pudo crear la tarea '$taskName': $($_.Exception.Message)"
    exit 1
}
