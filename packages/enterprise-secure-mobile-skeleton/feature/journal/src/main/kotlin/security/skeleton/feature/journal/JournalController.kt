package security.skeleton.feature.journal

import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class JournalController(
    private val repository: JournalRepository
) {
    suspend fun loadEntries(): List<JournalEntry> = repository.listEntries()
    suspend fun saveEntry(entry: JournalEntry) = repository.upsertEntry(entry)
    suspend fun removeEntry(id: String) = repository.deleteEntry(id)
}
