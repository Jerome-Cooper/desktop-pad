# Builds dist\desktop-pad-windows-x64.zip (used by the GitHub release workflow).
$ErrorActionPreference = 'Stop'
$SdlVersion = '2.32.10'
python -m pip install --upgrade pip
python -m pip install pyinstaller pycairo uiautomation .

# SDL2.dll from the official release
$sdlZip = "SDL2-$SdlVersion-win32-x64.zip"
Invoke-WebRequest "https://github.com/libsdl-org/SDL/releases/download/release-$SdlVersion/$sdlZip" -OutFile $sdlZip
Expand-Archive $sdlZip -DestinationPath sdl -Force

pyinstaller --noconfirm --clean --windowed --name desktop-pad `
  --add-binary "sdl\SDL2.dll;." `
  --add-data "desktop_pad\data;desktop_pad\data" `
  --collect-all cairo --collect-all uiautomation `
  --hidden-import desktop_pad.overlay_win --hidden-import desktop_pad.output_windows `
  --hidden-import desktop_pad.platform_windows `
  packaging\windows\launcher.py

Copy-Item LICENSE, README.md dist\desktop-pad\
Copy-Item sdl\README-SDL.txt dist\desktop-pad\SDL2-LICENSE.txt -ErrorAction SilentlyContinue
Compress-Archive -Path dist\desktop-pad\* -DestinationPath dist\desktop-pad-windows-x64.zip -Force
Write-Host 'built dist\desktop-pad-windows-x64.zip'
