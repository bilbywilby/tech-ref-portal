package security.skeleton.core.data

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository
import security.skeleton.core.security.KeystoreProvider
import security.skeleton.core.security.SecurityGuardResult

class EncryptedJournalRepository(
    private val keystoreProvider: KeystoreProvider,
    private val config: SqlCipherDatabaseConfig
) : JournalRepository {
    private val lock = ReentrantLock()
    private val store = linkedMapOf<String, JournalEntry>()

    private fun ensureGuarded(): Unit = lock.withLock {
        check(config.validateSession()) { "Invalid SQLCipher session configuration" }
        val integrity = keystoreProvider.verifyIntegrity()
        if (integrity is SecurityGuardResult.Failure) {
            throw IllegalStateException("Integrity check failed: ${integrity.reason}")
        }
    }

    override suspend fun list(): List<JournalEntry> {
        ensureGuarded()
        return lock.withLock { store.values.toList() }
    }

    override suspend fun get(id: String): JournalEntry? {
        ensureGuarded()
        return lock.withLock { store[id] }
    }

    override suspend fun upsert(entry: JournalEntry) {
        ensureGuarded()
        lock.withLock { store[entry.id] = entry }
    }

    override suspend fun delete(id: String): Boolean {
        ensureGuarded()
        return lock.withLock { store.remove(id) != null }
    }
}
