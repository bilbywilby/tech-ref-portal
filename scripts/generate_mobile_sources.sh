#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

for mod in "core/domain" "core/data" "core/security" "core/ui" "feature/journal"; do
  mkdir -p \
    "$PKG_DIR/$mod/src/main/java" \
    "$PKG_DIR/$mod/src/main/kotlin"
done

APP_KT_DIR="$PKG_DIR/app/src/main/kotlin/security/skeleton/app"
DOMAIN_KT_DIR="$PKG_DIR/core/domain/src/main/kotlin/security/skeleton/core/domain"
DATA_KT_DIR="$PKG_DIR/core/data/src/main/kotlin/security/skeleton/core/data"
SEC_KT_DIR="$PKG_DIR/core/security/src/main/kotlin/security/skeleton/core/security"
UI_KT_DIR="$PKG_DIR/core/ui/src/main/kotlin/security/skeleton/core/ui"
JOURNAL_KT_DIR="$PKG_DIR/feature/journal/src/main/kotlin/security/skeleton/feature/journal"

mkdir -p \
  "$APP_KT_DIR" \
  "$DOMAIN_KT_DIR" \
  "$DATA_KT_DIR" \
  "$SEC_KT_DIR" \
  "$UI_KT_DIR" \
  "$JOURNAL_KT_DIR"

cat << 'INNER' > "$PKG_DIR/app/src/main/AndroidManifest.xml"
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <application
        android:allowBackup="false"
        android:label="Enterprise Secure Skeleton"
        android:supportsRtl="true" />

</manifest>
INNER

cat << 'INNER' > "$APP_KT_DIR/SkeletonApplication.kt"
package security.skeleton.app

import android.app.Application

class SkeletonApplication : Application() {
    override fun onCreate() {
        super.onCreate()
    }
}
INNER

for mod in "core/domain" "core/data" "core/security" "core/ui" "feature/journal"; do
  cat << INNER > "$PKG_DIR/$mod/src/main/AndroidManifest.xml"
<?xml version="1.0" encoding="utf-8"?>
<manifest />
INNER
done

cat << 'INNER' > "$DOMAIN_KT_DIR/JournalEntry.kt"
package security.skeleton.core.domain

data class JournalEntry(
    val id: String,
    val title: String,
    val body: String,
    val createdAtEpochMs: Long
)
INNER

cat << 'INNER' > "$DOMAIN_KT_DIR/JournalRepository.kt"
package security.skeleton.core.domain

interface JournalRepository {
    suspend fun listEntries(): List<JournalEntry>
    suspend fun getEntry(id: String): JournalEntry?
    suspend fun upsertEntry(entry: JournalEntry)
    suspend fun deleteEntry(id: String)
}
INNER

cat << 'INNER' > "$SEC_KT_DIR/KeystoreProvider.kt"
package security.skeleton.core.security

interface KeystoreProvider {
    fun getOrCreateAesKeyAlias(alias: String): String
    fun verifyIntegrity(): Boolean
}

class DefaultKeystoreProvider : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = true
}
INNER

cat << 'INNER' > "$DATA_KT_DIR/EncryptedJournalRepository.kt"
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
INNER

cat << 'INNER' > "$UI_KT_DIR/JournalUiState.kt"
package security.skeleton.core.ui

data class JournalUiState(
    val isLoading: Boolean = false,
    val selectedEntryId: String? = null,
    val errorMessage: String? = null
)
INNER

cat << 'INNER' > "$JOURNAL_KT_DIR/JournalController.kt"
package security.skeleton.feature.journal

import security.skeleton.core.domain.JournalEntry
import security.skeleton.core.domain.JournalRepository

class JournalController(
    private val repository: JournalRepository
) {
    suspend fun loadEntries(): List<JournalEntry> = repository.listEntries()
    suspend fun saveEntry(entry: JournalEntry) = repository.upsertEntry(entry)
    suspend fun removeEntry(id: String) = repository.deleteEntry(id)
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
