#!/usr/bin/env bash
# One-time setup (macOS / Linux): Python virtualenv + Playwright. Uses your installed Google Chrome,
# so no extra browser download is needed.
set -e
cd "$(dirname "$0")"

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "Python 3.9+ not found. See README > Prerequisites."; exit 1; }
echo "==> Using $($PY --version)"

if ! "$PY" -m venv .venv 2>/dev/null; then
  echo "Could not create a virtualenv. On Ubuntu/Debian run:  sudo apt install python3-venv   then re-run ./setup.sh"
  exit 1
fi
./.venv/bin/python -m pip install --quiet --upgrade pip
./.venv/bin/python -m pip install --quiet -r requirements.txt
chmod +x jobs

CHROME=""
for p in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
  [ -x "$p" ] && CHROME="$p" && break
done
if [ -z "$CHROME" ]; then
  for n in google-chrome google-chrome-stable chromium chromium-browser; do
    command -v "$n" >/dev/null 2>&1 && CHROME="$(command -v "$n")" && break
  done
fi
if [ -n "$CHROME" ]; then echo "==> Chrome found: $CHROME"
else echo "!!  Google Chrome not found. Install it (README > Prerequisites) before running ./jobs open"; fi

command -v rsync >/dev/null 2>&1 || echo "!!  rsync not found (needed by ./jobs auto). Ubuntu: sudo apt install -y rsync"
if [ "$(uname -s)" = Linux ] && [ -z "$DISPLAY$WAYLAND_DISPLAY" ]; then
  echo "!!  No desktop session detected (DISPLAY/WAYLAND_DISPLAY empty). Chrome needs one: run ./jobs from a terminal on the desktop."
fi
mkdir -p output/logs

echo
echo "Setup done. Next:"
echo "  ./jobs open 1             # first time: opens Chrome -> install Jobright + log in (one time)"
echo "  ./jobs fetch              # get jobs from the last 24h, split into batches of 30"
echo "  ./jobs auto --dry-run     # test the unattended mode without submitting"
echo "  ./jobs schedule 03:00     # run fetch + auto every night"
