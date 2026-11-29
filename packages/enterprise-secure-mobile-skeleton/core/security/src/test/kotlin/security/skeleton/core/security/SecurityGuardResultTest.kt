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
    fun returnsSuccessWhenIntegrityPasses() {
        val result = evaluateIntegrityGuard(GuardOutcomeProvider(valid = true), "read_key") {
            "ok"
        }
        assertTrue(result is SecurityGuardResult.Success)
        assertEquals("ok", (result as SecurityGuardResult.Success).value)
    }

    @Test
    fun returnsFailureWhenIntegrityFails() {
        val result = evaluateIntegrityGuard(GuardOutcomeProvider(valid = false), "read_key") {
            "unreachable"
        }
        assertTrue(result is SecurityGuardResult.Failure)
        assertEquals("Integrity check failed for read_key", (result as SecurityGuardResult.Failure).reason)
    }
}
