#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
out=${1:-"$root/dist"}
mkdir -p "$out"
out=$(cd "$out" && pwd)
[[ $(dpkg --print-architecture) == amd64 ]] || { echo 'La construction cible Ubuntu amd64.' >&2; exit 1; }
stage=$(mktemp -d "${TMPDIR:-/tmp}/myselfieai-deb.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
chmod 755 "$stage"

application="$stage/opt/myselfieai/app"
vendor="$stage/opt/myselfieai/vendor"
install -d "$application" "$vendor" "$stage/DEBIAN"
# Exporter les seules sources engagées pour exclure les données locales et les configurations privées.
git -C "$root" archive HEAD myselfieai | tar -xf - -C "$application"
version=$(cd "$application" && python3 -c 'from myselfieai import __version__; print(__version__)')
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(rc[0-9]+)?$ ]] || exit 1
deb_version=${version/rc/\~rc}
python3 -m pip --disable-pip-version-check install --only-binary=:all: --no-compile \
  --target "$vendor" -r "$root/requirements.txt"

install -Dm755 "$root/linux/myselfieai" "$stage/usr/bin/myselfieai"
install -Dm755 "$root/linux/apply-update" "$stage/usr/lib/myselfieai/apply-update"
install -Dm755 "$root/linux/create-desktop-shortcut.sh" "$stage/usr/bin/myselfieai-desktop-shortcut"
install -Dm644 "$root/linux/MySelfieAI.desktop" "$stage/usr/share/applications/MySelfieAI.desktop"
icon="$stage/usr/share/icons/hicolor/256x256/apps/myselfieai.png"
mkdir -p "$(dirname "$icon")"
PYTHONPATH="$vendor" python3 -c 'from PIL import Image; import sys; Image.open(sys.argv[1]).save(sys.argv[2])' \
  "$application/myselfieai/assets/MySelfieAI.ico" "$icon"

cat > "$stage/DEBIAN/control" <<EOF
Package: myselfieai
Version: $deb_version
Architecture: amd64
Maintainer: MySelfieBooth <stephanefly@users.noreply.github.com>
Section: graphics
Priority: optional
Depends: python3 (>= 3.12), python3 (<< 3.13), python3-gphoto2, gphoto2, cups, cups-client, printer-driver-gutenprint, gnome-keyring, pkexec, dpkg-repack, xdg-user-dirs, libgl1, libegl1, libdbus-1-3, libglib2.0-0t64, libfontconfig1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-xinerama0, libxcb-xkb1
Description: Photobooth tactile MySelfieAI
 Capture Canon ou webcam, composition photo et impression DNP DS620.
EOF
dpkg-deb --root-owner-group -Zxz -z6 --build "$stage" "$out/MySelfieAI-Linux-amd64.deb"
