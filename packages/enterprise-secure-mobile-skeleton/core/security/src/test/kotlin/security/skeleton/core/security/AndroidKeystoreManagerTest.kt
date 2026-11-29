package security.skeleton.core.security

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

private class GuardTestKeystoreProvider(
    private val healthy: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = healthy
}

class AndroidKeystoreManagerTest {

    @Test
    fun provisionsAliasWhenIntegrityPassesAndFailsClosedWhenBroken() {
        val healthyManager = AndroidKeystoreManager(GuardTestKeystoreProvider(healthy = true))
        val okResult = healthyManager.ensureKeyAlias("db_master_key")
        assertTrue(okResult is SecurityGuardResult.Success)
        assertEquals("db_master_key", (okResult as SecurityGuardResult.Success).value)
        assertTrue(healthyManager.hasProvisionedAlias("db_master_key"))

        val brokenManager = AndroidKeystoreManager(GuardTestKeystoreProvider(healthy = false))
        val failResult = brokenManager.ensureKeyAlias("db_master_key")
        assertTrue(failResult is SecurityGuardResult.Failure)
    }

    @Test
    fun serializesConcurrentAliasProvisioning() {
        val manager = AndroidKeystoreManager(GuardTestKeystoreProvider(healthy = true))
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..16).map { idx ->
                Callable {
                    manager.ensureKeyAlias("alias_$idx")
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertTrue(future.get() is SecurityGuardResult.Success)
            }
        } finally {
            pool.shutdown()
        }

        assertTrue(manager.hasProvisionedAlias("alias_1"))
        assertTrue(manager.hasProvisionedAlias("alias_16"))
    }
}
