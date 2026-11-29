package security.skeleton.feature.journal

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

private class InMemoryJournalRepository : JournalRepository {
    private val store = LinkedHashMap<String, JournalEntry>()

    override suspend fun listEntries(): List<JournalEntry> = store.values.toList()
    override suspend fun getEntry(id: String): JournalEntry? = store[id]
    override suspend fun upsertEntry(entry: JournalEntry) {
        store[entry.id] = entry
    }
    override suspend fun deleteEntry(id: String) {
        store.remove(id)
    }
}

class JournalControllerTest {

    @Test
    fun controllerSavesLoadsAndRemovesEntries() = runTest {
        val repo = InMemoryJournalRepository()
        val controller = JournalController(repo)
        val entry = JournalEntry("j-1", "Entry One", "Payload", 1700000000L)

        controller.saveEntry(entry)
        val loaded = controller.loadEntries()
        assertEquals(listOf(entry), loaded)

        controller.removeEntry("j-1")
        assertTrue(controller.loadEntries().isEmpty())
    }
}
