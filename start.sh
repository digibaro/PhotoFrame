#!/bin/sh
# Start PhotoFrame. Does nothing when it is already running.
cd "$(dirname "$0")" || exit 1
if [ $# = 0 ] && [ -x /usr/local/bin/photoframe ]; then  # it runs under its own user; see docs/service.md
  exec /usr/local/bin/photoframe
fi
if [ $# = 0 ] && ./stop.sh --check; then
  echo "PhotoFrame is already running."
  exit 0
fi
exec .venv/bin/python -m frame "$@"
