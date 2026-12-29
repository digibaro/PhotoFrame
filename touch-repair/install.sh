#!/bin/sh
# Installs the touchscreen repair and the log setting. Run with sudo; --remove undoes it.
set -e
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run: sudo $0 $*"; exit 1; }
LOGS=/etc/systemd/journald.conf.d/50-keep-logs.conf
DOC=/usr/local/share/doc/touch-repair
case "$1" in
--remove)
    systemctl disable touch-repair.service 2>/dev/null || true
    rm -f /etc/systemd/system/touch-repair.service /usr/local/sbin/touch-repair /etc/default/touch-repair "$LOGS" "$DOC/README.md"
    rmdir "$DOC" 2>/dev/null || true
    systemctl daemon-reload
    systemctl restart systemd-journald
    echo "Removed. Logs already kept stay in /var/log/journal."
    ;;
"")
    install -D -m 755 touch_repair.py /usr/local/sbin/touch-repair
    install -D -m 644 touch-repair.service /etc/systemd/system/touch-repair.service
    [ -e /etc/default/touch-repair ] || install -m 644 touch-repair.default /etc/default/touch-repair
    install -D -m 644 README.md "$DOC/README.md"
    if [ ! -e "$LOGS" ]; then
        # Older logs would be deleted by the limit of 100 MB: put them aside first.
        if [ "$(du -sm /var/log/journal 2>/dev/null | cut -f1)" -gt 90 ] 2>/dev/null; then
            old=/var/log/journal-before-$(date +%Y-%m-%d-%H%M%S)
            mkdir -m 755 "$old"
            mv /var/log/journal/* "$old"/
            echo "Older logs are now in $old"
        fi
        install -D -m 644 50-keep-logs.conf "$LOGS"
        mkdir -p /var/log/journal
        systemd-tmpfiles --create --prefix /var/log/journal
        systemctl restart systemd-journald
        journalctl --flush
    fi
    systemctl daemon-reload
    systemctl enable touch-repair.service
    echo "Installed. It runs at every boot; test it now with: sudo systemctl start touch-repair"
    ;;
*) echo "Use: sudo $0 [--remove]"; exit 1 ;;
esac
