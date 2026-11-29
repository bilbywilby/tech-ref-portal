package security.skeleton.core.data

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

data class SqlCipherDatabaseConfig(
    val dbName: String = "enterprise_journal.db",
    val cipherPageSize: Int = 4096,
    val requireWalMode: Boolean = true
) {
    private val lock = ReentrantLock()

    init {
        require(dbName.isNotBlank()) { "dbName must not be blank" }
        require(cipherPageSize >= 1024 && cipherPageSize <= 65536 && cipherPageSize % 512 == 0) {
            "cipherPageSize must be a 512-aligned value between 1024 and 65536"
        }
    }

    fun validateSession(keyAlias: String): String = lock.withLock {
        val normalizedAlias = keyAlias.trim()
        check(normalizedAlias.isNotEmpty()) { "SQLCipher session blocked: keyAlias must not be blank" }
        check(!normalizedAlias.any { it.isWhitespace() }) {
            "SQLCipher session blocked: keyAlias must not contain whitespace"
        }
        normalizedAlias
    }
}
