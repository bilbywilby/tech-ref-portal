package security.skeleton.core.data

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

data class SqlCipherDatabaseConfig(
    val databaseName: String,
    val keyAlias: String,
    val pageSizeBytes: Int = 4096
) {
    private val lock = ReentrantLock()

    init {
        require(databaseName.isNotBlank()) { "databaseName must not be blank" }
        require(keyAlias.isNotBlank() && keyAlias == keyAlias.trim()) {
            "keyAlias must be non-blank and free of leading/trailing whitespace"
        }
        require(pageSizeBytes >= 512 && pageSizeBytes % 512 == 0) {
            "pageSizeBytes must be a positive multiple of 512"
        }
    }

    fun validateSession(): Boolean = lock.withLock {
        databaseName.isNotBlank() &&
            keyAlias.isNotBlank() &&
            keyAlias == keyAlias.trim() &&
            pageSizeBytes >= 512 &&
            pageSizeBytes % 512 == 0
    }
}
