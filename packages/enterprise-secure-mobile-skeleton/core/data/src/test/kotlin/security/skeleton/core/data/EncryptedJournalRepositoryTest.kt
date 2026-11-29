package security.skeleton.core.data

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.security.KeystoreProvider

private class FakeKeystoreProvider(
    private var valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
    fun setValid(value: Boolean) {
        valid = value
    }
}

class EncryptedJournalRepositoryTest {

    @Test
    fun upsertGetListAndDeleteSucceedWhenIntegrityValid() = runTest {
        val keystore = FakeKeystoreProvider(valid = true)
        val repo = EncryptedJournalRepository(keystore)
        val first = JournalEntry("e-1", "First", "Body 1", 1000L)
        val second = JournalEntry("e-2", "Second", "Body 2", 2000L)

        repo.upsertEntry(first)
        repo.upsertEntry(second)

        assertEquals(2, repo.listEntries().size)
        assertEquals(first, repo.getEntry("e-1"))

        repo.deleteEntry("e-1")
        assertNull(repo.getEntry("e-1"))
        assertEquals(1, repo.listEntries().size)
    }

    @Test(expected = IllegalStateException::class)
    fun operationsFailClosedWhenIntegrityCheckFails() = runTest {
        val keystore = FakeKeystoreProvider(valid = false)
        val repo = EncryptedJournalRepository(keystore)
        repo.listEntries()
    }

    @Test
    fun fakeKeystorePreservesAlias() {
        val keystore = FakeKeystoreProvider(valid = true)
        assertEquals("journal_aes_key", keystore.getOrCreateAesKeyAlias("journal_aes_key"))
        assertTrue(keystore.verifyIntegrity())
    }
}
