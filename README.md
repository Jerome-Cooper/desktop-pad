# desktop-pad

**Use a game controller as your mouse and keyboard, and type with a spiral keyboard you spin with the stick.**

Lean back on the couch and drive your whole PC with an Xbox, PlayStation, Switch or 8BitDo controller: move the
mouse with the stick, click with the face buttons, scroll, switch windows, and type into any app with an
arcade-style spiral keyboard. Works on **Linux** (Wayland and X11) and **Windows** (beta).

<p align="center"><img src="docs/icon.png" alt="" width="72"></p>

<p align="center"><img src="docs/demo.gif" alt="Spinning the stick to type hello on the spiral keyboard" width="420"></p>

Inspired by Controller Companion, which is Windows-only.

---

## Install

### Linux (one line)

```sh
curl -fsSL https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.sh | sh
```

It installs what it needs with your package manager (Arch, Debian/Ubuntu, Fedora, openSUSE), asks for your password
once, and starts desktop-pad now and at every login. **Turn on your controller and you are done.**

### Arch Linux (package)

Install the ready-built package from the latest release:

```sh
curl -fLO https://github.com/Jerome-Cooper/desktop-pad/releases/latest/download/desktop-pad-latest-any.pkg.tar.zst
sudo pacman -U ./desktop-pad-latest-any.pkg.tar.zst
systemctl --user enable --now desktop-pad
```

Or build it yourself from the `PKGBUILD` in [`packaging/arch`](packaging/arch) (an AUR package is coming):

```sh
git clone https://github.com/Jerome-Cooper/desktop-pad && cd desktop-pad/packaging/arch
makepkg -si
systemctl --user enable --now desktop-pad
```

### Windows 10 / 11 (beta)

**[Download desktop-pad-setup.exe](https://github.com/Jerome-Cooper/desktop-pad/releases/latest/download/desktop-pad-setup.exe)**
and run it. No administrator rights are needed. It adds desktop-pad to the Start menu, starts it when you sign in
(you can untick that), and can be removed from *Settings → Apps*.

The installer is not code-signed yet, so Windows SmartScreen may say "Windows protected your PC": click
**More info → Run anyway**.

Prefer the command line? This does the same from **PowerShell**:

```powershell
irm https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.ps1 | iex
```

A portable zip (no install) is also on the [Releases page](https://github.com/Jerome-Cooper/desktop-pad/releases/latest).
Windows support is new: please [open an issue](https://github.com/Jerome-Cooper/desktop-pad/issues) if something
misbehaves.

---

## Controls

Buttons are shown as Xbox / PlayStation / Switch.

### On the desktop

| Control | What it does |
|---|---|
| Left stick | Move the mouse |
| Hold **LT** / **L2** / **ZL** | Slow, precise mouse |
| Right stick | Scroll (up/down and sideways) |
| **A** / **Cross** / **B** | Left click (hold to drag) |
| **B** / **Circle** / **A** | Right click |
| **X** / **Square** / **Y** | Enter |
| **Y** / **Triangle** / **X** | Escape |
| **LB** / **RB** (L1 / R1) | Back / Forward (browser, file manager) |
| D-pad | Arrow keys |
| Hold **RT** / **R2** / **ZR** | Window switcher (Alt+Tab); D-pad left/right picks a window |
| **Start** / **Options** / **+** | Start menu / app launcher |
| **Back** / **Share** / **−** | Task View / Overview |
| Click the **left stick** | Open the spiral keyboard |
| Click the **right stick** | Grid keyboard (Linux, if [gamepad-osk](https://github.com/0x90shell/gamepad-osk) is installed) |
| Hold **Home** / **Guide** / **PS** for 1 s | Turn desktop-pad off/on (for games) |

### Spiral keyboard

The key under your stick is green. **Spin the stick** to move along the spiral: keys ahead wind inward, keys
behind wind outward, and three turns go through every letter, number and symbol. The centre shows the text box you
are typing in, so you always see what you wrote.

| Control | What it does |
|---|---|
| Left stick | Point at / spin to a key |
| **A** / **Cross** | Type the green key (hold to repeat) |
| **X** / **Square** | Backspace |
| **Y** / **Triangle** | Space |
| **RT** / **R2** | Enter |
| Hold **LT** / **L2** | Shift |
| **RB** / **R1** | Caps lock |
| **LB** / **L1** | Jump one full turn |
| D-pad | Move the text cursor |
| Right stick / right-stick click | Mouse / click (to pick another text box) |
| **B** / **Circle** or left-stick click | Close |

<p align="center"><img src="docs/spiral.png" alt="The spiral keyboard" width="380"></p>

### Games

desktop-pad gets out of the way when you play: it pauses while a game is using the controller (Linux) or while a
fullscreen app is in front (Windows), and resumes afterwards. It also pauses while Steam's **Big Picture** is in
front, so there the controller is only a controller. You can always hold **Home / Guide / PS** for a second to
switch it off and on yourself.

---

## Supported controllers

Anything SDL knows, which is nearly every controller made, through SDL and the community
[SDL_GameControllerDB](https://github.com/mdqinc/SDL_GameControllerDB). Every release is tested on Linux with
emulated versions of these pads (same names, IDs and button codes as the real kernel drivers):

| Controller | Linux | Windows |
|---|---|---|
| Xbox 360, Xbox One, Xbox Series (USB and Bluetooth) | ✅ tested | via SDL/XInput |
| PlayStation 4 (DualShock 4), PlayStation 5 (DualSense) | ✅ tested | via SDL |
| Nintendo Switch Pro | ✅ tested | via SDL |
| 8BitDo Ultimate 2C (and other 8BitDo pads in the database) | ✅ tested | via SDL |
| Logitech F310 / F710 and other XInput pads | ✅ tested | via SDL/XInput |
| Unknown generic USB pads | ✅* | ✅* |

\* A pad SDL has never seen may have X and Y swapped; fix it with `[remap]` in the settings (below).

Buttons always work **by position**: the bottom face button clicks, whatever its label says.

---

## Settings

Create the settings file with `desktop-pad --write-config`, then edit it:

* Linux: `~/.config/desktop-pad/config.toml`
* Windows: `%APPDATA%\desktop-pad\config.toml`

```toml
mouse_speed = 1800       # pixels per second at full stick
scroll_speed = 14
swap_sticks = false      # true = right stick moves the mouse
overlay_scale = 1.0      # size of the spiral keyboard

[bindings]               # named by Xbox position: a = bottom, b = right, x = left, y = top
x = "enter"
y = "ctrl+w"             # any key combo, or "click:left" / "click:right" / "click:middle"

[remap]                  # for pads that come out swapped
x = "y"
y = "x"
```

Restart desktop-pad after changing settings (Linux: `systemctl --user restart desktop-pad`; Windows: sign out and in,
or end `desktop-pad.exe` in Task Manager and start it from the Start menu's Startup folder).

---

## Troubleshooting

**Nothing happens when I move the stick.**
Linux: check `journalctl --user -u desktop-pad -f` while you press buttons. If it says it cannot create the virtual
mouse, log out and back in once (the installer added a permission rule). Windows: see
`%LOCALAPPDATA%\desktop-pad\desktop-pad.log`.

**Steam moves my mouse too / buttons do two things.**
Steam's *Desktop Layout* also turns the controller into a mouse. Turn it off in Steam → Settings → Controller →
Desktop Layout (or close Steam).

**The spiral appears as a normal window (Linux).**
The overlay needs a compositor with *layer-shell* support: KDE Plasma, Sway, Hyprland, niri, Wayfire and most
wlroots desktops have it. GNOME and X11 sessions do not yet.

**The centre box does not show my text.**
It reads the text box through the accessibility interface. Restart apps that were already open before the first
run; a few apps (some games and terminals) do not expose their text, and then the box shows what you typed with the
spiral instead.

**Windows: typing does nothing in one program.**
Windows blocks input into programs running *as administrator*. Run that program normally.

**KDE Plasma's own "Game Controller" mouse mode.**
Plasma 6.6+ has a built-in controller mouse mode; it switches itself off while desktop-pad has the controller open,
so they do not fight.

---

## Uninstall

Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.sh | sh -s -- --uninstall
```

Windows: *Settings → Apps → desktop-pad → Uninstall* if you used the setup exe, or in PowerShell:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.ps1))) -Uninstall
```

Arch package: `sudo pacman -R desktop-pad`.

---

## How it works

* **Input:** [SDL2](https://libsdl.org) GameController API (through `ctypes`) plus the community controller database,
  so every pad reports the same standard layout. On Linux SDL reads the kernel drivers (`xpad`, `hid-playstation`,
  `hid-nintendo`, ...), never raw HID, so it does not fight Steam or games.
* **Output:** Linux creates a virtual mouse and keyboard with `uinput` (works under Wayland and X11). Windows uses
  `SendInput`, typing in Unicode so any keyboard layout works.
* **Overlay:** drawn with cairo. Linux: a GTK 4 [gtk4-layer-shell](https://github.com/wmww/gtk4-layer-shell) surface
  that never takes keyboard focus. Windows: a click-through, non-activating layered window.
* **Text preview:** AT-SPI on Linux, UI Automation on Windows.
* **Game detection:** Linux watches the controller device with inotify and checks which program opened it (and
  notices Steam Input's virtual pad). Steam always holds the controller, so its Big Picture window is found through
  X11/Xwayland instead. Windows looks for a fullscreen window in front.

## Development

```sh
git clone https://github.com/Jerome-Cooper/desktop-pad && cd desktop-pad
python3 -m desktop_pad                     # run from the source tree
python3 -m unittest discover -s tests      # logic tests (any OS)
python3 -m desktop_pad --selftest out.png  # SDL + rendering check
sudo python3 tools/emulate.py --check      # Linux: emulate Xbox/PS/Switch/8BitDo pads through SDL
sudo python3 tools/e2e_linux.py            # Linux: full run with emulated pads (desktop-pad must be running)
python3 tools/make_demo.py                 # regenerate docs/demo.gif
```

Pull requests welcome, especially reports from real controllers and from Windows.

### How this repository maintains itself

* **Issues** get a reply from Claude asking for any missing details. When the maintainer adds the `approved` label,
  Claude writes the fix and opens a pull request labelled `autofix`.
* **Every pull request** is tested on Linux and Windows (unit tests, self-test, Windows build and installer).
  `main` only accepts changes that pass.
* **Automatic pull requests** (`autofix`, Dependabot, the weekly controller-database refresh) merge themselves when
  the checks pass; anything touching the workflows waits for a human.
* **Releases** publish themselves when a merged change bumps the version: Windows installer, portable zip and Arch
  package.

## License

MIT, see [LICENSE](LICENSE). The bundled controller database is under the zlib license.
