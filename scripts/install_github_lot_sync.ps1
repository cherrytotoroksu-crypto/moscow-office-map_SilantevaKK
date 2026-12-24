param(
    [string]$ArchiveRoot = (Join-Path $env:USERPROFILE 'OfficeLotArchive'),
    [string]$Python = (Get-Command python -ErrorAction Stop).Source,
    [string]$TaskName = 'Moscow Office Lots GitHub Archive'
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script = Join-Path $repo 'lot_scraper\github_archive.py'
$pythonw = Join-Path (Split-Path $Python -Parent) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw) -or !(Test-Path -LiteralPath $script)) {
    throw 'Python or archive script not found'
}
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    throw "Scheduled task already exists: $TaskName"
}
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$arguments = '"{0}" --root "{1}" --sync --log' -f $script, $ArchiveRoot
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal | Out-Null
Write-Output "Task registered: $TaskName"
