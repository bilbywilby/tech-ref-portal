package security.skeleton.core.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import security.skeleton.core.domain.JournalEntry

class JournalScreenContractTest {
    @Test
    fun `reduces draft save delete and error events deterministically`() {
        val holder = JournalScreenStateHolder()
        val entry = JournalEntry("10", "Title", "Body")

        holder.reduce(JournalScreenEvent.DraftChanged("Title", "Body"))
        assertEquals("Title", holder.currentState().draftTitle)

        holder.reduce(JournalScreenEvent.EntrySaved(entry))
        assertEquals(listOf(entry), holder.currentState().entries)
        assertEquals("", holder.currentState().draftTitle)

        holder.reduce(JournalScreenEvent.ErrorOccurred("Read-only warning"))
        assertEquals("Read-only warning", holder.currentState().errorMessage)

        holder.reduce(JournalScreenEvent.EntryDeleted("10"))
        assertEquals(emptyList<JournalEntry>(), holder.currentState().entries)
        assertNull(holder.currentState().errorMessage)
    }
}
