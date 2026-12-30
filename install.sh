#!/usr/bin/env bash
# Cat Cursor for Linux: installs what it needs from your distribution, then the app into /usr/local.
#   ./install.sh               install or update
#   ./install.sh --uninstall   remove it again (your settings stay in ~/.config/cat-cursor)
# Works from a checkout, or piped: curl -fsSL https://raw.githubusercontent.com/lyvielle/cat-cursor-linux/main/install.sh | bash
set -euo pipefail

REPO=https://github.com/lyvielle/cat-cursor-linux
PREFIX=/usr/local
APP=$PREFIX/share/cat-cursor
EXT=cat-cursor@lyvielle.github.io
UDEV=/etc/udev/rules.d/72-cat-cursor-pointer.rules

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mError:\033[0m %s\n' "$*" >&2; exit 1; }
SUDO=""
[ "$(id -u)" -eq 0 ] || SUDO=sudo

# Distribution packages. Debian/Ubuntu releases without PySide6 (Ubuntu 24.04, Mint 22, Debian 12) get it from PyPI.
PIP=0
install_dependencies() {
    if [ -e /run/ostree-booted ]; then
        die "Fedora Atomic, Bazzite and other image-based systems can't install into /usr this way.
Install the .rpm from $REPO/releases/latest with: rpm-ostree install ./cat-cursor-*.rpm"
    elif command -v pacman >/dev/null; then
        $SUDO pacman -S --needed --noconfirm python pyside6 python-evdev qt6-wayland qt6-multimedia layer-shell-qt gcc
    elif command -v dnf >/dev/null; then
        $SUDO dnf install -y python3 python3-pyside6 python3-evdev qt6-qtwayland qt6-qtmultimedia layer-shell-qt gcc libgomp
    elif command -v zypper >/dev/null; then
        $SUDO zypper --non-interactive install python3 python3-pyside6 python3-evdev qt6-wayland qt6-multimedia layer-shell-qt6 gcc
    elif command -v apt-get >/dev/null; then
        $SUDO apt-get update -q
        if apt-cache show python3-pyside6.qtwidgets >/dev/null 2>&1; then
            $SUDO apt-get install -y python3 python3-evdev qt6-wayland layer-shell-qt gcc libc6-dev libgomp1 \
                python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets python3-pyside6.qtnetwork \
                python3-pyside6.qtdbus python3-pyside6.qtmultimedia
            if apt-cache show python3-pyside6.qtopengl >/dev/null 2>&1; then
                $SUDO apt-get install -y python3-pyside6.qtopengl || say "QtOpenGL unavailable, using CPU rendering"
            fi
        else
            PIP=1  # the Qt that comes with PySide6 from PyPI needs these (most desktops have them already)
            $SUDO apt-get install -y python3 python3-venv python3-evdev gcc libc6-dev libgomp1 libglib2.0-0 \
                libgl1 libegl1 libdrm2 libfontconfig1 libfreetype6 libbrotli1 libdbus-1-3 libgssapi-krb5-2 \
                libpulse0 libva2 libva-drm2 libwayland-client0 libwayland-cursor0 libxkbcommon0 libxkbcommon-x11-0 \
                libx11-6 libx11-xcb1 libxext6 libxrandr2 libxcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
                libxcb-keysyms1 libxcb-randr0 libxcb-render0 libxcb-render-util0 libxcb-shape0 libxcb-shm0 \
                libxcb-sync1 libxcb-util1 libxcb-xfixes0 libxcb-xkb1
        fi
    else
        die "No apt, dnf, pacman or zypper here. Install Python 3.10+, PySide6, python-evdev, layer-shell-qt
and gcc yourself, then run this again with SKIP_PACKAGES=1."
    fi
}

uninstall() {
    say "Removing Cat Cursor"
    if [ -x "$APP/cat-cursor" ] && [ -n "$SUDO" ]; then
        "$APP/cat-cursor" --restore-cursor >/dev/null 2>&1 || true  # brings the normal arrow back if it was hidden
    fi
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/cat-cursor.desktop"
    $SUDO rm -rf "$APP" "$PREFIX/share/gnome-shell/extensions/$EXT"
    $SUDO rm -rf "$PREFIX/lib/cat-cursor"
    $SUDO rm -f "$PREFIX/bin/cat-cursor" "$PREFIX/share/applications/cat-cursor.desktop" \
        "$PREFIX/share/metainfo/cat-cursor.metainfo.xml" "$PREFIX"/share/icons/hicolor/*/apps/cat-cursor.png "$UDEV"
    $SUDO udevadm control --reload-rules 2>/dev/null || true
    say "Done. Your settings are still in ~/.config/cat-cursor, delete that folder to remove them too."
}

main() {
    if [ "${1:-}" = "--uninstall" ]; then
        uninstall
        return
    fi

    local src
    src=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)
    tmp=$(mktemp -d)  # global: the EXIT trap runs after main returns
    trap 'rm -rf "$tmp"' EXIT
    if [ ! -d "$src/linux/catcursor" ]; then  # piped from curl: fetch the rest
        say "Downloading Cat Cursor"
        curl -fsSL "$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$tmp"
        src=$(echo "$tmp"/cat-cursor-*)
    fi

    if [ "${SKIP_PACKAGES:-0}" != 1 ]; then
        say "Installing what Cat Cursor needs from your distribution"
        install_dependencies
    fi

    local py=/usr/bin/python3
    if [ "$PIP" = 1 ]; then
        say "Getting PySide6 from PyPI (your distribution doesn't have it yet)"
        $SUDO mkdir -p "$APP"
        [ -x "$APP/venv/bin/python3" ] || $SUDO python3 -m venv --system-site-packages "$APP/venv"
        $SUDO "$APP/venv/bin/pip" install --quiet --upgrade "PySide6-Essentials>=6.5" "PySide6-Addons>=6.5"
        py=$APP/venv/bin/python3
    fi
    "$py" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10 or newer is needed"; import PySide6.QtWidgets, PySide6.QtDBus, PySide6.QtNetwork, PySide6.QtMultimedia, evdev' \
        || die "Python, PySide6 or python-evdev is missing (see above)."

    say "Building the drawing library and the icons"
    bash "$src/packaging/install-files.sh" "$tmp/root" "$PREFIX" "$py"

    say "Installing into $PREFIX"
    $SUDO rm -rf "$APP/catcursor" "$APP/Sounds" "$APP/Languages" "$PREFIX/share/gnome-shell/extensions/$EXT"
    $SUDO cp -r --no-preserve=ownership "$tmp/root/." /
    $SUDO udevadm control --reload-rules 2>/dev/null || true
    $SUDO udevadm trigger --subsystem-match=input --action=change 2>/dev/null || true
    $SUDO gtk-update-icon-cache -q "$PREFIX/share/icons/hicolor" 2>/dev/null || true

    say "Cat Cursor is installed. Open it from your app menu, or run: cat-cursor"
    case "${XDG_CURRENT_DESKTOP:-}" in
        *GNOME*) echo "On GNOME, log out and back in once, so GNOME loads the small helper that tells the cat where your pointer is." ;;
    esac
}

main "$@"
