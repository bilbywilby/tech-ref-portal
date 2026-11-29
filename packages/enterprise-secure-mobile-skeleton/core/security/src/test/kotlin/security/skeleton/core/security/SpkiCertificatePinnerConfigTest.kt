package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class SpkiCertificatePinnerConfigTest {

    @Test
    fun validatesPinsAndResolvesMatchingHost() {
        val spec = SpkiPinSpec(
            hostPattern = "api.example.org",
            primarySha256Spki = "sha256/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
            backupSha256Spki = "sha256/BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=",
            requireTls13 = true
        )
        val config = SpkiCertificatePinnerConfig(listOf(spec))
        val validated = config.validate()

        assertEquals(1, validated.size)
        assertEquals(spec, config.pinForHost("API.EXAMPLE.ORG"))
        assertNull(config.pinForHost("unpinned.example.org"))
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsIdenticalPrimaryAndBackupPins() {
        val duplicatePin = "sha256/CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC="
        val config = SpkiCertificatePinnerConfig(
            listOf(
                SpkiPinSpec(
                    hostPattern = "api.example.org",
                    primarySha256Spki = duplicatePin,
                    backupSha256Spki = duplicatePin
                )
            )
        )
        config.validate()
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsPinMissingSha256Prefix() {
        val config = SpkiCertificatePinnerConfig(
            listOf(
                SpkiPinSpec(
                    hostPattern = "api.example.org",
                    primarySha256Spki = "invalid-pin",
                    backupSha256Spki = "sha256/DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD="
                )
            )
        )
        config.validate()
    }
}
