#!/usr/bin/env python3
"""Atomic project initialization: database schema, logging setup, git hooks."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

PROJECT_HOME = Path.home() / "tech-ref-portal"
CACHE_DIR = Path.home() / ".cache" / "tech-ref-portal"
LOG_DIR = PROJECT_HOME / "logs"
DB_PATH = CACHE_DIR / "telemetry.db"

SQL_SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    path TEXT NOT NULL,
    level TEXT,
    status TEXT,
    message TEXT
);
CREATE INDEX IF NOT EXISTS idx_logs_status_time ON logs(status, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_logs_path ON logs(path);
CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    battery_pct INTEGER,
    battery_status TEXT,
    cpu_load REAL,
    memory_mb INTEGER
);
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
INSERT OR IGNORE INTO schema_version (version) VALUES (1);
"""

GIT_HOOK = r"""#!/bin/bash
set -e
PROJECT_HOME="${HOME}/tech-ref-portal"
LOG_DIR="${PROJECT_HOME}/logs"
THRESHOLD=$((5 * 1024 * 1024))
for logfile in "${LOG_DIR}"/*.log 2>/dev/null; do
    [ -f "$logfile" ] || continue
    size=$(stat -c%s "$logfile")
    if [ "$size" -gt "$THRESHOLD" ]; then
        echo "❌ Pre-commit failed: $logfile is $((size / 1024 / 1024)) MiB (max 5 MiB)"
        exit 1
    fi
done
echo "✓ Pre-commit check passed"
exit 0
"""

METADATA_JSON = """{
    "project": "tech-ref-portal",
    "initialized_at": "%s",
    "db_path": "%s",
    "log_dir": "%s",
    "termux_api_required": true,
    "features": [
        "async_battery_telemetry",
        "sysfs_fallback",
        "log_rotation_5mb",
        "sqlite_wal_mode"
    ]
}
"""

def init_database() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.executescript(SQL_SCHEMA)
    print(f"✓ Database initialized: {DB_PATH}")

def init_directories() -> None:
    for path in [LOG_DIR, CACHE_DIR, PROJECT_HOME / "scripts"]:
        path.mkdir(parents=True, exist_ok=True)
    print(f"✓ Directories created successfully.")

def init_git_hook() -> None:
    git_dir = PROJECT_HOME / ".git" / "hooks"
    hook_path = git_dir / "pre-commit"
    if (PROJECT_HOME / ".git").exists():
        git_dir.mkdir(parents=True, exist_ok=True)
        hook_path.write_text(GIT_HOOK)
        hook_path.chmod(0o755)
        print(f"✓ Git hook installed: {hook_path}")
    else:
        print("⚠ .git not found; skipping git hook installation")

def init_metadata() -> None:
    meta = METADATA_JSON % (
        datetime.now(timezone.utc).isoformat(),
        str(DB_PATH),
        str(LOG_DIR)
    )
    meta_path = CACHE_DIR / "portal_state.json"
    meta_path.write_text(meta)
    print(f"✓ Metadata written: {meta_path}")

def main() -> None:
    try:
        init_directories()
        init_database()
        init_git_hook()
        init_metadata()
        print("✓ Portal initialization complete.")
    except Exception as e:
        print(f"✗ Initialization failed: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
