package security.skeleton.core.data

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Test

class SqlCipherSessionGuardTest {

    @Test
    fun validatesAndNormalizesActiveSessionKeyAlias() {
        val config = SqlCipherDatabaseConfig(dbName = "journal_vault.db", cipherPageSize = 4096)
        val alias = config.validateSession("  journal_wrap_key  ")
        assertEquals("journal_wrap_key", alias)
    }

    @Test(expected = IllegalStateException::class)
    fun blocksBlankKeyAliasFailClosed() {
        val config = SqlCipherDatabaseConfig()
        config.validateSession("   ")
    }

    @Test(expected = IllegalStateException::class)
    fun blocksKeyAliasContainingWhitespace() {
        val config = SqlCipherDatabaseConfig()
        config.validateSession("alias with spaces")
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsInvalidPageSizeOnConstruction() {
        SqlCipherDatabaseConfig(cipherPageSize = 256)
    }

    @Test
    fun serializesConcurrentSessionValidations() {
        val config = SqlCipherDatabaseConfig()
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..20).map { idx ->
                Callable {
                    config.validateSession("session_key_$idx")
                }
            }
            for (future in pool.invokeAll(tasks)) {
                assertEquals(true, future.get().startsWith("session_key_"))
            }
        } finally {
            pool.shutdown()
        }
    }
}
