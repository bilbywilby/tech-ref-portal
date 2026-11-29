package security.skeleton.core.data

import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository
import security.skeleton.core.security.KeystoreProvider

class EncryptedJournalRepository(
    private val keystoreProvider: KeystoreProvider
) : JournalRepository {
    private val entries = LinkedHashMap<String, JournalEntry>()

    override suspend fun listEntries(): List<JournalEntry> {
        check(keystoreProvider.verifyIntegrity()) { "Security integrity check failed" }
        return entries.values.toList()
    }

    override suspend fun getEntry(id: String): JournalEntry? {
        check(keystoreProvider.verifyIntegrity()) { "Security integrity check failed" }
        return entries[id]
    }

    override suspend fun upsertEntry(entry: JournalEntry) {
        check(keystoreProvider.verifyIntegrity()) { "Security integrity check failed" }
        entries[entry.id] = entry
    }

    override suspend fun deleteEntry(id: String) {
        check(keystoreProvider.verifyIntegrity()) { "Security integrity check failed" }
        entries.remove(id)
    }
}
