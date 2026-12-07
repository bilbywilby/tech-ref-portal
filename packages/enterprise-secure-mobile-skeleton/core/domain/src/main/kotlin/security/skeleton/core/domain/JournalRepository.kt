package security.skeleton.core.domain

interface JournalRepository {
    suspend fun list(): List<JournalEntry>
    suspend fun get(id: String): JournalEntry?
    suspend fun upsert(entry: JournalEntry)
    suspend fun delete(id: String): Boolean
}
