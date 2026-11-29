package security.skeleton.core.data

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class EncryptedJournalRepository(
    private val databaseConfig: SqlCipherDatabaseConfig = SqlCipherDatabaseConfig(),
    private val keyAliasProvider: () -> String = { "journal_db_key" }
) : JournalRepository {
    private val lock = ReentrantLock()
    private val entries = LinkedHashMap<String, JournalEntry>()

    override fun upsert(entry: JournalEntry): JournalEntry = lock.withLock {
        require(entry.id.isNotBlank()) { "JournalEntry.id must not be blank" }
        require(entry.title.isNotBlank()) { "JournalEntry.title must not be blank" }
        databaseConfig.validateSession(keyAliasProvider())
        entries[entry.id] = entry
        entry
    }

    override fun findById(id: String): JournalEntry? = lock.withLock {
        if (id.isBlank()) return@withLock null
        databaseConfig.validateSession(keyAliasProvider())
        entries[id]
    }

    override fun listAll(): List<JournalEntry> = lock.withLock {
        databaseConfig.validateSession(keyAliasProvider())
        entries.values.toList()
    }

    override fun deleteById(id: String): Boolean = lock.withLock {
        if (id.isBlank()) return@withLock false
        databaseConfig.validateSession(keyAliasProvider())
        entries.remove(id) != null
    }
}
