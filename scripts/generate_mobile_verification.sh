#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
WRAPPER_DIR="$PKG_DIR/gradle/wrapper"
VERIFY_SCRIPT="$ROOT_DIR/scripts/verify_mobile_skeleton.sh"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

mkdir -p "$WRAPPER_DIR" "$ROOT_DIR/scripts"

cat << 'INNER' > "$WRAPPER_DIR/gradle-wrapper.properties"
distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\://services.gradle.org/distributions/gradle-8.9-bin.zip
networkTimeout=10000
validateDistributionUrl=true
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
INNER

cat << 'INNER' > "$VERIFY_SCRIPT"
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
  "$GRADLE_BIN" :core:data:testReleaseUnitTest :feature:journal:testReleaseUnitTest
)
INNER

chmod 0700 "$VERIFY_SCRIPT"

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
