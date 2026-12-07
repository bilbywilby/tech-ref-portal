package security.skeleton.feature.journal

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class JournalController(
    private val repository: JournalRepository
) {
    private val lock = ReentrantLock()

    suspend fun saveEntry(id: String, title: String, body: String): JournalEntry {
        val cleanId = lock.withLock {
            require(id.isNotBlank()) { "Entry id must not be blank" }
            id.trim()
        }
        val cleanTitle = lock.withLock {
            require(title.isNotBlank()) { "Entry title must not be blank" }
            title.trim()
        }
        val entry = JournalEntry(id = cleanId, title = cleanTitle, body = body)
        repository.upsert(entry)
        return entry
    }

    suspend fun entries(): List<JournalEntry> = repository.list()

    suspend fun removeEntry(id: String): Boolean {
        val cleanId = lock.withLock {
            require(id.isNotBlank()) { "Entry id must not be blank" }
            id.trim()
        }
        return repository.delete(cleanId)
    }
}
