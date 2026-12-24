param(
    [string]$ArchiveRoot = (Join-Path $env:USERPROFILE 'OfficeLotArchive'),
    [string]$Python = (Get-Command python -ErrorAction Stop).Source,
    [string]$TaskName = 'Moscow Office Lots Local Archive'
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script = Join-Path $repo 'lot_scraper\archive_local.py'
$pythonw = Join-Path (Split-Path $Python -Parent) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw)) { throw "pythonw.exe not found: $pythonw" }
if (!(Test-Path -LiteralPath $script)) { throw "Archive script not found: $script" }
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) { throw "Scheduled task already exists: $TaskName" }
New-Item -ItemType Directory -Force -Path $ArchiveRoot | Out-Null
$browserPath = Join-Path $ArchiveRoot '_browsers'
$previousBrowserPath = $env:PLAYWRIGHT_BROWSERS_PATH
try {
    $env:PLAYWRIGHT_BROWSERS_PATH = $browserPath
    & $Python -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw 'Playwright installation failed' }
} finally {
    $env:PLAYWRIGHT_BROWSERS_PATH = $previousBrowserPath
}
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$arguments = '"{0}" --root "{1}" --log' -f $script, $ArchiveRoot
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At '09:30'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 8)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal | Out-Null
Write-Output "Task registered: $TaskName"
Write-Output "Archive: $ArchiveRoot"
