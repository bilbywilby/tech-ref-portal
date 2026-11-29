#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/cerebroflow-golden-repo"

if [ ! -d "$PKG_DIR/tests" ]; then
  printf 'Error: tests directory missing: %s\n' "$PKG_DIR/tests" >&2
  exit 1
fi

PYTHONPATH="$PKG_DIR" python3 -m unittest discover -s "$PKG_DIR/tests" -v
