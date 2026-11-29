package security.skeleton.core.ui

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import security.skeleton.core.domain.JournalEntry

class JournalScreenContractTest {

    @Test
    fun reducesDraftSaveDeleteAndErrorEventsDeterministically() {
        val holder = JournalScreenStateHolder()

        holder.reduce(JournalUiEvent.EntryDraftChanged(title = "Note A", body = "Body A"))
        assertEquals("Note A", holder.currentState().draftTitle)
        assertEquals("Body A", holder.currentState().draftBody)

        val saved = JournalEntry(id = "u-1", title = "Note A", body = "Body A", createdAtEpochMs = 100L)
        holder.reduce(JournalUiEvent.EntrySaved(saved))
        assertEquals(1, holder.currentState().entries.size)
        assertEquals("", holder.currentState().draftTitle)

        holder.reduce(JournalUiEvent.ErrorRaised("Keystore locked"))
        assertEquals("Keystore locked", holder.currentState().errorMessage)

        holder.reduce(JournalUiEvent.ErrorCleared)
        assertNull(holder.currentState().errorMessage)

        holder.reduce(JournalUiEvent.EntryDeleted("u-1"))
        assertEquals(0, holder.currentState().entries.size)
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsSavedEntryWithBlankTitle() {
        val holder = JournalScreenStateHolder()
        val invalid = JournalEntry(id = "u-bad", title = "   ", body = "Body", createdAtEpochMs = 200L)
        holder.reduce(JournalUiEvent.EntrySaved(invalid))
    }

    @Test
    fun serializesConcurrentUiStateTransitions() {
        val holder = JournalScreenStateHolder()
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..20).map { idx ->
                Callable {
                    val entry = JournalEntry(
                        id = "ui-$idx",
                        title = "UI Entry $idx",
                        body = "Ciphertext $idx",
                        createdAtEpochMs = 2_000L + idx
                    )
                    holder.reduce(JournalUiEvent.EntrySaved(entry))
                }
            }
            for (future in pool.invokeAll(tasks)) {
                future.get()
            }
        } finally {
            pool.shutdown()
        }

        assertEquals(20, holder.currentState().entries.size)
    }
}
