package security.skeleton.core.ui

data class JournalUiState(
    val isLoading: Boolean = false,
    val selectedEntryId: String? = null,
    val errorMessage: String? = null
)
