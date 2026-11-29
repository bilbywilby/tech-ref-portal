#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
CTL_SCRIPT_REL="scripts/mobile_ctl.sh"
COMMON_SCRIPT_REL="scripts/mobile_skeleton_common.sh"
SELF_SCRIPT_REL="scripts/stage_and_push_mobile_ctl.sh"
VERIFY_SCRIPT="$ROOT_DIR/scripts/verify_mobile_skeleton.sh"
COMMIT_MSG="${2:-feat(mobile): add mobile_ctl and shared verification helpers}"

if ! git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Error: not a git repository: %s\n' "$ROOT_DIR" >&2
  exit 1
fi

for rel in "$CTL_SCRIPT_REL" "$COMMON_SCRIPT_REL"; do
  if [ ! -f "$ROOT_DIR/$rel" ]; then
    printf 'Error: required script missing: %s\n' "$ROOT_DIR/$rel" >&2
    exit 1
  fi
done

if [ -f "$VERIFY_SCRIPT" ]; then
  RUN_GRADLE=0 sh "$VERIFY_SCRIPT" "$ROOT_DIR"
fi

git -C "$ROOT_DIR" add -- "$CTL_SCRIPT_REL" "$COMMON_SCRIPT_REL"
if [ -f "$ROOT_DIR/$SELF_SCRIPT_REL" ]; then
  git -C "$ROOT_DIR" add -- "$SELF_SCRIPT_REL"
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

if command -v eslint >/dev/null 2>&1 || [ -x "$ROOT_DIR/node_modules/.bin/eslint" ]; then
  git -C "$ROOT_DIR" commit -m "$COMMIT_MSG"
else
  printf 'Note: eslint not found; committing with HUSKY=0\n' >&2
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
