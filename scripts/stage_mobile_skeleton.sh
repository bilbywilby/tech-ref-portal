#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_REL="packages/enterprise-secure-mobile-skeleton"
SCRIPTS_REL="scripts"
WORKFLOW_REL=".github/workflows/mobile-skeleton.yml"
VERIFY_SCRIPT="$ROOT_DIR/scripts/verify_mobile_skeleton.sh"

if [ ! -d "$ROOT_DIR/$PKG_REL" ]; then
  printf 'Error: package directory missing: %s\n' "$ROOT_DIR/$PKG_REL" >&2
  exit 1
fi

if ! git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Error: not a git repository: %s\n' "$ROOT_DIR" >&2
  exit 1
fi

if [ -x "$VERIFY_SCRIPT" ]; then
  RUN_GRADLE=0 sh "$VERIFY_SCRIPT" "$ROOT_DIR"
elif [ -f "$VERIFY_SCRIPT" ]; then
  RUN_GRADLE=0 sh "$VERIFY_SCRIPT" "$ROOT_DIR"
fi

printf '=== Pre-stage git status (%s) ===\n' "$ROOT_DIR"
git -C "$ROOT_DIR" status --short

git -C "$ROOT_DIR" add -- "$PKG_REL"
if [ -d "$ROOT_DIR/$SCRIPTS_REL" ]; then
  git -C "$ROOT_DIR" add -- "$SCRIPTS_REL"
fi
if [ -f "$ROOT_DIR/$WORKFLOW_REL" ]; then
  git -C "$ROOT_DIR" add -- "$WORKFLOW_REL"
fi

printf '=== Staged files ===\n'
git -C "$ROOT_DIR" diff --cached --name-status
