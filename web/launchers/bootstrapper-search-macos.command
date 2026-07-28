#!/usr/bin/env bash
# bootstrapper-og search engine starter (macOS)
#
# Double-click this file. The first run installs the search engine into
# ~/.bootstrapper-og (needs Python 3.11+ and takes a few minutes); later runs
# start in seconds. Keep the window open while searching; close it to stop.
# Nothing leaves your computer.
#
# If macOS says it can't verify the developer: right-click the file and
# choose "Open" the first time.

set -u

APP="${BOOTSTRAPPER_HOME:-$HOME/.bootstrapper-og}"
VENV="$APP/venv"
PKG='bootstrapper-og[api] @ https://github.com/optiquant/bootstrapper-og/archive/refs/heads/main.zip'

say() { printf '\n  %s\n' "$*"; }
die() { say "$*"; say "Press Enter to close."; read -r _; exit 1; }

PY=""
for c in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$c" >/dev/null 2>&1 &&
     "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"
    break
  fi
done
if [ -z "$PY" ]; then
  say "Python 3.11 or newer is required and was not found."
  say "Opening the download page — install it, then run this file again."
  open "https://www.python.org/downloads/" 2>/dev/null || true
  die "Python not found."
fi

if [ ! -x "$VENV/bin/bootstrapper-search" ]; then
  say "First-time setup: installing the search engine (a few minutes)..."
  "$PY" -m venv "$VENV" || die "Could not create the environment."
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
  "$VENV/bin/python" -m pip install "$PKG" ||
    die "Install failed — check your internet connection and run this file again."
fi

say "Search engine running at http://127.0.0.1:8011"
say "Go back to the web page — it connects automatically."
say "Keep this window open while searching; close it to stop."
exec "$VENV/bin/bootstrapper-search"
