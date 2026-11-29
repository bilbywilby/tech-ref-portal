package security.skeleton.feature.journal

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class JournalController(
    private val repository: JournalRepository
) {
    private val lock = ReentrantLock()

    fun saveEntry(entry: JournalEntry): JournalEntry = lock.withLock {
        require(entry.id.isNotBlank()) { "JournalEntry.id must not be blank" }
        require(entry.title.isNotBlank()) { "JournalEntry.title must not be blank" }
        repository.upsert(entry)
    }

    fun loadEntry(id: String): JournalEntry? = lock.withLock {
        if (id.isBlank()) return@withLock null
        repository.findById(id)
    }

    fun listEntries(): List<JournalEntry> = lock.withLock {
        repository.listAll()
    }

    fun removeEntry(id: String): Boolean = lock.withLock {
        if (id.isBlank()) return@withLock false
        repository.deleteById(id)
    }
}
