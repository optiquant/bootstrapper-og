#!/usr/bin/env bash
# bootstrapper-og search engine starter (macOS)
#
# Double-click this file. The first run installs the search engine into
# ~/.bootstrapper-og (needs Python 3.11+ and takes a few minutes); later runs
# start in seconds. Keep the window open while searching; close it to stop.
# Nothing leaves your computer.
#
# No administrator rights are required: everything is installed inside your
# own home folder.
#
# If macOS says it can't verify the developer: right-click the file and
# choose "Open" the first time.

set -u

APP="${BOOTSTRAPPER_HOME:-$HOME/.bootstrapper-og}"
VENV="$APP/venv"
VPY="$VENV/bin/python"
PKG='bootstrapper-og[api] @ https://github.com/optiquant/bootstrapper-og/archive/refs/heads/main.zip'

say() { printf '\n  %s\n' "$*"; }
finish() { say "Press Enter to close."; read -r _; exit "${1:-1}"; }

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
  say "No admin rights are needed."
  open "https://www.python.org/downloads/" 2>/dev/null || true
  finish 1
fi

# Reuse an existing install only if it is complete and importable.
if [ ! -x "$VPY" ] || ! "$VPY" -c 'import bootstrapper.service.local' >/dev/null 2>&1; then
  say "First-time setup: installing the search engine (a few minutes)..."
  say "Installing into: $VENV"
  "$PY" -m venv "$VENV"
  if [ ! -x "$VPY" ]; then
    say "Setup could not create its environment at:"
    say "  $VENV"
    say "Pick another folder and try again, e.g.:"
    say "  BOOTSTRAPPER_HOME=\"\$HOME/bootstrapper-engine\" bash \"$0\""
    finish 1
  fi
  "$VPY" -m pip install --upgrade pip --disable-pip-version-check >/dev/null 2>&1 || true
  if ! "$VPY" -m pip install --disable-pip-version-check "$PKG"; then
    say "Could not download and install the search engine."
    say "The environment was created, so this is usually the network: check"
    say "your internet connection (or work proxy / VPN) and run this again."
    finish 1
  fi
  if ! "$VPY" -c 'import bootstrapper.service.local' >/dev/null 2>&1; then
    say "The install finished but the engine could not be loaded."
    say "Delete this folder and run the file again for a clean install:"
    say "  $APP"
    finish 1
  fi
fi

say "Search engine running at http://127.0.0.1:8011"
say "Go back to the web page — it connects automatically."
say "Keep this window open while searching; close it to stop."
exec "$VPY" -m bootstrapper.service.local
