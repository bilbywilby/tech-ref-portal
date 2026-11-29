#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

DATA_KT_DIR="$PKG_DIR/core/data/src/main/kotlin/security/skeleton/core/data"
DATA_TEST_DIR="$PKG_DIR/core/data/src/test/kotlin/security/skeleton/core/data"

mkdir -p "$DATA_KT_DIR" "$DATA_TEST_DIR"

cat << 'INNER' > "$DATA_KT_DIR/SqlCipherDatabaseConfig.kt"
package security.skeleton.core.data

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

data class SqlCipherDatabaseConfig(
    val dbName: String = "enterprise_journal.db",
    val cipherPageSize: Int = 4096,
    val requireWalMode: Boolean = true
) {
    private val lock = ReentrantLock()

    init {
        require(dbName.isNotBlank()) { "dbName must not be blank" }
        require(cipherPageSize >= 1024 && cipherPageSize <= 65536 && cipherPageSize % 512 == 0) {
            "cipherPageSize must be a 512-aligned value between 1024 and 65536"
        }
    }

    fun validateSession(keyAlias: String): String = lock.withLock {
        val normalizedAlias = keyAlias.trim()
        check(normalizedAlias.isNotEmpty()) { "SQLCipher session blocked: keyAlias must not be blank" }
        check(!normalizedAlias.any { it.isWhitespace() }) {
            "SQLCipher session blocked: keyAlias must not contain whitespace"
        }
        normalizedAlias
    }
}
INNER

cat << 'INNER' > "$DATA_TEST_DIR/SqlCipherSessionGuardTest.kt"
package security.skeleton.core.data

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Test

class SqlCipherSessionGuardTest {

    @Test
    fun validatesAndNormalizesActiveSessionKeyAlias() {
        val config = SqlCipherDatabaseConfig(dbName = "journal_vault.db", cipherPageSize = 4096)
        val alias = config.validateSession("  journal_wrap_key  ")
        assertEquals("journal_wrap_key", alias)
    }

    @Test(expected = IllegalStateException::class)
    fun blocksBlankKeyAliasFailClosed() {
        val config = SqlCipherDatabaseConfig()
        config.validateSession("   ")
    }

    @Test(expected = IllegalStateException::class)
    fun blocksKeyAliasContainingWhitespace() {
        val config = SqlCipherDatabaseConfig()
        config.validateSession("alias with spaces")
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsInvalidPageSizeOnConstruction() {
        SqlCipherDatabaseConfig(cipherPageSize = 256)
    }

    @Test
    fun serializesConcurrentSessionValidations() {
        val config = SqlCipherDatabaseConfig()
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..20).map { idx ->
                Callable {
                    config.validateSession("session_key_$idx")
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertEquals(true, future.get().startsWith("session_key_"))
            }
        } finally {
            pool.shutdown()
        }
    }
}
INNER

if [ -f "$SCRIPT_DIR/mobile_skeleton_common.sh" ]; then
  # shellcheck source=scripts/mobile_skeleton_common.sh
  . "$SCRIPT_DIR/mobile_skeleton_common.sh"
  mobile_refresh_manifest "$PKG_DIR"
else
  tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
  (
    cd "$PKG_DIR"
    find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
  )
  chmod 0600 "$tmp_manifest"
  mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
  printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
fi
