# Removes the per-user install (v0.2.11 and earlier, %LOCALAPPDATA%\Programs\Convert) after setup put the program in
# Program Files. Setup runs this as the user, never elevated, and nothing from the old folder is run: any program could write
# there. Settings (%APPDATA%\Convert) stay. The parameters exist for tests\test_installer_admin.py.
param(
    [string]$Old = "$env:LOCALAPPDATA\Programs\Convert",
    [string[]]$Keys = @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{7D3B1C52-9A4E-4F0B-8E21-5C6A0D94B7F3}_is1',
                        'HKCU:\Software\Convert'),
    [string[]]$Shortcuts = @("$([Environment]::GetFolderPath('Programs'))\Convert.lnk",
                             "$([Environment]::GetFolderPath('Desktop'))\Convert.lnk"),
    [string]$Package = 'TheCreator0169.Convert'
)

$ErrorActionPreference = 'SilentlyContinue'  # best effort: a leftover must not stop the setup
$env:PSModulePath = "$PSHOME\Modules"
if (-not (Test-Path -LiteralPath "$Old\unins000.exe")) { exit 0 }

# The old package points at the old folder; register.ps1 adds the new one right after.
Get-AppxPackage -Name $Package | Remove-AppxPackage
foreach ($p in @(Get-Process -Name dllhost)) {  # Explorer's COM host keeps the old DLL loaded: that one process, by PID
    if (@($p.Modules | Where-Object { $_.FileName -eq "$Old\ConvertMenu.dll" }).Count) { Stop-Process -Id $p.Id -Force }
}
# unins000.exe goes last: it is what tells the next setup to try again when a file is in use now.
Get-ChildItem -LiteralPath $Old -Force | Where-Object { $_.Name -ne 'unins000.exe' } | Remove-Item -Recurse -Force
if (@(Get-ChildItem -LiteralPath $Old -Force).Count -le 1) { Remove-Item -LiteralPath $Old -Recurse -Force }
foreach ($key in $Keys) { Remove-Item -LiteralPath $key -Recurse -Force }  # the second "Convert" in Settings, Apps
foreach ($lnk in $Shortcuts) { Remove-Item -LiteralPath $lnk -Force }
exit 0
