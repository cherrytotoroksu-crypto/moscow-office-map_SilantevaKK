$ErrorActionPreference = 'Stop'
$taskName = 'Office lot snapshots (daily)'
$python = (Get-Command python.exe -ErrorAction Stop).Source
$script = Join-Path $PSScriptRoot 'run_snapshot_scheduled.py'
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    $existingScript = $existing.Actions.Arguments -join ' '
    if ($existingScript -notlike "*$script*") {
        throw "Task '$taskName' already exists with a different action."
    }
}
$action = New-ScheduledTaskAction -Execute $python -Argument ('-X utf8 "{0}"' -f $script) -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Daily -At '09:00'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 8)
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State
