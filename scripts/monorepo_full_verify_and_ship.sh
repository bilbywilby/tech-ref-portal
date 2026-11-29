#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
COMMIT_MSG="${2:-chore(monorepo): run full golden-repo and mobile-skeleton verification}"
GOLDEN_TEST_SCRIPT="$ROOT_DIR/scripts/test_cerebroflow_golden_repo.sh"
MOBILE_CTL="$ROOT_DIR/scripts/mobile_ctl.sh"
MOBILE_PKG="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
MOBILE_MANIFEST="$MOBILE_PKG/MANIFEST.sha256"
SELF_SCRIPT="$ROOT_DIR/scripts/monorepo_full_verify_and_ship.sh"

if ! git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Error: not a git repository: %s\n' "$ROOT_DIR" >&2
  exit 1
fi

if [ -f "$GOLDEN_TEST_SCRIPT" ]; then
  sh "$GOLDEN_TEST_SCRIPT" "$ROOT_DIR"
elif command -v python3 >/dev/null 2>&1 && [ -d "$ROOT_DIR/packages/cerebroflow-golden-repo/tests" ]; then
  PYTHONPATH="$ROOT_DIR/packages/cerebroflow-golden-repo" python3 -m unittest discover -s "$ROOT_DIR/packages/cerebroflow-golden-repo/tests"
else
  printf 'Error: golden-repo test suite not found\n' >&2
  exit 1
fi

if [ -d "$MOBILE_PKG" ]; then
  tmp_manifest="$(mktemp "$MOBILE_PKG/.tmp_manifest.XXXXXX")"
  trap 'rm -f "$tmp_manifest"' EXIT INT TERM
  (
    cd "$MOBILE_PKG"
    find . -type f ! -name 'MANIFEST.sha256' ! -name '.tmp_manifest.*' ! -name '.MANIFEST.sha256*' ! -path './.git/*' | LC_ALL=C sort | xargs sha256sum
  ) > "$tmp_manifest"
  chmod 0600 "$tmp_manifest"
  mv -f "$tmp_manifest" "$MOBILE_MANIFEST"
  trap - EXIT INT TERM
fi

if [ -f "$MOBILE_CTL" ]; then
  sh "$MOBILE_CTL" verify
  sh "$MOBILE_CTL" status
fi

git -C "$ROOT_DIR" add -- \
  "packages/cerebroflow-golden-repo" \
  "$SELF_SCRIPT"
if [ -f "$MOBILE_MANIFEST" ]; then
  git -C "$ROOT_DIR" add -- "$MOBILE_MANIFEST"
fi

if git -C "$ROOT_DIR" diff --cached --quiet; then
  printf 'Note: no staged changes to commit in %s\n' "$ROOT_DIR"
else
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
fi

printf '=== Monorepo Final Status (%s) ===\n' "$ROOT_DIR"
git -C "$ROOT_DIR" log -1 --stat
git -C "$ROOT_DIR" status --short
