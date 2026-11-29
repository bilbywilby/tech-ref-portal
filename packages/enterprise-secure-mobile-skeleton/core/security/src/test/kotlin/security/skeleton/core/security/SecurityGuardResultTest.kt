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
