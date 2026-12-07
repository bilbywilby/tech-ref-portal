package security.skeleton.core.security

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

class AndroidKeystoreManager(
    private val provider: KeystoreProvider
) {
    private val lock = ReentrantLock()

    fun requireValidAlias(alias: String): SecurityGuardResult<String> = lock.withLock {
        val integrity = provider.verifyIntegrity()
        if (integrity is SecurityGuardResult.Failure) {
            return@withLock SecurityGuardResult.Failure(integrity.reason)
        }
        val trimmed = alias.trim()
        if (trimmed.isEmpty() || trimmed != alias) {
            return@withLock SecurityGuardResult.Failure("Key alias must be non-blank without surrounding whitespace")
        }
        if (!provider.hasAlias(trimmed)) {
            return@withLock SecurityGuardResult.Failure("Key alias not found: $trimmed")
        }
        SecurityGuardResult.Success(trimmed)
    }
}
