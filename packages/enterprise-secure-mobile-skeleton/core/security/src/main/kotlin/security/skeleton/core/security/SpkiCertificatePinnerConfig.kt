package security.skeleton.core.security

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

class SpkiCertificatePinnerConfig {
    private val lock = ReentrantLock()
    private val pinsByHost = linkedMapOf<String, MutableSet<String>>()

    fun addPin(host: String, spkiPin: String): SecurityGuardResult<Unit> = lock.withLock {
        val normalizedHost = host.trim().lowercase()
        if (normalizedHost.isEmpty() || normalizedHost.any { it.isWhitespace() }) {
            return@withLock SecurityGuardResult.Failure("Invalid host for SPKI pin")
        }
        val normalizedPin = spkiPin.trim()
        if (!normalizedPin.startsWith("sha256/") || normalizedPin.length <= "sha256/".length) {
            return@withLock SecurityGuardResult.Failure("SPKI pin must use sha256/<base64> format")
        }
        val set = pinsByHost.getOrPut(normalizedHost) { linkedSetOf() }
        set.add(normalizedPin)
        SecurityGuardResult.Success(Unit)
    }

    fun pinsFor(host: String): Set<String> = lock.withLock {
        val normalizedHost = host.trim().lowercase()
        pinsByHost[normalizedHost]?.toSet() ?: emptySet()
    }
}
