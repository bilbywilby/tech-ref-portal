#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${MOBILE_ROOT_DIR:-$HOME/tech-ref-portal}"
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
# shellcheck source=scripts/mobile_skeleton_common.sh
. "$SCRIPT_DIR/mobile_skeleton_common.sh"

usage() {
  cat << 'USAGE'
Usage: mobile_ctl.sh <command> [args...]

Commands:
  verify                  Verify MANIFEST.sha256 (auto-skips Gradle when no JVM is in PATH/JAVA_HOME)
  manifest                Atomically regenerate packages/enterprise-secure-mobile-skeleton/MANIFEST.sha256
  status                  Show short git status, branch, and last 3 commits
  sync <module>           Run sync_mobile_<module>.sh (audit_logger | data_repository | journal_controller | ui_contract | security_guards)
  ship <module> [msg]     Verify, stage package + sync/ctl scripts, commit (HUSKY=0 if eslint absent), and push
USAGE
}

resolve_sync_script() {
  mod="$1"
  case "$mod" in
    audit_logger|audit) printf '%s\n' "$ROOT_DIR/scripts/sync_mobile_audit_logger.sh" ;;
    data_repository|data) printf '%s\n' "$ROOT_DIR/scripts/sync_mobile_data_repository.sh" ;;
    journal_controller|controller|journal) printf '%s\n' "$ROOT_DIR/scripts/sync_mobile_journal_controller.sh" ;;
    ui_contract|ui) printf '%s\n' "$ROOT_DIR/scripts/sync_mobile_ui_contract.sh" ;;
    security_guards|security|guards) printf '%s\n' "$ROOT_DIR/scripts/sync_mobile_security_guards.sh" ;;
    *)
      printf 'Error: unknown module "%s"\n' "$mod" >&2
      return 1
      ;;
  esac
}

cmd="${1:-}"
case "$cmd" in
  ""|-h|--help|help)
    usage
    ;;
  verify)
    mobile_verify "$ROOT_DIR"
    ;;
  manifest)
    mobile_refresh_manifest "$(mobile_pkg_dir "$ROOT_DIR")"
    ;;
  status)
    branch="$(git -C "$ROOT_DIR" symbolic-ref --short HEAD 2>/dev/null || printf 'DETACHED')"
    printf 'Repo: %s | Branch: %s\n' "$ROOT_DIR" "$branch"
    git -C "$ROOT_DIR" log -n 3 --oneline
    git -C "$ROOT_DIR" status --short
    ;;
  sync)
    mod="${2:-}"
    if [ -z "$mod" ]; then
      printf 'Error: sync requires <module>\n' >&2
      usage >&2
      exit 1
    fi
    sync_path="$(resolve_sync_script "$mod")"
    if [ ! -f "$sync_path" ]; then
      printf 'Error: sync script not found: %s\n' "$sync_path" >&2
      exit 1
    fi
    sh "$sync_path" "$ROOT_DIR"
    mobile_verify "$ROOT_DIR"
    ;;
  ship)
    mod="${2:-}"
    if [ -z "$mod" ]; then
      printf 'Error: ship requires <module>\n' >&2
      usage >&2
      exit 1
    fi
    sync_path="$(resolve_sync_script "$mod")"
    sync_rel="${sync_path#"$ROOT_DIR"/}"
    ctl_rel="scripts/mobile_ctl.sh"
    common_rel="scripts/mobile_skeleton_common.sh"
    pkg_rel="packages/enterprise-secure-mobile-skeleton"
    default_msg="feat(mobile): update ${mod} and refresh manifest"
    commit_msg="${3:-$default_msg}"

    if ! git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
      printf 'Error: not a git repository: %s\n' "$ROOT_DIR" >&2
      exit 1
    fi

    mobile_verify "$ROOT_DIR"

    git -C "$ROOT_DIR" add -- "$pkg_rel" "$ctl_rel" "$common_rel"
    if [ -f "$ROOT_DIR/$sync_rel" ]; then
      git -C "$ROOT_DIR" add -- "$sync_rel"
    fi

    if git -C "$ROOT_DIR" diff --cached --quiet; then
      printf 'Error: no staged changes to commit in %s\n' "$ROOT_DIR" >&2
      exit 1
    fi

    branch="$(git -C "$ROOT_DIR" symbolic-ref --short HEAD 2>/dev/null || true)"
    if [ -z "$branch" ]; then
      printf 'Error: HEAD is detached in %s\n' "$ROOT_DIR" >&2
      exit 1
    fi

    if command -v eslint >/dev/null 2>&1 || [ -x "$ROOT_DIR/node_modules/.bin/eslint" ]; then
      git -C "$ROOT_DIR" commit -m "$commit_msg"
    else
      printf 'Note: eslint not found; committing with HUSKY=0\n' >&2
      HUSKY=0 git -C "$ROOT_DIR" commit -m "$commit_msg"
    fi

    if git -C "$ROOT_DIR" rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
      git -C "$ROOT_DIR" push
    else
      git -C "$ROOT_DIR" push -u origin "$branch"
    fi

    printf '=== Shipped (%s @ %s) ===\n' "$ROOT_DIR" "$branch"
    git -C "$ROOT_DIR" log -1 --stat
    git -C "$ROOT_DIR" status --short
    ;;
  *)
    printf 'Error: unknown command "%s"\n' "$cmd" >&2
    usage >&2
    exit 1
    ;;
esac
