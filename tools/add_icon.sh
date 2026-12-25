#!/bin/sh
# Put PhotoFrame on the desktop and in the menu of the Pi. Run it again after moving the folder.
# Undo:  tools/add_icon.sh --remove
here=$(cd "$(dirname "$0")/.." && pwd -P) || exit 1
menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications/photoframe.desktop"
icon="$(xdg-user-dir DESKTOP)/photoframe.desktop"
if [ "$1" = "--remove" ]; then
  rm -f "$menu" "$icon"
  echo "The icon is removed."
  exit 0
fi
mkdir -p "$(dirname "$menu")" "$(dirname "$icon")"
cat >"$menu" <<END
[Desktop Entry]
Type=Application
Name=PhotoFrame
Comment=Digital picture frame
Comment[nl]=Digitale fotolijst
Exec=/usr/bin/systemd-cat -t photoframe "$here/start.sh"
Icon=$here/web/icon.svg
Terminal=false
Categories=Graphics;
END
# A link to the menu entry, as the Pi makes them itself: that starts without a question.
# In one step, because the desktop reads the name as soon as the file appears.
cat >"$icon.new" <<END
[Desktop Entry]
Type=Link
Name=PhotoFrame
Icon=$here/web/icon.svg
URL=$menu
END
mv "$icon.new" "$icon"
echo "PhotoFrame is on the desktop and in the menu."
