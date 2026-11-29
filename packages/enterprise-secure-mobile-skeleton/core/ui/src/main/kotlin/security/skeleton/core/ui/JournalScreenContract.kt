package security.skeleton.core.ui

data class JournalEntrySummary(
    val id: String,
    val title: String,
    val createdAtEpochMs: Long
)

data class JournalScreenState(
    val isLoading: Boolean = false,
    val entries: List<JournalEntrySummary> = emptyList(),
    val selectedEntryId: String? = null,
    val draftTitle: String = "",
    val draftBody: String = "",
    val errorMessage: String? = null
)

sealed interface JournalScreenEvent {
    data object RefreshRequested : JournalScreenEvent
    data class DraftTitleChanged(val value: String) : JournalScreenEvent
    data class DraftBodyChanged(val value: String) : JournalScreenEvent
    data object SaveDraftClicked : JournalScreenEvent
    data class EntrySelected(val entryId: String?) : JournalScreenEvent
    data class DeleteEntryRequested(val entryId: String) : JournalScreenEvent
    data object ErrorDismissed : JournalScreenEvent
}

fun reduceJournalScreenState(
    current: JournalScreenState,
    event: JournalScreenEvent
): JournalScreenState = when (event) {
    is JournalScreenEvent.RefreshRequested -> current.copy(
        isLoading = true,
        errorMessage = null
    )
    is JournalScreenEvent.DraftTitleChanged -> current.copy(
        draftTitle = event.value
    )
    is JournalScreenEvent.DraftBodyChanged -> current.copy(
        draftBody = event.value
    )
    is JournalScreenEvent.SaveDraftClicked -> current.copy(
        isLoading = true,
        errorMessage = null
    )
    is JournalScreenEvent.EntrySelected -> current.copy(
        selectedEntryId = event.entryId
    )
    is JournalScreenEvent.DeleteEntryRequested -> current.copy(
        isLoading = true,
        errorMessage = null
    )
    is JournalScreenEvent.ErrorDismissed -> current.copy(
        errorMessage = null
    )
}
