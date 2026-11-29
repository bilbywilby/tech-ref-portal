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
        assertEquals(1, app.auditLogger.snapshot().size)
    }

    @Test
    fun failsClosedWhenKeystoreIntegrityFails() {
        val app = SkeletonApplication(keystoreProvider = AppTestKeystoreProvider(healthy = false))
        val result = app.bootstrap()
        assertTrue(result is SecurityGuardResult.Failure)
        assertFalse(app.isInitialized())
        assertEquals(0, app.auditLogger.snapshot().size)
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
        assertEquals(1, app.auditLogger.snapshot().size)
    }
}
