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
