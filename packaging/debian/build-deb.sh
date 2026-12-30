#!/usr/bin/env bash
# Builds dist/cat-cursor_VERSION-1_ARCH.deb from this checkout, for Debian 13, Ubuntu 25.04 and newer
# (and their relatives). Older releases have no PySide6: use install.sh there.
set -euo pipefail
src=$(cd "$(dirname "$0")/../.." && pwd)
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$src/linux/catcursor/__init__.py")
arch=$(dpkg --print-architecture)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
root=$tmp/cat-cursor

bash "$src/packaging/install-files.sh" "$root" /usr /usr/bin/python3
PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen CATCURSOR_DIR="$tmp/check" "$root/usr/share/cat-cursor/cat-cursor" --logictest > "$tmp/check.log" \
    || { cat "$tmp/check.log"; exit 1; }
tail -1 "$tmp/check.log"

mkdir -p "$root/DEBIAN" "$root/usr/share/doc/cat-cursor"
cp "$src/README.md" "$root/usr/share/doc/cat-cursor/"
cat > "$root/DEBIAN/control" <<CONTROL
Package: cat-cursor
Version: $version-1
Architecture: $arch
Maintainer: lyvielle <124524827+lyvielle@users.noreply.github.com>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets,
 python3-pyside6.qtnetwork, python3-pyside6.qtdbus, python3-pyside6.qtmultimedia, python3-evdev,
 qt6-wayland, layer-shell-qt, libgomp1, libc6
Recommends: wireplumber, python3-pyside6.qtopengl
Section: x11
Priority: optional
Homepage: https://github.com/lyvielle/cat-cursor-linux
Description: Animated character that chases your mouse pointer
 Cat Cursor puts an animated cat (or fox, bunny, bear, puppy, duck, superhero, emoji
 or your own picture) on your desktop that runs after your mouse pointer, plays
 with toys when you leave the mouse alone and reacts to clicks and scrolling.
 .
 Works on KDE Plasma, GNOME, Hyprland and other Wayland desktops, and on X11.
CONTROL
for script in postinst postrm; do
    printf '#!/bin/sh\nudevadm control --reload-rules >/dev/null 2>&1 || true\n' > "$root/DEBIAN/$script"
done
echo 'udevadm trigger --subsystem-match=input --action=change >/dev/null 2>&1 || true' >> "$root/DEBIAN/postinst"
chmod 755 "$root/DEBIAN/postinst" "$root/DEBIAN/postrm"

mkdir -p "$src/dist"
dpkg-deb --root-owner-group -Zxz --build "$root" "$src/dist/cat-cursor_${version}-1_${arch}.deb"
