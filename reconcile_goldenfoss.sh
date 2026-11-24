#!/usr/bin/env bash
# ==============================================================================
# Goldenfoss Master Workspace Bootstrap & Git Reconciliation Script
# ==============================================================================
set -euo pipefail

REPO_DIR="$(pwd)"
TARGET_REPO="https://github.com/bilbywilby/Goldenfoss.git"

echo "[*] Target Directory: $REPO_DIR"

# 1. Initialize git repository if not already present
if [ ! -d ".git" ]; then
    echo "[*] Initializing git repository..."
    git init -b main
fi

# 2. Configure or update remote origin
if git remote get-url origin >/dev/null 2>&1; then
    echo "[*] Updating remote origin URL..."
    git remote set-url origin "$TARGET_REPO"
else
    echo "[*] Adding remote origin..."
    git remote add origin "$TARGET_REPO"
fi

# 3. Enforce strict .gitignore security rules
GITIGNORE_PATH="$REPO_DIR/.gitignore"
EXCLUSIONS=(
    ".env"
    ".env.*"
    "*.log"
    "*.tgz"
    "*.tar.gz"
    "*.xml"
    "github_deploy/"
    ".git-credentials"
    "__pycache__/"
    "node_modules/"
]

echo "[*] Enforcing .gitignore exclusions..."
if [ ! -f "$GITIGNORE_PATH" ]; then
    touch "$GITIGNORE_PATH"
fi

for ex in "${EXCLUSIONS[@]}"; do
    if ! grep -qxF "$ex" "$GITIGNORE_PATH"; then
        echo "$ex" >> "$GITIGNORE_PATH"
    fi
done

# 4. Stage all tracked and untracked changes (excluding ignored)
echo "[*] Staging files..."
git add -A

# 5. Commit changes if any exist
if git diff --cached --quiet; then
    echo "[*] No uncommitted changes found."
else
    TS=$(date +"%Y%m%d_%H%M%S")
    COMMIT_MSG="feat(fortress): reconcile workspace into Goldenfoss repository [$TS]"
    echo "[*] Committing changes: $COMMIT_MSG"
    git commit -m "$COMMIT_MSG"
fi

# 6. Fetch and rebase remote changes to avoid fast-forward rejection
echo "[*] Fetching remote history..."
git fetch origin main || true

if git show-ref --verify --quiet refs/remotes/origin/main; then
    echo "[*] Integrating remote changes via rebase..."
    git pull origin main --rebase
else
    echo "[*] Remote main branch not found; initial push required."
fi

# 7. Push to remote origin
echo "[*] Pushing to origin/main ($TARGET_REPO)..."
git push -u origin main

echo "[+] Repository successfully reconciled, integrated, and pushed."
