package security.skeleton.core.ui

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry

sealed interface JournalUiEvent {
    data class EntryDraftChanged(val title: String, val body: String) : JournalUiEvent
    data class EntrySaved(val entry: JournalEntry) : JournalUiEvent
    data class EntryDeleted(val entryId: String) : JournalUiEvent
    data class ErrorRaised(val message: String) : JournalUiEvent
    data object ErrorCleared : JournalUiEvent
}

class JournalScreenStateHolder(
    initialState: JournalUiState = JournalUiState()
) {
    private val lock = ReentrantLock()
    private var state: JournalUiState = initialState

    fun currentState(): JournalUiState = lock.withLock {
        state
    }

    fun reduce(event: JournalUiEvent): JournalUiState = lock.withLock {
        state = when (event) {
            is JournalUiEvent.EntryDraftChanged -> {
                state.copy(
                    draftTitle = event.title,
                    draftBody = event.body,
                    errorMessage = null
                )
            }
            is JournalUiEvent.EntrySaved -> {
                require(event.entry.id.isNotBlank()) { "JournalEntry.id must not be blank" }
                require(event.entry.title.isNotBlank()) { "JournalEntry.title must not be blank" }
                val updated = state.entries.filterNot { it.id == event.entry.id } + event.entry
                state.copy(
                    entries = updated,
                    draftTitle = "",
                    draftBody = "",
                    errorMessage = null
                )
            }
            is JournalUiEvent.EntryDeleted -> {
                if (event.entryId.isBlank()) return@withLock state
                state.copy(
                    entries = state.entries.filterNot { it.id == event.entryId },
                    errorMessage = null
                )
            }
            is JournalUiEvent.ErrorRaised -> {
                require(event.message.isNotBlank()) { "errorMessage must not be blank" }
                state.copy(errorMessage = event.message)
            }
            is JournalUiEvent.ErrorCleared -> {
                state.copy(errorMessage = null)
            }
        }
        state
    }
}
