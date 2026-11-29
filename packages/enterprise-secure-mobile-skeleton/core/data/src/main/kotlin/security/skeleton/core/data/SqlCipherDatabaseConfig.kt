package security.skeleton.core.data

import security.skeleton.core.security.AndroidKeystoreManager
import security.skeleton.core.security.KeystoreProvider

data class SqlCipherDatabaseConfig(
    val databaseName: String = "enterprise_journal.db",
    val cipherPageSizeBytes: Int = 4096,
    val kdfIterations: Int = 256000
) {
    init {
        require(databaseName.isNotBlank()) { "Database name must not be blank" }
        require(cipherPageSizeBytes in listOf(512, 1024, 2048, 4096, 8192, 16384, 32768, 65536)) {
            "Unsupported SQLCipher page size: $cipherPageSizeBytes"
        }
        require(kdfIterations >= 64000) { "KDF iterations too low for enterprise security" }
    }
}

class SqlCipherSessionGuard(
    private val keystoreProvider: KeystoreProvider,
    private val keystoreManager: AndroidKeystoreManager = AndroidKeystoreManager(keystoreProvider),
    private val config: SqlCipherDatabaseConfig = SqlCipherDatabaseConfig()
) {
    fun openSessionKey(keyAlias: String = "journal_sqlcipher_key"): ByteArray {
        check(keystoreProvider.verifyIntegrity()) { "Security integrity check failed before opening database" }
        keystoreManager.ensureWrappingKey(keyAlias)
        return keystoreManager.generateEphemeralPassphrase(32)
    }

    fun closeSessionKey(keyMaterial: ByteArray) {
        keystoreManager.zeroize(keyMaterial)
    }

    fun databaseName(): String = config.databaseName
}
