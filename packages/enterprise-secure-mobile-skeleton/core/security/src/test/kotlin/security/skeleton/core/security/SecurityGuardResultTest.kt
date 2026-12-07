package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Test

class SecurityGuardResultTest {
    @Test
    fun `success carries value and failure carries reason`() {
        val ok: SecurityGuardResult<String> = SecurityGuardResult.Success("token")
        val fail: SecurityGuardResult<String> = SecurityGuardResult.Failure("denied")

        assertEquals("token", (ok as SecurityGuardResult.Success).value)
        assertEquals("denied", (fail as SecurityGuardResult.Failure).reason)
    }
}
