package security.skeleton.core.ui

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry

sealed interface JournalScreenEvent {
    data class DraftChanged(val title: String, val body: String) : JournalScreenEvent
    data class EntrySaved(val entry: JournalEntry) : JournalScreenEvent
    data class EntryDeleted(val id: String) : JournalScreenEvent
    data class ErrorOccurred(val message: String) : JournalScreenEvent
}

class JournalScreenStateHolder(
    initialState: JournalUiState = JournalUiState()
) {
    private val lock = ReentrantLock()
    private var state: JournalUiState = initialState

    fun currentState(): JournalUiState = lock.withLock { state }

    fun reduce(event: JournalScreenEvent): JournalUiState = lock.withLock {
        state = when (event) {
            is JournalScreenEvent.DraftChanged -> state.copy(
                draftTitle = event.title,
                draftBody = event.body,
                errorMessage = null
            )
            is JournalScreenEvent.EntrySaved -> {
                val updated = state.entries.filterNot { it.id == event.entry.id } + event.entry
                state.copy(
                    entries = updated,
                    draftTitle = "",
                    draftBody = "",
                    errorMessage = null
                )
            }
            is JournalScreenEvent.EntryDeleted -> state.copy(
                entries = state.entries.filterNot { it.id == event.id },
                errorMessage = null
            )
            is JournalScreenEvent.ErrorOccurred -> state.copy(
                errorMessage = event.message
            )
        }
        state
    }
}
