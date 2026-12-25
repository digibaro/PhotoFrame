#!/bin/sh
# Start PhotoFrame. Does nothing when this copy is already running.
cd "$(dirname "$0")" || exit 1
if [ $# = 0 ] && ./stop.sh --check; then
  echo "PhotoFrame is already running."
  exit 0
fi
exec .venv/bin/python -m frame "$@"
