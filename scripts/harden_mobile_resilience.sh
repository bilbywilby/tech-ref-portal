#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
VERIFY_SCRIPT="$ROOT_DIR/scripts/verify_mobile_skeleton.sh"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

SEC_KT_DIR="$PKG_DIR/core/security/src/main/kotlin/security/skeleton/core/security"
SEC_TEST_DIR="$PKG_DIR/core/security/src/test/kotlin/security/skeleton/core/security"
mkdir -p "$SEC_KT_DIR" "$SEC_TEST_DIR" "$ROOT_DIR/scripts"

cat << 'INNER' > "$SEC_KT_DIR/SecurityGuardResult.kt"
package security.skeleton.core.security

sealed interface SecurityGuardResult<out T> {
    data class Allowed<T>(val value: T) : SecurityGuardResult<T>
    data class Denied(val reason: String) : SecurityGuardResult<Nothing>
}

fun <T> evaluateIntegrityGuard(
    provider: KeystoreProvider,
    operationName: String,
    block: () -> T
): SecurityGuardResult<T> {
    if (!provider.verifyIntegrity()) {
        return SecurityGuardResult.Denied("Integrity check denied for $operationName")
    }
    return try {
        SecurityGuardResult.Allowed(block())
    } catch (ex: IllegalStateException) {
        SecurityGuardResult.Denied(ex.message ?: "Integrity state error during $operationName")
    }
}
INNER

cat << 'INNER' > "$SEC_TEST_DIR/SecurityGuardResultTest.kt"
package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

private class GuardOutcomeProvider(
    private val valid: Boolean
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
}

class SecurityGuardResultTest {

    @Test
    fun returnsAllowedWhenIntegrityPasses() {
        val result = evaluateIntegrityGuard(GuardOutcomeProvider(valid = true), "read_key") {
            "ok"
        }
        assertTrue(result is SecurityGuardResult.Allowed)
        assertEquals("ok", (result as SecurityGuardResult.Allowed).value)
    }

    @Test
    fun returnsDeniedWhenIntegrityFails() {
        val result = evaluateIntegrityGuard(GuardOutcomeProvider(valid = false), "read_key") {
            "unreachable"
        }
        assertTrue(result is SecurityGuardResult.Denied)
    }
}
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
