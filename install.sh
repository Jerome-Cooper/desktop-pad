#!/bin/sh
# desktop-pad installer for Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/Jerome-Cooper/desktop-pad/main/install.sh | sh -s -- --uninstall
#
# Installs system packages with your package manager (asks for your password
# once through sudo), puts desktop-pad in ~/.local/share/desktop-pad, adds a
# udev rule so it may create a virtual mouse/keyboard, and starts it at login
# as a systemd user service.
set -eu

REPO="Jerome-Cooper/desktop-pad"
REF="${DESKTOP_PAD_REF:-main}"
APP_DIR="$HOME/.local/share/desktop-pad"
BIN_DIR="$HOME/.local/bin"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
RAW="https://raw.githubusercontent.com/$REPO/$REF"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# Everything runs inside main(), called on the last line, so a partly
# downloaded script never runs and no command can read the rest of it from stdin.
main() {
    [ "$(id -u)" -ne 0 ] || die "run this as your normal user, not root (it uses sudo when needed)"
    command -v sudo >/dev/null || die "sudo is required"

    uninstall() {
        say "Stopping and removing desktop-pad"
        systemctl --user disable --now desktop-pad 2>/dev/null || true
        rm -f "$UNIT_DIR/desktop-pad.service" "$BIN_DIR/desktop-pad"
        rm -rf "$APP_DIR"
        systemctl --user daemon-reload 2>/dev/null || true
        sudo rm -f /etc/udev/rules.d/60-desktop-pad.rules /etc/modules-load.d/desktop-pad.conf
        sudo udevadm control --reload 2>/dev/null || true
        say "Removed. Your settings are kept in ${XDG_CONFIG_HOME:-$HOME/.config}/desktop-pad"
        exit 0
    }
    if [ "${1:-}" = "--uninstall" ]; then uninstall; fi

    # ------------------------------------------------------------------ packages
    install_pkgs() {
        if command -v pacman >/dev/null; then
            say "Installing packages with pacman"
            sudo pacman -S --needed --noconfirm python python-evdev python-gobject python-cairo \
                gtk4 gtk4-layer-shell sdl2 at-spi2-core libnotify
        elif command -v apt-get >/dev/null; then
            say "Installing packages with apt"
            sudo apt-get update -qq
            sudo apt-get install -y python3 python3-venv python3-evdev python3-gi python3-gi-cairo \
                python3-cairo gir1.2-gtk-4.0 gir1.2-atspi-2.0 libsdl2-2.0-0 libnotify-bin
            sudo apt-get install -y gir1.2-gtk4layershell-1.0 libgtk4-layer-shell0 2>/dev/null ||
                warn "gtk4-layer-shell is not packaged for this release: the spiral keyboard will show as a normal window"
        elif command -v dnf >/dev/null; then
            say "Installing packages with dnf"
            sudo dnf install -y python3 python3-evdev python3-gobject python3-cairo gtk4 \
                gtk4-layer-shell at-spi2-core libnotify
            sudo dnf install -y SDL2 2>/dev/null || sudo dnf install -y sdl2-compat
        elif command -v zypper >/dev/null; then
            say "Installing packages with zypper"
            sudo zypper --non-interactive install python3 python3-evdev python3-gobject python3-gobject-cairo \
                python3-pycairo typelib-1_0-Gtk-4_0 typelib-1_0-Atspi-2_0 libSDL2-2_0-0 libnotify-tools
            sudo zypper --non-interactive install typelib-1_0-Gtk4LayerShell-1_0 2>/dev/null ||
                warn "gtk4-layer-shell not found: the spiral keyboard will show as a normal window"
        else
            warn "unknown package manager: install Python 3, python-evdev, PyGObject, pycairo, GTK 4,"
            warn "gtk4-layer-shell, SDL2 and at-spi2-core yourself, then run this again"
        fi
    }
    install_pkgs

    # ------------------------------------------------------------------ app
    say "Installing desktop-pad into $APP_DIR"
    mkdir -p "$APP_DIR" "$BIN_DIR" "$UNIT_DIR"
    rm -rf "$APP_DIR/venv"
    python3 -m venv --system-site-packages "$APP_DIR/venv"
    "$APP_DIR/venv/bin/pip" install --quiet --upgrade \
        "desktop-pad @ https://github.com/$REPO/archive/$REF.tar.gz"
    ln -sf "$APP_DIR/venv/bin/desktop-pad" "$BIN_DIR/desktop-pad"

    # ------------------------------------------------------------------ permissions
    say "Allowing desktop-pad to create a virtual mouse and keyboard (udev rule)"
    sudo mkdir -p /etc/udev/rules.d /etc/modules-load.d
    curl -fsSL "$RAW/packaging/linux/60-desktop-pad.rules" | sudo tee /etc/udev/rules.d/60-desktop-pad.rules >/dev/null
    echo uinput | sudo tee /etc/modules-load.d/desktop-pad.conf >/dev/null
    sudo modprobe uinput || true
    sudo udevadm control --reload
    sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput || true
    sleep 1

    # ------------------------------------------------------------------ autostart
    say "Starting desktop-pad now and at every login"
    curl -fsSL "$RAW/packaging/linux/desktop-pad.service" |
        sed "s#^ExecStart=.*#ExecStart=$APP_DIR/venv/bin/desktop-pad#" > "$UNIT_DIR/desktop-pad.service"
    systemctl --user daemon-reload
    systemctl --user enable --now desktop-pad
    "$APP_DIR/venv/bin/desktop-pad" --write-config >/dev/null || true

    if ! "$APP_DIR/venv/bin/python" -c 'import gi; gi.require_version("Gtk4LayerShell", "1.0")' 2>/dev/null; then
        warn "gtk4-layer-shell is missing: typing works, but the spiral will be a normal window"
    fi
    case "${XDG_CURRENT_DESKTOP:-}" in
        *GNOME*) warn "GNOME has no layer-shell support yet: the spiral keyboard shows as a normal window" ;;
    esac

    say "Done! Turn on your controller:"
    echo "    left stick = mouse, right stick = scroll, A = click, B = right click"
    echo "    click the left stick (L3) for the spiral keyboard"
    echo "    hold Home / Guide / PS for 1 second to turn it off for games"
    echo "    settings: $(${BIN_DIR}/desktop-pad --config-path)"
    echo "    logs:     journalctl --user -u desktop-pad -f"
}

main "$@" </dev/null
