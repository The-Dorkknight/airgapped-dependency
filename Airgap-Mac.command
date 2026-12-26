#!/bin/sh
# Airgapped Dependency - double-click (or right-click > Open the first time) to open the web UI. Needs Python 3.8+ and pip.
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight). PolyForm Noncommercial 1.0.0. No warranty.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is missing. Opening the browser version instead, which does not need it."
  xdg-open docs/index.html 2>/dev/null || open docs/index.html; exit 0
fi
python3 -m pip --version >/dev/null 2>&1 || echo "Note: pip is missing, so nothing can be downloaded yet. Linux Mint: sudo apt install python3-pip"
exec python3 airgap.py gui "$@"
