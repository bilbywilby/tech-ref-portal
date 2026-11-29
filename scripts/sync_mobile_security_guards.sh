#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

SEC_KT_DIR="$PKG_DIR/core/security/src/main/kotlin/security/skeleton/core/security"
SEC_TEST_DIR="$PKG_DIR/core/security/src/test/kotlin/security/skeleton/core/security"

mkdir -p "$SEC_KT_DIR" "$SEC_TEST_DIR"

cat << 'INNER' > "$SEC_KT_DIR/AndroidKeystoreManager.kt"
package security.skeleton.core.security

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

class AndroidKeystoreManager(
    private val provider: KeystoreProvider = DefaultKeystoreProvider()
) {
    private val lock = ReentrantLock()
    private val provisionedAliases = LinkedHashSet<String>()

    fun ensureKeyAlias(alias: String): SecurityGuardResult<String> = lock.withLock {
        val trimmed = alias.trim()
        if (trimmed.isEmpty()) {
            return@withLock SecurityGuardResult.Failure("Keystore alias must not be blank")
        }
        if (!provider.verifyIntegrity()) {
            return@withLock SecurityGuardResult.Failure("Keystore integrity check failed")
        }
        val resolved = provider.getOrCreateAesKeyAlias(trimmed)
        if (resolved.isBlank()) {
            return@withLock SecurityGuardResult.Failure("Keystore returned blank alias")
        }
        provisionedAliases.add(resolved)
        SecurityGuardResult.Success(resolved)
    }

    fun hasProvisionedAlias(alias: String): Boolean = lock.withLock {
        provisionedAliases.contains(alias.trim())
    }
}
INNER

cat << 'INNER' > "$SEC_KT_DIR/SpkiCertificatePinnerConfig.kt"
package security.skeleton.core.security

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

class SpkiCertificatePinnerConfig(
    initialPins: Map<String, Set<String>> = emptyMap()
) {
    private val lock = ReentrantLock()
    private val pinsByHost = LinkedHashMap<String, LinkedHashSet<String>>()

    init {
        for ((host, pins) in initialPins) {
            for (pin in pins) {
                registerPinInternal(host, pin)
            }
        }
    }

    fun registerPin(host: String, sha256Pin: String): SecurityGuardResult<String> = lock.withLock {
        val normalizedHost = host.trim().lowercase()
        val normalizedPin = normalizePin(sha256Pin)
            ?: return@withLock SecurityGuardResult.Failure("Invalid SPKI SHA-256 pin format")
        if (normalizedHost.isEmpty()) {
            return@withLock SecurityGuardResult.Failure("Host must not be blank")
        }
        registerPinInternal(normalizedHost, normalizedPin)
        SecurityGuardResult.Success(normalizedPin)
    }

    fun verifyPin(host: String, candidatePin: String): Boolean = lock.withLock {
        val normalizedHost = host.trim().lowercase()
        val normalizedPin = normalizePin(candidatePin) ?: return@withLock false
        val hostPins = pinsByHost[normalizedHost] ?: return@withLock false
        hostPins.contains(normalizedPin)
    }

    fun pinsForHost(host: String): Set<String> = lock.withLock {
        pinsByHost[host.trim().lowercase()]?.toSet().orEmpty()
    }

    private fun registerPinInternal(normalizedHost: String, normalizedPin: String) {
        val bucket = pinsByHost.getOrPut(normalizedHost) { LinkedHashSet() }
        bucket.add(normalizedPin)
    }

    private fun normalizePin(raw: String): String? {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return null
        val base64Part = if (trimmed.startsWith("sha256/", ignoreCase = true)) {
            trimmed.substringAfter('/')
        } else {
            trimmed
        }.trim()
        if (base64Part.length < 40 || base64Part.length > 64) return null
        return "sha256/$base64Part"
    }
}
INNER

cat << 'INNER' > "$SEC_TEST_DIR/AndroidKeystoreManagerTest.kt"
package security.skeleton.core.security

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

private class GuardTestKeystoreProvider(
    private val healthy: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = healthy
}

class AndroidKeystoreManagerTest {

    @Test
    fun provisionsAliasWhenIntegrityPassesAndFailsClosedWhenBroken() {
        val healthyManager = AndroidKeystoreManager(GuardTestKeystoreProvider(healthy = true))
        val okResult = healthyManager.ensureKeyAlias("db_master_key")
        assertTrue(okResult is SecurityGuardResult.Success)
        assertEquals("db_master_key", (okResult as SecurityGuardResult.Success).value)
        assertTrue(healthyManager.hasProvisionedAlias("db_master_key"))

        val brokenManager = AndroidKeystoreManager(GuardTestKeystoreProvider(healthy = false))
        val failResult = brokenManager.ensureKeyAlias("db_master_key")
        assertTrue(failResult is SecurityGuardResult.Failure)
    }

    @Test
    fun serializesConcurrentAliasProvisioning() {
        val manager = AndroidKeystoreManager(GuardTestKeystoreProvider(healthy = true))
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..16).map { idx ->
                Callable {
                    manager.ensureKeyAlias("alias_$idx")
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertTrue(future.get() is SecurityGuardResult.Success)
            }
        } finally {
            pool.shutdown()
        }

        assertTrue(manager.hasProvisionedAlias("alias_1"))
        assertTrue(manager.hasProvisionedAlias("alias_16"))
    }
}
INNER

cat << 'INNER' > "$SEC_TEST_DIR/SpkiCertificatePinnerConfigTest.kt"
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
INNER

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
