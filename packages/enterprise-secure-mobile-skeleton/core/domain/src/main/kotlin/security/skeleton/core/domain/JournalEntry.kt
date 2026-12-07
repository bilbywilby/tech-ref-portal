package security.skeleton.core.domain

data class JournalEntry(
    val id: String,
    val title: String,
    val body: String
) {
    init {
        require(id.isNotBlank()) { "JournalEntry id must not be blank" }
        require(title.isNotBlank()) { "JournalEntry title must not be blank" }
    }
}
