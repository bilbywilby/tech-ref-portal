package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AndroidKeystoreManagerTest {
    @Test
    fun `rejects blank or whitespace alias and enforces integrity`() {
        val provider = DefaultKeystoreProvider(
            integrityHealthy = true,
            aliases = setOf("sqlcipher_master_key")
        )
        val manager = AndroidKeystoreManager(provider)

        val valid = manager.requireValidAlias("sqlcipher_master_key")
        assertTrue(valid is SecurityGuardResult.Success)
        assertEquals("sqlcipher_master_key", (valid as SecurityGuardResult.Success).value)

        assertTrue(manager.requireValidAlias("  ").let { it is SecurityGuardResult.Failure })
        assertTrue(manager.requireValidAlias(" sqlcipher_master_key ").let { it is SecurityGuardResult.Failure })

        val degraded = AndroidKeystoreManager(
            DefaultKeystoreProvider(integrityHealthy = false, aliases = setOf("sqlcipher_master_key"))
        )
        assertTrue(degraded.requireValidAlias("sqlcipher_master_key") is SecurityGuardResult.Failure)
    }
}
