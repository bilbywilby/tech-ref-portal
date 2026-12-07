#!/bin/sh
set -eu
umask 077

ACTION="${1:-verify}"
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PKG_DIR="$(CDPATH= cd -- "${SCRIPT_DIR}/.." && pwd)"
VERIFY_TMP="$(mktemp "${TMPDIR:-/data/data/com.termux/files/usr/tmp}/mobile_ctl_verify.XXXXXX")"
trap 'rm -f "$VERIFY_TMP"' EXIT

case "$ACTION" in
  verify)
    (
      cd "$PKG_DIR"
      test -f "MANIFEST.sha256"
      tr -d '\r' < "MANIFEST.sha256" > "$VERIFY_TMP"
      sha256sum -c --quiet "$VERIFY_TMP"
    )
    printf 'Verified mobile skeleton manifest in %s (RUN_GRADLE=%s)\n' "$PKG_DIR" "${RUN_GRADLE:-0}"
    ;;
  *)
    printf 'Unsupported action: %s\n' "$ACTION" >&2
    exit 1
    ;;
esac
