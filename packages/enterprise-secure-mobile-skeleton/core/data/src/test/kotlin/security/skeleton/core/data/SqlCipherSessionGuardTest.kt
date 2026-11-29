package security.skeleton.core.data

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test
import security.skeleton.core.security.KeystoreProvider

private class GuardTestKeystoreProvider(
    private val valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
}

class SqlCipherSessionGuardTest {

    @Test
    fun opensAndZeroizesEphemeralSessionKey() {
        val provider = GuardTestKeystoreProvider(valid = true)
        val config = SqlCipherDatabaseConfig(
            databaseName = "audit_journal.db",
            cipherPageSizeBytes = 4096,
            kdfIterations = 256000
        )
        val guard = SqlCipherSessionGuard(
            keystoreProvider = provider,
            config = config
        )

        assertEquals("audit_journal.db", guard.databaseName())
        val key = guard.openSessionKey("test_sqlcipher_alias")
        assertEquals(32, key.size)

        guard.closeSessionKey(key)
        assertArrayEquals(ByteArray(32), key)
    }

    @Test(expected = IllegalStateException::class)
    fun blocksSessionKeyWhenIntegrityInvalid() {
        val provider = GuardTestKeystoreProvider(valid = false)
        val guard = SqlCipherSessionGuard(keystoreProvider = provider)
        guard.openSessionKey()
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsWeakKdfIterationCount() {
        SqlCipherDatabaseConfig(kdfIterations = 1000)
    }
}
