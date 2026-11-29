#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
RUN_GRADLE="${RUN_GRADLE:-1}"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

if [ ! -f "$PKG_DIR/MANIFEST.sha256" ]; then
  printf 'Error: MANIFEST.sha256 missing in %s\n' "$PKG_DIR" >&2
  exit 1
fi

leftover_tmp="$(find "$PKG_DIR" -maxdepth 2 -name '.MANIFEST.sha256.*' | wc -l | tr -d ' ')"
if [ "$leftover_tmp" != "0" ]; then
  printf 'Error: found %s leftover temporary manifest file(s) in %s\n' "$leftover_tmp" "$PKG_DIR" >&2
  exit 1
fi

if [ -e "$PKG_DIR/gradlew" ] && [ ! -x "$PKG_DIR/gradlew" ]; then
  printf 'Error: gradlew exists but is not executable: %s/gradlew\n' "$PKG_DIR" >&2
  exit 1
fi

(
  cd "$PKG_DIR"
  sha256sum -c MANIFEST.sha256
)

if [ "$RUN_GRADLE" = "0" ]; then
  printf 'Skipping Gradle execution (RUN_GRADLE=0)\n'
  exit 0
fi

if [ -x "$PKG_DIR/gradlew" ]; then
  GRADLE_BIN="$PKG_DIR/gradlew"
elif command -v gradle >/dev/null 2>&1; then
  GRADLE_BIN="$(command -v gradle)"
else
  printf 'Error: no executable gradlew or system gradle found\n' >&2
  exit 1
fi

(
  cd "$PKG_DIR"
  "$GRADLE_BIN" :app:testReleaseUnitTest --tests "*ArchitectureTest"
  "$GRADLE_BIN" :core:security:testReleaseUnitTest :core:data:testReleaseUnitTest :core:ui:testReleaseUnitTest :feature:journal:testReleaseUnitTest
)
