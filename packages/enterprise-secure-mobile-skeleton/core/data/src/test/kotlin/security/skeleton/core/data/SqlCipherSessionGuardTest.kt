package security.skeleton.core.data

import org.junit.Assert.assertTrue
import org.junit.Test

class SqlCipherSessionGuardTest {
    @Test
    fun `accepts 512-aligned page size and clean alias`() {
        val cfg = SqlCipherDatabaseConfig(
            databaseName = "journal.enc.db",
            keyAlias = "sqlcipher_journal_key",
            pageSizeBytes = 4096
        )
        assertTrue(cfg.validateSession())
    }

    @Test(expected = IllegalArgumentException::class)
    fun `rejects non-512-aligned page size`() {
        SqlCipherDatabaseConfig(
            databaseName = "journal.enc.db",
            keyAlias = "sqlcipher_journal_key",
            pageSizeBytes = 1000
        )
    }

    @Test(expected = IllegalArgumentException::class)
    fun `rejects padded key alias`() {
        SqlCipherDatabaseConfig(
            databaseName = "journal.enc.db",
            keyAlias = " padded_alias ",
            pageSizeBytes = 4096
        )
    }
}
