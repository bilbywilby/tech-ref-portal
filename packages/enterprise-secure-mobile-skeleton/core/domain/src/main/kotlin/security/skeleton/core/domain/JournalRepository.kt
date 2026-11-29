package security.skeleton.core.domain

interface JournalRepository {
    suspend fun listEntries(): List<JournalEntry>
    suspend fun getEntry(id: String): JournalEntry?
    suspend fun upsertEntry(entry: JournalEntry)
    suspend fun deleteEntry(id: String)
}
