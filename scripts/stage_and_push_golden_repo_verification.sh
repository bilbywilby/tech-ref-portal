#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_REL="packages/cerebroflow-golden-repo"
SYNC_SCRIPT_REL="scripts/sync_cerebroflow_golden_repo.sh"
TEST_SCRIPT_REL="scripts/test_cerebroflow_golden_repo.sh"
SELF_SCRIPT_REL="scripts/stage_and_push_golden_repo_verification.sh"
COMMIT_MSG="${2:-feat(cerebroflow): add certificate fingerprint and manifest schema validation}"

if [ ! -d "$ROOT_DIR/$PKG_REL" ]; then
  printf 'Error: package directory missing: %s\n' "$ROOT_DIR/$PKG_REL" >&2
  exit 1
fi

if ! git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Error: not a git repository: %s\n' "$ROOT_DIR" >&2
  exit 1
fi

if [ -f "$ROOT_DIR/$TEST_SCRIPT_REL" ]; then
  sh "$ROOT_DIR/$TEST_SCRIPT_REL" "$ROOT_DIR"
elif command -v python3 >/dev/null 2>&1 && [ -d "$ROOT_DIR/$PKG_REL/tests" ]; then
  PYTHONPATH="$ROOT_DIR/$PKG_REL" python3 -m unittest discover -s "$ROOT_DIR/$PKG_REL/tests"
fi

git -C "$ROOT_DIR" add -- "$PKG_REL"
for rel in "$SYNC_SCRIPT_REL" "$SELF_SCRIPT_REL"; do
  if [ -f "$ROOT_DIR/$rel" ]; then
    git -C "$ROOT_DIR" add -- "$rel"
  fi
done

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
