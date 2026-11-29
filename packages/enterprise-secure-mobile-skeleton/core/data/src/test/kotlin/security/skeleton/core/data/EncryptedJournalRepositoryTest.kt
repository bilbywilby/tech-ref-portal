package security.skeleton.core.data

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry

class EncryptedJournalRepositoryTest {

    @Test
    fun upsertsReadsListsAndDeletesEntriesUnderActiveSession() {
        val repo = EncryptedJournalRepository(
            databaseConfig = SqlCipherDatabaseConfig(dbName = "test_journal.db"),
            keyAliasProvider = { "test_journal_key" }
        )
        val first = JournalEntry(id = "e-1", title = "Entry One", body = "Ciphertext A", createdAtEpochMs = 100L)
        val second = JournalEntry(id = "e-2", title = "Entry Two", body = "Ciphertext B", createdAtEpochMs = 200L)

        repo.upsert(first)
        repo.upsert(second)

        val loaded = repo.findById("e-1")
        assertNotNull(loaded)
        assertEquals("Entry One", loaded?.title)
        assertEquals(2, repo.listAll().size)

        assertTrue(repo.deleteById("e-1"))
        assertNull(repo.findById("e-1"))
        assertFalse(repo.deleteById("e-1"))
    }

    @Test(expected = IllegalStateException::class)
    fun failsClosedWhenSessionKeyAliasIsBlank() {
        val repo = EncryptedJournalRepository(keyAliasProvider = { "  " })
        repo.listAll()
    }

    @Test
    fun serializesConcurrentUpsertsAndReadsCleanly() {
        val repo = EncryptedJournalRepository(keyAliasProvider = { "concurrent_key" })
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..25).map { idx ->
                Callable {
                    val entry = JournalEntry(
                        id = "entry-$idx",
                        title = "Title $idx",
                        body = "Payload $idx",
                        createdAtEpochMs = 5_000L + idx
                    )
                    repo.upsert(entry)
                    repo.findById("entry-$idx")
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertNotNull(future.get())
            }
        } finally {
            pool.shutdown()
        }

        assertEquals(25, repo.listAll().size)
    }
}
