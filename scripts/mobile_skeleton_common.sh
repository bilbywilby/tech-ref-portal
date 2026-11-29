#!/usr/bin/env sh
set -eu
umask 077

mobile_pkg_dir() {
  root_dir="${1:-$HOME/tech-ref-portal}"
  printf '%s/packages/enterprise-secure-mobile-skeleton\n' "$root_dir"
}

mobile_refresh_manifest() {
  pkg_dir="$1"
  if [ ! -d "$pkg_dir" ]; then
    printf 'Error: package directory missing: %s\n' "$pkg_dir" >&2
    return 1
  fi
  tmp_manifest="$(mktemp "$pkg_dir/.MANIFEST.sha256.XXXXXX")"
  (
    cd "$pkg_dir"
    find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
  )
  chmod 0600 "$tmp_manifest"
  mv -f "$tmp_manifest" "$pkg_dir/MANIFEST.sha256"
  printf 'Manifest updated (%s entries): %s/MANIFEST.sha256\n' "$(wc -l < "$pkg_dir/MANIFEST.sha256")" "$pkg_dir"
}

mobile_verify() {
  root_dir="${1:-$HOME/tech-ref-portal}"
  verify_script="$root_dir/scripts/verify_mobile_skeleton.sh"
  if [ ! -f "$verify_script" ]; then
    printf 'Error: missing verification script: %s\n' "$verify_script" >&2
    return 1
  fi

  if [ -z "${RUN_GRADLE:-}" ]; then
    if [ -n "${JAVA_HOME:-}" ] && [ -x "${JAVA_HOME}/bin/java" ] || command -v java >/dev/null 2>&1; then
      RUN_GRADLE=1
    else
      printf 'Info: no JVM detected in shell; running manifest-only verification (RUN_GRADLE=0)\n' >&2
      RUN_GRADLE=0
    fi
  fi

  export RUN_GRADLE
  sh "$verify_script" "$root_dir"
}
