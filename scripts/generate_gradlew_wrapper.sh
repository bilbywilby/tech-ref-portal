#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
WRAPPER_PROPS="$PKG_DIR/gradle/wrapper/gradle-wrapper.properties"
GRADLEW_PATH="$PKG_DIR/gradlew"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

mkdir -p "$PKG_DIR/gradle/wrapper"

if [ ! -f "$WRAPPER_PROPS" ]; then
  cat << 'INNER' > "$WRAPPER_PROPS"
distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\://services.gradle.org/distributions/gradle-8.9-bin.zip
networkTimeout=10000
validateDistributionUrl=true
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
INNER
fi

cat << 'INNER' > "$GRADLEW_PATH"
#!/usr/bin/env sh
set -eu

APP_HOME="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)"
PROPS_FILE="$APP_HOME/gradle/wrapper/gradle-wrapper.properties"
DIST_DIR_BASE="${GRADLE_USER_HOME:-$HOME/.gradle}/wrapper/dists"

if command -v gradle >/dev/null 2>&1; then
  exec gradle -p "$APP_HOME" "$@"
fi

if [ ! -f "$PROPS_FILE" ]; then
  printf 'Error: missing %s\n' "$PROPS_FILE" >&2
  exit 1
fi

DIST_URL="$(sed -n 's/^distributionUrl=//p' "$PROPS_FILE" | tr -d '\\' | head -n 1)"
if [ -z "$DIST_URL" ]; then
  printf 'Error: distributionUrl not found in %s\n' "$PROPS_FILE" >&2
  exit 1
fi

DIST_ZIP_NAME="$(basename "$DIST_URL")"
DIST_BASENAME="${DIST_ZIP_NAME%.zip}"
TARGET_HOME="$DIST_DIR_BASE/$DIST_BASENAME/wrapper-dist"
GRADLE_BIN="$TARGET_HOME/bin/gradle"

if [ ! -x "$GRADLE_BIN" ]; then
  if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
    printf 'Error: gradle not in PATH and neither curl nor wget is available\n' >&2
    exit 1
  fi
  if ! command -v unzip >/dev/null 2>&1; then
    printf 'Error: gradle not in PATH and unzip is not available\n' >&2
    exit 1
  fi

  TMP_WORK="$(mktemp -d "${TMPDIR:-/tmp}/gradlew.XXXXXX")"
  trap 'rm -rf "$TMP_WORK"' EXIT HUP INT TERM
  TMP_ZIP="$TMP_WORK/$DIST_ZIP_NAME"

  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$DIST_URL" -o "$TMP_ZIP"
  else
    wget -q -O "$TMP_ZIP" "$DIST_URL"
  fi

  mkdir -p "$TMP_WORK/extract"
  unzip -q "$TMP_ZIP" -d "$TMP_WORK/extract"
  UNPACKED_ROOT="$(find "$TMP_WORK/extract" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  if [ -z "$UNPACKED_ROOT" ] || [ ! -x "$UNPACKED_ROOT/bin/gradle" ]; then
    printf 'Error: unpacked Gradle distribution missing bin/gradle\n' >&2
    exit 1
  fi

  mkdir -p "$(dirname "$TARGET_HOME")"
  rm -rf "$TARGET_HOME"
  mv "$UNPACKED_ROOT" "$TARGET_HOME"
  chmod 0755 "$GRADLE_BIN"
  rm -rf "$TMP_WORK"
  trap - EXIT HUP INT TERM
fi

exec "$GRADLE_BIN" -p "$APP_HOME" "$@"
INNER

chmod 0755 "$GRADLEW_PATH"

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
