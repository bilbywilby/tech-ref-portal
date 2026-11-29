#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

FEAT_KT_DIR="$PKG_DIR/feature/journal/src/main/kotlin/security/skeleton/feature/journal"
FEAT_TEST_DIR="$PKG_DIR/feature/journal/src/test/kotlin/security/skeleton/feature/journal"

mkdir -p "$FEAT_KT_DIR" "$FEAT_TEST_DIR"

cat << 'INNER' > "$FEAT_KT_DIR/JournalController.kt"
package security.skeleton.feature.journal

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class JournalController(
    private val repository: JournalRepository
) {
    private val lock = ReentrantLock()

    fun saveEntry(entry: JournalEntry): JournalEntry = lock.withLock {
        require(entry.id.isNotBlank()) { "JournalEntry.id must not be blank" }
        require(entry.title.isNotBlank()) { "JournalEntry.title must not be blank" }
        repository.upsert(entry)
    }

    fun loadEntry(id: String): JournalEntry? = lock.withLock {
        if (id.isBlank()) return@withLock null
        repository.findById(id)
    }

    fun listEntries(): List<JournalEntry> = lock.withLock {
        repository.listAll()
    }

    fun removeEntry(id: String): Boolean = lock.withLock {
        if (id.isBlank()) return@withLock false
        repository.deleteById(id)
    }
}
INNER

cat << 'INNER' > "$FEAT_TEST_DIR/JournalControllerTest.kt"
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
INNER

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
