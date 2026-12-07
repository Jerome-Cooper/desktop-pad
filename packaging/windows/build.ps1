# Builds dist\desktop-pad-setup.exe (installer) and dist\desktop-pad-windows-x64.zip
# (portable). Used by the GitHub CI and release workflows.
$ErrorActionPreference = 'Stop'
$SdlVersion = '2.32.10'
python -m pip install --upgrade pip
python -m pip install pyinstaller pycairo uiautomation .

# SDL2.dll from the official release
$sdlZip = "SDL2-$SdlVersion-win32-x64.zip"
Invoke-WebRequest "https://github.com/libsdl-org/SDL/releases/download/release-$SdlVersion/$sdlZip" -OutFile $sdlZip
Expand-Archive $sdlZip -DestinationPath sdl -Force

pyinstaller --noconfirm --clean --windowed --name desktop-pad `
  --icon packaging\windows\desktop-pad.ico `
  --add-binary "sdl\SDL2.dll;." `
  --add-data "desktop_pad\data;desktop_pad\data" `
  --collect-all cairo --collect-all uiautomation `
  --hidden-import desktop_pad.overlay_win --hidden-import desktop_pad.output_windows `
  --hidden-import desktop_pad.platform_windows `
  packaging\windows\launcher.py

Copy-Item LICENSE, README.md dist\desktop-pad\
Copy-Item sdl\README-SDL.txt dist\desktop-pad\SDL2-LICENSE.txt -ErrorAction SilentlyContinue
Compress-Archive -Path dist\desktop-pad\* -DestinationPath dist\desktop-pad-windows-x64.zip -Force

# Installer (Inno Setup; installed on the fly if the runner lacks it)
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) {
    choco install innosetup -y --no-progress | Out-Null
}
$version = python -c "import desktop_pad; print(desktop_pad.__version__)"
& $iscc /Q "/DAppVersion=$version" packaging\windows\desktop-pad.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed ($LASTEXITCODE)" }
Write-Host "built dist\desktop-pad-setup.exe and dist\desktop-pad-windows-x64.zip ($version)"
