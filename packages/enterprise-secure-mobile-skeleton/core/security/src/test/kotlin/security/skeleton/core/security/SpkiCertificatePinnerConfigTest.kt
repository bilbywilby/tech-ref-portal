package security.skeleton.core.security

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SpkiCertificatePinnerConfigTest {

    private val validPinA = "sha256/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    private val validPinB = "sha256/BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB="

    @Test
    fun registersAndVerifiesNormalizedSpkiPins() {
        val config = SpkiCertificatePinnerConfig()
        val reg = config.registerPin("API.EXAMPLE.COM", validPinA)
        assertTrue(reg is SecurityGuardResult.Success)
        assertTrue(config.verifyPin("api.example.com", validPinA))
        assertFalse(config.verifyPin("api.example.com", validPinB))
        assertEquals(setOf(validPinA), config.pinsForHost("api.example.com"))
    }

    @Test
    fun rejectsBlankHostOrMalformedPin() {
        val config = SpkiCertificatePinnerConfig()
        assertTrue(config.registerPin("", validPinA) is SecurityGuardResult.Failure)
        assertTrue(config.registerPin("api.example.com", "bad-pin") is SecurityGuardResult.Failure)
    }

    @Test
    fun serializesConcurrentPinRegistration() {
        val config = SpkiCertificatePinnerConfig()
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..12).map { idx ->
                val suffix = idx.toString().padStart(2, '0')
                val pin = "sha256/CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC${suffix}="
                Callable {
                    config.registerPin("pin-$idx.example.org", pin)
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertTrue(future.get() is SecurityGuardResult.Success)
            }
        } finally {
            pool.shutdown()
        }

        assertTrue(config.verifyPin("pin-12.example.org", "sha256/CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC12="))
    }
}
