package security.skeleton.core.ui

import security.skeleton.core.domain.JournalEntry

data class JournalUiState(
    val entries: List<JournalEntry> = emptyList(),
    val draftTitle: String = "",
    val draftBody: String = "",
    val isLoading: Boolean = false,
    val selectedEntryId: String? = null,
    val errorMessage: String? = null
)
