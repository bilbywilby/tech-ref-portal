package security.skeleton.core.security

import java.security.SecureRandom
import java.util.concurrent.ConcurrentHashMap

class AndroidKeystoreManager(
    private val provider: KeystoreProvider = DefaultKeystoreProvider()
) {
    private val wrappedKeyStore = ConcurrentHashMap<String, ByteArray>()

    fun ensureWrappingKey(alias: String): String {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        return provider.getOrCreateAesKeyAlias(alias)
    }

    fun generateEphemeralPassphrase(lengthBytes: Int = 32): ByteArray {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        require(lengthBytes >= 16) { "Passphrase entropy must be at least 16 bytes" }
        val bytes = ByteArray(lengthBytes)
        SecureRandom().nextBytes(bytes)
        return bytes
    }

    fun storeWrappedSecret(alias: String, secret: ByteArray) {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        wrappedKeyStore[alias] = secret.copyOf()
        secret.fill(0)
    }

    fun loadWrappedSecret(alias: String): ByteArray? {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        return wrappedKeyStore[alias]?.copyOf()
    }

    fun zeroize(buffer: ByteArray) {
        buffer.fill(0)
    }
}
