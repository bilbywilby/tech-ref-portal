package security.skeleton.core.domain

interface JournalRepository {
    fun upsert(entry: JournalEntry): JournalEntry
    fun findById(id: String): JournalEntry?
    fun listAll(): List<JournalEntry>
    fun deleteById(id: String): Boolean
}
