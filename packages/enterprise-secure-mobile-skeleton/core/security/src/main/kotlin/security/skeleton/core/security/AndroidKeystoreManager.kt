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
