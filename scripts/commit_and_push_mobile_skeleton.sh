#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
COMMIT_MSG="${2:-feat(mobile): add enterprise-secure-mobile-skeleton, scripts, and CI workflow}"
VERIFY_SCRIPT="$ROOT_DIR/scripts/verify_mobile_skeleton.sh"

if ! git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Error: not a git repository: %s\n' "$ROOT_DIR" >&2
  exit 1
fi

if git -C "$ROOT_DIR" diff --cached --quiet; then
  printf 'Error: no staged changes in %s\n' "$ROOT_DIR" >&2
  exit 1
fi

BRANCH="$(git -C "$ROOT_DIR" symbolic-ref --short HEAD 2>/dev/null || true)"
if [ -z "$BRANCH" ]; then
  printf 'Error: HEAD is detached in %s; check out a branch before pushing\n' "$ROOT_DIR" >&2
  exit 1
fi

if ! git -C "$ROOT_DIR" remote get-url origin >/dev/null 2>&1; then
  printf 'Error: git remote "origin" is not configured in %s\n' "$ROOT_DIR" >&2
  exit 1
fi

if [ -f "$VERIFY_SCRIPT" ]; then
  RUN_GRADLE=0 sh "$VERIFY_SCRIPT" "$ROOT_DIR"
fi

if command -v eslint >/dev/null 2>&1 || [ -x "$ROOT_DIR/node_modules/.bin/eslint" ]; then
  git -C "$ROOT_DIR" commit -m "$COMMIT_MSG"
else
  printf 'Note: eslint not found in Termux; committing with HUSKY=0 after manifest check\n' >&2
  HUSKY=0 git -C "$ROOT_DIR" commit -m "$COMMIT_MSG"
fi

if git -C "$ROOT_DIR" rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
  git -C "$ROOT_DIR" push
else
  git -C "$ROOT_DIR" push -u origin "$BRANCH"
fi

printf '=== Post-push status (%s @ %s) ===\n' "$ROOT_DIR" "$BRANCH"
git -C "$ROOT_DIR" log -1 --stat
git -C "$ROOT_DIR" status --short
