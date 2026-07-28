#!/usr/bin/env bash
# bootstrapper-og search engine starter (Linux)
#
# Run with:  bash bootstrapper-search-linux.sh
# The first run installs the search engine into ~/.bootstrapper-og (needs
# Python 3.11+ and takes a few minutes); later runs start in seconds. Keep the
# terminal open while searching; Ctrl+C to stop. Nothing leaves your computer.
#
# No root/sudo is required: everything is installed inside your own home
# folder. (The one exception is Debian/Ubuntu's python3-venv system package,
# which the script tells you about if it is missing.)

set -u

APP="${BOOTSTRAPPER_HOME:-$HOME/.bootstrapper-og}"
VENV="$APP/venv"
VPY="$VENV/bin/python"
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

# Reuse an existing install only if it is complete and importable.
if [ ! -x "$VPY" ] || ! "$VPY" -c 'import bootstrapper.service.local' >/dev/null 2>&1; then
  say "First-time setup: installing the search engine (a few minutes)..."
  say "Installing into: $VENV"
  "$PY" -m venv "$VENV"
  if [ ! -x "$VPY" ]; then
    say "Setup could not create its environment at:"
    say "  $VENV"
    say "On Debian/Ubuntu install the venv package first:  sudo apt install python3-venv"
    die "Or pick another folder: BOOTSTRAPPER_HOME=\"\$HOME/bootstrapper-engine\" bash \"$0\""
  fi
  "$VPY" -m pip install --upgrade pip --disable-pip-version-check >/dev/null 2>&1 || true
  if ! "$VPY" -m pip install --disable-pip-version-check "$PKG"; then
    say "Could not download and install the search engine."
    die "The environment was created, so this is usually the network: check your connection (or proxy) and re-run."
  fi
  "$VPY" -c 'import bootstrapper.service.local' >/dev/null 2>&1 ||
    die "The install finished but the engine could not be loaded. Delete $APP and re-run for a clean install."
fi

say "Search engine running at http://127.0.0.1:8011"
say "Go back to the web page — it connects automatically."
say "Keep this terminal open while searching; Ctrl+C to stop."
exec "$VPY" -m bootstrapper.service.local
