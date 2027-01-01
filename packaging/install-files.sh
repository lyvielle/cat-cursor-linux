#!/usr/bin/env bash
# Builds Cat Cursor and lays out its files under DESTDIR, for install.sh and every package:
#   packaging/install-files.sh DESTDIR [PREFIX=/usr] [PYTHON=/usr/bin/python3]
# Needs gcc with OpenMP, and Python with PySide6 to draw the icons.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1  # running the app to draw the icons must not leave build paths in __pycache__
src=$(cd "$(dirname "$0")/.." && pwd)
dest=$1
prefix=${2:-/usr}
py=${3:-/usr/bin/python3}
app=$dest$prefix/share/cat-cursor
ext=cat-cursor@lyvielle.github.io
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$app" "$dest$prefix/bin" "$dest$prefix/lib/cat-cursor"
cp -r "$src/linux/catcursor" "$src/Sounds" "$src/Languages" "$app/"
rm -rf "$app/catcursor/__pycache__" "$app/catcursor/_catshader.so"
sed "1s|.*|#!$py|" "$src/linux/cat-cursor" > "$app/cat-cursor"
chmod 755 "$app/cat-cursor"
ln -sf ../share/cat-cursor/cat-cursor "$dest$prefix/bin/cat-cursor"

# Native fallback renderer, Wayland idle detection, and cursor capture
gcc ${CFLAGS:--O2} ${LDFLAGS:-} -O3 -fopenmp -shared -fPIC \
    "$src/linux/catcursor/_shader.c" "$src/linux/catcursor/_wlidle.c" "$src/linux/catcursor/_wlcursor.c" \
    -lm -ldl -lpthread -o "$dest$prefix/lib/cat-cursor/_catshader.so"

for sz in 48 128 256 512; do
    QT_QPA_PLATFORM=offscreen CATCURSOR_DIR="$tmp" "$py" "$app/cat-cursor" --icon $sz "$tmp/$sz.png" >/dev/null
    install -Dm644 "$tmp/$sz.png" "$dest$prefix/share/icons/hicolor/${sz}x${sz}/apps/cat-cursor.png"
done

install -Dm644 "$src/packaging/cat-cursor.desktop" "$dest$prefix/share/applications/cat-cursor.desktop"
install -Dm644 "$src/packaging/cat-cursor.metainfo.xml" "$dest$prefix/share/metainfo/cat-cursor.metainfo.xml"
# GNOME on Wayland tells apps nothing about the pointer: this extension tells the cat where it is
mkdir -p "$dest$prefix/share/gnome-shell/extensions"
cp -r "$src/gnome/$ext" "$dest$prefix/share/gnome-shell/extensions/"
# Mouse and touchpad only, never keyboards: lets the cat react to clicks and scrolling on Wayland.
# udev reads /usr/lib for packages and /etc for everything else.
udev=$dest$([ "$prefix" = /usr ] && echo /usr/lib || echo /etc)/udev/rules.d
install -Dm644 "$src/packaging/72-cat-cursor-pointer.rules" "$udev/72-cat-cursor-pointer.rules"
