package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SpkiCertificatePinnerConfigTest {
    @Test
    fun `normalizes host casing and validates sha256 pin prefix`() {
        val pinner = SpkiCertificatePinnerConfig()
        val pin = "sha256/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        assertTrue(pinner.addPin("API.Example.ORG", pin) is SecurityGuardResult.Success)
        assertEquals(setOf(pin), pinner.pinsFor("api.example.org"))

        assertTrue(pinner.addPin("api.example.org", "md5/bad") is SecurityGuardResult.Failure)
    }
}
