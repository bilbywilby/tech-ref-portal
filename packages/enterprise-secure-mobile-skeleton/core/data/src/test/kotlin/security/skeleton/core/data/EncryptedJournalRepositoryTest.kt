package security.skeleton.core.data

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.security.DefaultKeystoreProvider

class EncryptedJournalRepositoryTest {
    @Test
    fun `upsert list get and delete succeed when integrity passes`() = runTest {
        val cfg = SqlCipherDatabaseConfig("journal.db", "sqlcipher_journal_key", 4096)
        val repo = EncryptedJournalRepository(DefaultKeystoreProvider(integrityHealthy = true), cfg)
        val entry = JournalEntry("e-1", "Audit Note", "Verified entry")

        repo.upsert(entry)
        assertEquals(listOf(entry), repo.list())
        assertEquals(entry, repo.get("e-1"))
        assertTrue(repo.delete("e-1"))
        assertNull(repo.get("e-1"))
    }

    @Test(expected = IllegalStateException::class)
    fun `fails closed when keystore integrity fails`() = runTest {
        val cfg = SqlCipherDatabaseConfig("journal.db", "sqlcipher_journal_key", 4096)
        val repo = EncryptedJournalRepository(DefaultKeystoreProvider(integrityHealthy = false), cfg)
        repo.list()
    }
}
