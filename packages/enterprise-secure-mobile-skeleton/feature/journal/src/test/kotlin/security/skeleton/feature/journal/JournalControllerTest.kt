package security.skeleton.feature.journal

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

private class InMemoryJournalRepository : JournalRepository {
    private val items = linkedMapOf<String, JournalEntry>()
    override suspend fun list(): List<JournalEntry> = items.values.toList()
    override suspend fun get(id: String): JournalEntry? = items[id]
    override suspend fun upsert(entry: JournalEntry) {
        items[entry.id] = entry
    }
    override suspend fun delete(id: String): Boolean = items.remove(id) != null
}

class JournalControllerTest {
    @Test
    fun `saves trims and removes journal entries`() = runTest {
        val controller = JournalController(InMemoryJournalRepository())
        val saved = controller.saveEntry(" entry-1 ", " Daily Check ", "All clear")
        assertEquals("entry-1", saved.id)
        assertEquals("Daily Check", saved.title)
        assertEquals(1, controller.entries().size)
        assertTrue(controller.removeEntry("entry-1"))
        assertEquals(0, controller.entries().size)
    }

    @Test(expected = IllegalArgumentException::class)
    fun `rejects blank title`() = runTest {
        val controller = JournalController(InMemoryJournalRepository())
        controller.saveEntry("entry-2", "   ", "Body")
    }
}
