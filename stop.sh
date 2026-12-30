#!/bin/sh
# Stop PhotoFrame:  ./stop.sh     Only look whether it runs:  ./stop.sh --check
cd "$(dirname "$0")" || exit 1
if systemctl is-active -q photoframe.service 2>/dev/null; then  # it runs under its own user; see docs/service.md
  [ "$1" = "--check" ] && exit 0
  /usr/local/bin/photoframe stop && echo "PhotoFrame is stopped."
  exit
fi
here=$(pwd -P)
found=""
for pid in $(pgrep -u "$(id -u)" -f '^\.venv/bin/python -m frame$'); do  # only the copy in this folder
  [ "$(readlink "/proc/$pid/cwd")" = "$here" ] && found="$found $pid"
done
if [ "$1" = "--check" ]; then
  [ -n "$found" ]
  exit
fi
if [ -z "$found" ]; then
  echo "PhotoFrame is not running."
  exit 0
fi
kill $found
for _ in $(seq 50); do  # it also closes its browser, which can take some seconds
  sleep 0.5
  kill -0 $found 2>/dev/null || { echo "PhotoFrame is stopped."; exit 0; }
done
echo "PhotoFrame does not stop. Process:$found" >&2
exit 1
