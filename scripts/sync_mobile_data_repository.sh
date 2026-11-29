#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

DATA_KT_DIR="$PKG_DIR/core/data/src/main/kotlin/security/skeleton/core/data"
DATA_TEST_DIR="$PKG_DIR/core/data/src/test/kotlin/security/skeleton/core/data"

mkdir -p "$DATA_KT_DIR" "$DATA_TEST_DIR"

cat << 'INNER' > "$DATA_KT_DIR/EncryptedJournalRepository.kt"
package security.skeleton.core.data

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class EncryptedJournalRepository(
    private val databaseConfig: SqlCipherDatabaseConfig = SqlCipherDatabaseConfig(),
    private val keyAliasProvider: () -> String = { "journal_db_key" }
) : JournalRepository {
    private val lock = ReentrantLock()
    private val entries = LinkedHashMap<String, JournalEntry>()

    override fun upsert(entry: JournalEntry): JournalEntry = lock.withLock {
        require(entry.id.isNotBlank()) { "JournalEntry.id must not be blank" }
        require(entry.title.isNotBlank()) { "JournalEntry.title must not be blank" }
        databaseConfig.validateSession(keyAliasProvider())
        entries[entry.id] = entry
        entry
    }

    override fun findById(id: String): JournalEntry? = lock.withLock {
        if (id.isBlank()) return@withLock null
        databaseConfig.validateSession(keyAliasProvider())
        entries[id]
    }

    override fun listAll(): List<JournalEntry> = lock.withLock {
        databaseConfig.validateSession(keyAliasProvider())
        entries.values.toList()
    }

    override fun deleteById(id: String): Boolean = lock.withLock {
        if (id.isBlank()) return@withLock false
        databaseConfig.validateSession(keyAliasProvider())
        entries.remove(id) != null
    }
}
INNER

cat << 'INNER' > "$DATA_TEST_DIR/EncryptedJournalRepositoryTest.kt"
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
INNER

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
