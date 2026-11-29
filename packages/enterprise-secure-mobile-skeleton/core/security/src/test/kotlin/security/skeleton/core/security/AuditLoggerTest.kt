package security.skeleton.core.security

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private class AuditTestKeystoreProvider(
    private val valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
}

class AuditLoggerTest {

    @Test
    fun appendsMonotonicHashChainedRecordsAndVerifiesChain() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = true))

        val r1 = logger.append("KEY_INIT", "security", "alias=journal_wrap_key", 1000L)
        val r2 = logger.append("DB_OPEN", "data", "db=enterprise_journal.db", 2000L)

        assertEquals(1L, r1.sequence)
        assertEquals(AuditLogger.GENESIS_HASH, r1.previousHashHex)
        assertEquals(2L, r2.sequence)
        assertEquals(r1.recordHashHex, r2.previousHashHex)
        assertEquals(2, logger.snapshot().size)
        assertTrue(logger.verifyChain())
    }

    @Test
    fun detectsTamperedAuditRecordHash() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = true))
        val original = logger.append("ENTRY_SAVE", "journal", "id=j-1", 1000L)
        val mutated = original.copy(detail = "id=j-999")

        val field = AuditLogger::class.java.getDeclaredField("records")
        field.isAccessible = true
        @Suppress("UNCHECKED_CAST")
        val backingList = field.get(logger) as MutableList<AuditRecord>
        backingList[0] = mutated

        assertFalse(logger.verifyChain())
    }

    @Test(expected = IllegalStateException::class)
    fun failsClosedWhenIntegrityCheckFails() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = false))
        logger.append("ENTRY_DELETE", "journal", "id=j-1", 3000L)
    }

    @Test
    fun serializesConcurrentAppendsWithoutBreakingChain() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = true))
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..20).map { idx ->
                Callable {
                    logger.append("CONCURRENT_OP", "worker", "op=$idx", 10_000L + idx)
                }
            }
            val futures = pool.invokeAll(tasks)
            for (f in futures) {
                f.get()
            }
        } finally {
            pool.shutdown()
        }

        val snap = logger.snapshot()
        assertEquals(20, snap.size)
        assertEquals((1L..20L).toList(), snap.map { it.sequence })
        assertTrue(logger.verifyChain())
    }
}
