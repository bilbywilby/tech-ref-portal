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

APP_KT_DIR="$PKG_DIR/app/src/main/kotlin/security/skeleton/app"
APP_TEST_KT_DIR="$PKG_DIR/app/src/test/kotlin/security/skeleton/app"

mkdir -p "$APP_KT_DIR" "$APP_TEST_KT_DIR"

cat << 'INNER' > "$APP_KT_DIR/SkeletonApplication.kt"
package security.skeleton.app

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.data.SqlCipherDatabaseConfig
import security.skeleton.core.security.AndroidKeystoreManager
import security.skeleton.core.security.AuditLogger
import security.skeleton.core.security.KeystoreProvider
import security.skeleton.core.security.SecurityGuardResult
import security.skeleton.core.security.SpkiCertificatePinnerConfig

class SkeletonApplication(
    private val keystoreProvider: KeystoreProvider,
    private val dbConfig: SqlCipherDatabaseConfig = SqlCipherDatabaseConfig(),
    private val initialPins: Map<String, Set<String>> = emptyMap(),
    private val keyAlias: String = "enterprise_journal_master_key"
) {
    private val lock = ReentrantLock()
    private var initialized: Boolean = false

    val keystoreManager: AndroidKeystoreManager = AndroidKeystoreManager(keystoreProvider)
    val auditLogger: AuditLogger = AuditLogger()
    val certificatePinner: SpkiCertificatePinnerConfig = SpkiCertificatePinnerConfig(initialPins)

    fun bootstrap(): SecurityGuardResult<String> = lock.withLock {
        if (initialized) {
            return@withLock SecurityGuardResult.Success(keyAlias.trim())
        }
        val aliasResult = keystoreManager.ensureKeyAlias(keyAlias)
        if (aliasResult is SecurityGuardResult.Failure) {
            return@withLock SecurityGuardResult.Failure(aliasResult.reason)
        }
        val activeAlias = (aliasResult as SecurityGuardResult.Success).value
        try {
            dbConfig.validateSession(activeAlias)
        } catch (ex: IllegalStateException) {
            return@withLock SecurityGuardResult.Failure(ex.message ?: "SQLCipher session guard failed")
        }
        auditLogger.append("APP_BOOTSTRAP:$activeAlias")
        initialized = true
        SecurityGuardResult.Success(activeAlias)
    }

    fun isInitialized(): Boolean = lock.withLock {
        initialized
    }
}
INNER

cat << 'INNER' > "$APP_TEST_KT_DIR/SkeletonApplicationTest.kt"
package security.skeleton.app

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.data.SqlCipherDatabaseConfig
import security.skeleton.core.security.KeystoreProvider
import security.skeleton.core.security.SecurityGuardResult

private class AppTestKeystoreProvider(
    private val healthy: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = healthy
}

class SkeletonApplicationTest {

    @Test
    fun bootstrapsOnceAndRecordsAuditEventWhenKeystoreIsHealthy() {
        val app = SkeletonApplication(
            keystoreProvider = AppTestKeystoreProvider(healthy = true),
            dbConfig = SqlCipherDatabaseConfig(dbName = "journal_app.db", cipherPageSize = 4096),
            keyAlias = "app_master_key"
        )
        assertFalse(app.isInitialized())

        val first = app.bootstrap()
        assertTrue(first is SecurityGuardResult.Success)
        assertEquals("app_master_key", (first as SecurityGuardResult.Success).value)
        assertTrue(app.isInitialized())

        val second = app.bootstrap()
        assertTrue(second is SecurityGuardResult.Success)
        assertEquals(1, app.auditLogger.entries().size)
    }

    @Test
    fun failsClosedWhenKeystoreIntegrityFails() {
        val app = SkeletonApplication(keystoreProvider = AppTestKeystoreProvider(healthy = false))
        val result = app.bootstrap()
        assertTrue(result is SecurityGuardResult.Failure)
        assertFalse(app.isInitialized())
        assertEquals(0, app.auditLogger.entries().size)
    }

    @Test
    fun serializesConcurrentBootstrapCalls() {
        val app = SkeletonApplication(keystoreProvider = AppTestKeystoreProvider(healthy = true))
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..12).map {
                Callable { app.bootstrap() }
            }
            for (future in pool.invokeAll(tasks)) {
                assertTrue(future.get() is SecurityGuardResult.Success)
            }
        } finally {
            pool.shutdown()
        }

        assertTrue(app.isInitialized())
        assertEquals(1, app.auditLogger.entries().size)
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
