package security.skeleton.core.domain

data class JournalEntry(
    val id: String,
    val title: String,
    val body: String,
    val createdAtEpochMs: Long
)
