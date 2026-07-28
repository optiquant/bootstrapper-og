#!/usr/bin/env bash
# bootstrapper-og search engine starter (Linux)
#
# Run with:  bash bootstrapper-search-linux.sh
# The first run installs the search engine into ~/.bootstrapper-og (needs
# Python 3.11+ and takes a few minutes); later runs start in seconds. Keep the
# terminal open while searching; Ctrl+C to stop. Nothing leaves your computer.

set -u

APP="${BOOTSTRAPPER_HOME:-$HOME/.bootstrapper-og}"
VENV="$APP/venv"
PKG='bootstrapper-og[api] @ https://github.com/optiquant/bootstrapper-og/archive/refs/heads/main.zip'

say() { printf '\n  %s\n' "$*"; }
die() { say "$*"; exit 1; }

PY=""
for c in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$c" >/dev/null 2>&1 &&
     "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"
    break
  fi
done
[ -n "$PY" ] || die "Python 3.11+ is required — install it from https://www.python.org/downloads/ (or your package manager) and re-run."

if [ ! -x "$VENV/bin/bootstrapper-search" ]; then
  say "First-time setup: installing the search engine (a few minutes)..."
  "$PY" -m venv "$VENV" ||
    die "Could not create a virtual environment. On Debian/Ubuntu: sudo apt install python3-venv, then re-run."
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
  "$VENV/bin/python" -m pip install "$PKG" ||
    die "Install failed — check your internet connection and re-run."
fi

say "Search engine running at http://127.0.0.1:8011"
say "Go back to the web page — it connects automatically."
say "Keep this terminal open while searching; Ctrl+C to stop."
exec "$VENV/bin/bootstrapper-search"
