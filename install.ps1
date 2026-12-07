# desktop-pad installer for Windows 10/11.
#
#   irm https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.ps1 | iex
#
# Uninstall:
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.ps1))) -Uninstall
#
# Downloads the latest release, installs it for the current user (no admin
# needed) into %LOCALAPPDATA%\Programs\desktop-pad, starts it, and adds it to
# the Startup folder so it runs at every sign-in.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Repo = 'Jerome-Cooper/desktop-pad'
$Dir = Join-Path $env:LOCALAPPDATA 'Programs\desktop-pad'
$Startup = [Environment]::GetFolderPath('Startup')
$Link = Join-Path $Startup 'desktop-pad.lnk'

function Stop-DesktopPad {
    Get-Process desktop-pad -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 500
}

if ($Uninstall) {
    Write-Host '==> Removing desktop-pad' -ForegroundColor Green
    Stop-DesktopPad
    Remove-Item $Link -ErrorAction SilentlyContinue
    Remove-Item $Dir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Removed. Your settings are kept in $env:APPDATA\desktop-pad"
    return
}

Write-Host '==> Finding the latest release' -ForegroundColor Green
$release = Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/latest"
$asset = $release.assets | Where-Object { $_.name -like 'desktop-pad-windows-x64*.zip' } | Select-Object -First 1
if (-not $asset) { throw 'No Windows build found in the latest release.' }

Write-Host "==> Downloading desktop-pad $($release.tag_name)" -ForegroundColor Green
$zip = Join-Path $env:TEMP 'desktop-pad.zip'
Invoke-WebRequest $asset.browser_download_url -OutFile $zip

Stop-DesktopPad
if (Test-Path $Dir) { Remove-Item $Dir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Expand-Archive $zip -DestinationPath $Dir -Force
Remove-Item $zip
$exe = Get-ChildItem $Dir -Recurse -Filter 'desktop-pad.exe' | Select-Object -First 1
if (-not $exe) { throw 'desktop-pad.exe missing from the download.' }

Write-Host '==> Starting desktop-pad at every sign-in' -ForegroundColor Green
$shell = New-Object -ComObject WScript.Shell
$s = $shell.CreateShortcut($Link)
$s.TargetPath = $exe.FullName
$s.WorkingDirectory = $exe.DirectoryName
$s.Description = 'Use a game controller as mouse and keyboard'
$s.Save()

& $exe.FullName --write-config | Out-Null
Start-Process $exe.FullName -WorkingDirectory $exe.DirectoryName

Write-Host ''
Write-Host 'Done! Turn on your controller:' -ForegroundColor Green
Write-Host '    left stick = mouse, right stick = scroll, A = click, B = right click'
Write-Host '    click the left stick (L3) for the spiral keyboard'
Write-Host '    hold Guide / PS / Home for 1 second to turn it off for games'
Write-Host "    settings: $env:APPDATA\desktop-pad\config.toml"
