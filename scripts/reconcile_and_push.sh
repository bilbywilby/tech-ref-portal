#!/usr/bin/env bash
# ==============================================================================
# XLean Fortress Reconcile & Push Script
# Purpose: Unpack archives, audit secrets, quarantine junk, stage clean files,
# and safely commit/push to github.com/bilbywilby/Goldenfoss.git
# ==============================================================================
set -euo pipefail
umask 077

TARGET_REPO="${TARGET_REPO:-https://github.com/bilbywilby/Goldenfoss.git}"
STAGE_DIR="${STAGE_DIR:-$HOME/goldenfoss-staging}"
LOG_DIR="${LOG_DIR:-$HOME/.audit_logs}"
TS="$(date +%Y%m%d_%H%M%S)"

printf '[1/5] Initializing Termux Environment Audit & Unpacking...\n'
for archive in \
  "$HOME/pixel-terminal-master.tgz" \
  "$HOME/animated-umbrella.tar.gz" \
  "$HOME/vid2gif-repo.tar.gz" \
  "$HOME/test-backup.tar.gz"
do
  if [ -f "$archive" ]; then
    case "$archive" in
      *.tar.gz) extract_dir="${archive%.tar.gz}" ;;
      *.tgz) extract_dir="${archive%.tgz}" ;;
      *) extract_dir="${archive%.*}" ;;
    esac
    printf 'Unpacking %s into %s...\n' "$archive" "$extract_dir"
    mkdir -p -m 0700 "$extract_dir"
    tar -xzf "$archive" -C "$extract_dir"
  fi
done

printf '[2/5] Running zero-leak audit engine...\n'
mkdir -p -m 0700 "$LOG_DIR"
if [ -f "$HOME/bin/home_audit.py" ]; then
  python3 "$HOME/bin/home_audit.py" --quarantine-junk --stage --stage-dir "$STAGE_DIR"
elif [ -f "$HOME/tech-ref-portal/home_audit.py" ]; then
  python3 "$HOME/tech-ref-portal/home_audit.py" --quarantine-junk --stage --stage-dir "$STAGE_DIR"
else
  printf 'Note: home_audit.py not found; creating staging directory %s\n' "$STAGE_DIR" >&2
  mkdir -p -m 0700 "$STAGE_DIR"
fi

printf '[3/5] Verifying Goldenfoss Target Repository...\n'
mkdir -p -m 0700 "$STAGE_DIR"
cd "$STAGE_DIR"
if [ ! -d ".git" ]; then
  git init -b main
fi
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$TARGET_REPO"
else
  git remote add origin "$TARGET_REPO"
fi

printf '[4/5] Enforcing Strict Security Exclusions...\n'
cat << 'GITIGNORE' > .gitignore
.env
.env.*
*.log
*.tgz
*.tar.gz
github_deploy/
.git-credentials
.pypirc
.npmrc
__pycache__/
*.py[cod]
node_modules/
GITIGNORE
chmod 0600 .gitignore

printf '[5/5] Preparing safe commit payload...\n'
git add -A
if git diff --cached --quiet; then
  printf 'Note: no new uncommitted changes found in staging.\n'
else
  BRANCH="$(git symbolic-ref --short HEAD 2>/dev/null || true)"
  if [ -z "$BRANCH" ]; then
    printf 'Error: HEAD is detached in %s; check out a branch before pushing\n' "$STAGE_DIR" >&2
    exit 1
  fi
  git commit -m "feat(fortress): reconcile home workspace into Goldenfoss repository [$TS]"
  printf 'Pushing to %s (%s)...\n' "$TARGET_REPO" "$BRANCH"
  git push -u origin "$BRANCH"
fi

printf 'Reconciliation and Push Complete.\n'
