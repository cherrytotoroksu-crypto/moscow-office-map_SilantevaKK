$ErrorActionPreference = 'Stop'
$folder = $PSScriptRoot
$python = (Get-Command python -ErrorAction Stop).Source
$pythonw = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) { throw 'pythonw.exe не найден рядом с Python.' }
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
if (-not $desktop) { throw 'Рабочий стол не найден.' }
$shortcutPath = Join-Path $desktop 'Офисы Москвы - выгрузка.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '"' + (Join-Path $folder 'desktop_app.py') + '"'
$shortcut.WorkingDirectory = $folder
$shortcut.IconLocation = (Join-Path $folder 'office_parser.ico') + ',0'
$shortcut.Description = 'Выбор проектов и выгрузка офисных лотов'
$shortcut.Save()
Write-Output $shortcutPath
