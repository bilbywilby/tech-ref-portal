package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AuditLoggerTest {
    @Test
    fun `appends non-blank events and returns immutable snapshot`() {
        val logger = AuditLogger()
        val first = logger.append("KEY_CREATED")
        assertTrue(first is SecurityGuardResult.Success)
        assertEquals(1, (first as SecurityGuardResult.Success).value)

        assertTrue(logger.append("   ") is SecurityGuardResult.Failure)
        assertEquals(listOf("KEY_CREATED"), logger.snapshot())
    }
}
