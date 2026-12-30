#!/bin/bash
# Run PhotoFrame under its own user "photoframe", from /opt/photoframe. See docs/service.md
#
#   sudo tools/install_service.sh            install, or bring this version there; settings and photos there stay
#   sudo tools/install_service.sh --remove   back to running it under your own account
set -euo pipefail
cd "$(dirname "$0")/.."
target=/opt/photoframe
user=photoframe
desktop=${SUDO_USER:-}
if [ "$(id -u)" != 0 ] || [ -z "$desktop" ] || [ "$desktop" = root ]; then
  echo "Run this with sudo from the account of the desktop." >&2
  exit 1
fi
as_frame() { (cd "$target" && runuser -u "$user" -- env HOME="$target" "$@"); }
as_desktop() { runuser -u "$desktop" -- env HOME="$(getent passwd "$desktop" | cut -d: -f6)" "$@"; }

if [ "${1:-}" = "--remove" ]; then
  systemctl disable --now photoframe.service || true
  rm -f /etc/systemd/system/photoframe.service /etc/polkit-1/rules.d/50-photoframe.rules /usr/local/bin/photoframe
  systemctl daemon-reload
  echo "The service is removed. ./start.sh runs PhotoFrame under your own account again."
  echo "Still there, with settings and photos: $target. To delete that too:"
  echo "  sudo userdel photoframe && sudo rm -r $target"
  exit 0
fi

[ -f .env ] && [ -f config.toml ] || { echo "Make config.toml and .env first; see docs/installation.md" >&2; exit 1; }
as_desktop ./stop.sh
systemctl stop photoframe.service 2>/dev/null || true

# The user: no password, no login, no sudo
id "$user" >/dev/null 2>&1 || useradd --system --user-group --home-dir "$target" --shell /usr/sbin/nologin "$user"
[ -d "$target" ] || install -d -o "$user" -g "$user" -m 755 "$target"

echo "Copying the program ..."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
chown "$desktop" "$work"
chmod 755 "$work"
as_frame rm -rf frame web docs tests tools service touch-repair
as_desktop bash -c 'git ls-files -z -co --exclude-standard | while IFS= read -r -d "" f; do [ -e "$f" ] && printf "%s\0" "$f"; done | tar -c --null -T -' \
  | as_frame tar -x --no-same-owner
# The history, so that Update works. It gets new versions without a key, so only from a public address
as_desktop git bundle create "$work/history" HEAD 2>/dev/null
address=$(as_desktop git remote get-url origin 2>/dev/null | sed -E 's#^(ssh://)?git@([^:/]+)[:/]#https://\2/#' || true)
as_frame git init -q -b main
as_frame git fetch -q "$work/history" HEAD
as_frame git update-ref refs/heads/main FETCH_HEAD
as_frame git reset -q
as_frame git remote remove origin 2>/dev/null || true
[ -z "$address" ] || as_frame git remote add origin "$address"

if [ ! -e "$target/data" ]; then
  echo "Copying settings, photos and lists ..."
  as_frame mkdir -m 700 data
  as_desktop tar -c -C data --exclude='./chromium' --exclude='./backup-before-*' --exclude='./config.toml.before-*' --exclude='./*.bundle' . \
    | as_frame tar -x --no-same-owner --no-overwrite-dir -C data
  as_desktop cat .env | as_frame sh -c 'umask 077; cat > .env'
  as_desktop cat config.toml | as_frame sh -c 'cat > config.toml'
  chown -h "$user:$(id -gn "$desktop")" "$target/config.toml"  # so that you can change it without sudo
  as_frame chmod 664 config.toml
fi

echo "Getting the Python packages ..."
[ -x "$target/.venv/bin/python" ] || as_frame python3 -m venv .venv
as_frame .venv/bin/pip install -q --disable-pip-version-check --upgrade "pip>=26.3.1"
as_frame .venv/bin/pip install -q -r requirements.txt

# These belong to root: PhotoFrame itself cannot change them
install -m 755 frame/browser.py /usr/local/bin/photoframe
install -m 644 service/photoframe.service /etc/systemd/system/photoframe.service
sed "s/DESKTOP_USER/$desktop/" service/50-photoframe.rules > /etc/polkit-1/rules.d/50-photoframe.rules
chmod 644 /etc/polkit-1/rules.d/50-photoframe.rules
systemctl daemon-reload
systemctl enable -q photoframe.service
echo "Ready. Start it with the icon on the desktop, or: ./start.sh"
