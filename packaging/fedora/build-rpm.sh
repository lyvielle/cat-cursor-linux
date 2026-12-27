#!/usr/bin/env bash
# Builds the RPM into dist/ from this checkout, on Fedora or openSUSE (needs rpm-build, gcc and python3-pyside6).
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/linux/catcursor/__init__.py")
top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
mkdir -p "$top/SOURCES" "$root/dist"
# The same tarball GitHub serves for the tag, made from the files here
tar -C "$root/.." --transform "s|^$(basename "$root")|cat-cursor-linux-$version|" \
    --exclude=.git --exclude=dist --exclude=__pycache__ --exclude=_catshader.so \
    -czf "$top/SOURCES/cat-cursor-$version.tar.gz" "$(basename "$root")"
rpmbuild --define "_topdir $top" -bb "$root/packaging/fedora/cat-cursor.spec"
find "$top/RPMS" -name '*.rpm' -exec cp -v {} "$root/dist/" \;
