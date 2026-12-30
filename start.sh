#!/usr/bin/env sh
# Launch the local-only development workstation and open it in the default browser.
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  exec python3 start.py "$@"
fi
if command -v python >/dev/null 2>&1; then
  exec python start.py "$@"
fi
echo "Python 3 was not found. Install Python 3.9+ and run this script again." >&2
exit 1
