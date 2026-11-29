package security.skeleton.core.security

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

private class ControllableKeystoreProvider(
    private var valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
    fun setValid(value: Boolean) {
        valid = value
    }
}

class AndroidKeystoreManagerTest {

    @Test
    fun wrapsStoresLoadsAndZeroizesSecretBuffers() {
        val provider = ControllableKeystoreProvider(valid = true)
        val manager = AndroidKeystoreManager(provider)
        val alias = manager.ensureWrappingKey("journal_wrap_key")
        assertEquals("journal_wrap_key", alias)

        val secret = byteArrayOf(1, 2, 3, 4, 5, 6, 7, 8)
        val expectedCopy = secret.copyOf()

        manager.storeWrappedSecret("db_key", secret)
        assertArrayEquals(ByteArray(8), secret)

        val loaded = manager.loadWrappedSecret("db_key")
        assertNotNull(loaded)
        assertArrayEquals(expectedCopy, loaded)

        manager.zeroize(loaded!!)
        assertArrayEquals(ByteArray(8), loaded)
    }

    @Test(expected = IllegalStateException::class)
    fun failsClosedWhenIntegrityCheckFails() {
        val provider = ControllableKeystoreProvider(valid = false)
        val manager = AndroidKeystoreManager(provider)
        manager.generateEphemeralPassphrase(32)
    }
}
