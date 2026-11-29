package security.skeleton.feature.journal

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

private class InMemoryJournalRepository : JournalRepository {
    private val store = LinkedHashMap<String, JournalEntry>()

    override fun upsert(entry: JournalEntry): JournalEntry {
        store[entry.id] = entry
        return entry
    }

    override fun findById(id: String): JournalEntry? = store[id]

    override fun listAll(): List<JournalEntry> = store.values.toList()

    override fun deleteById(id: String): Boolean = store.remove(id) != null
}

class JournalControllerTest {

    @Test
    fun savesReadsListsAndRemovesJournalEntries() {
        val controller = JournalController(InMemoryJournalRepository())
        val e1 = JournalEntry(id = "j-1", title = "Audit Note", body = "Initial state", createdAtEpochMs = 10L)
        val e2 = JournalEntry(id = "j-2", title = "Key Rotation", body = "Completed", createdAtEpochMs = 20L)

        controller.saveEntry(e1)
        controller.saveEntry(e2)

        assertNotNull(controller.loadEntry("j-1"))
        assertEquals(2, controller.listEntries().size)
        assertTrue(controller.removeEntry("j-1"))
        assertNull(controller.loadEntry("j-1"))
        assertFalse(controller.removeEntry("j-1"))
    }

    @Test
    fun serializesConcurrentControllerOperations() {
        val controller = JournalController(InMemoryJournalRepository())
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..20).map { idx ->
                Callable {
                    val item = JournalEntry(
                        id = "c-$idx",
                        title = "Concurrent $idx",
                        body = "Body $idx",
                        createdAtEpochMs = 1_000L + idx
                    )
                    controller.saveEntry(item)
                    controller.loadEntry("c-$idx")
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertNotNull(future.get())
            }
        } finally {
            pool.shutdown()
        }

        assertEquals(20, controller.listEntries().size)
    }
}
