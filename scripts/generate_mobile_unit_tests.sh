#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

DATA_TEST_DIR="$PKG_DIR/core/data/src/test/kotlin/security/skeleton/core/data"
JOURNAL_TEST_DIR="$PKG_DIR/feature/journal/src/test/kotlin/security/skeleton/feature/journal"

mkdir -p "$DATA_TEST_DIR" "$JOURNAL_TEST_DIR"

for mod in "core/data" "feature/journal"; do
  cat << 'INNER' > "$PKG_DIR/$mod/build.gradle.kts"
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "security.skeleton.MODULE_NS"
    compileSdk = 35

    defaultConfig {
        minSdk = 29
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.8.1")
}
INNER
  ns_suffix="$(printf '%s' "$mod" | tr '/' '.')"
  sed -i "s/MODULE_NS/$ns_suffix/" "$PKG_DIR/$mod/build.gradle.kts"
done

cat << 'INNER' > "$DATA_TEST_DIR/EncryptedJournalRepositoryTest.kt"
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
INNER

cat << 'INNER' > "$JOURNAL_TEST_DIR/JournalControllerTest.kt"
package security.skeleton.feature.journal

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

private class InMemoryJournalRepository : JournalRepository {
    private val store = LinkedHashMap<String, JournalEntry>()

    override suspend fun listEntries(): List<JournalEntry> = store.values.toList()
    override suspend fun getEntry(id: String): JournalEntry? = store[id]
    override suspend fun upsertEntry(entry: JournalEntry) {
        store[entry.id] = entry
    }
    override suspend fun deleteEntry(id: String) {
        store.remove(id)
    }
}

class JournalControllerTest {

    @Test
    fun controllerSavesLoadsAndRemovesEntries() = runTest {
        val repo = InMemoryJournalRepository()
        val controller = JournalController(repo)
        val entry = JournalEntry("j-1", "Entry One", "Payload", 1700000000L)

        controller.saveEntry(entry)
        val loaded = controller.loadEntries()
        assertEquals(listOf(entry), loaded)

        controller.removeEntry("j-1")
        assertTrue(controller.loadEntries().isEmpty())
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
