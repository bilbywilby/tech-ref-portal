#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

UI_KT_DIR="$PKG_DIR/core/ui/src/main/kotlin/security/skeleton/core/ui"
UI_TEST_DIR="$PKG_DIR/core/ui/src/test/kotlin/security/skeleton/core/ui"

mkdir -p "$UI_KT_DIR" "$UI_TEST_DIR"

cat << 'INNER' > "$UI_KT_DIR/JournalScreenContract.kt"
package security.skeleton.core.ui

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.domain.JournalEntry

sealed interface JournalUiEvent {
    data class EntryDraftChanged(val title: String, val body: String) : JournalUiEvent
    data class EntrySaved(val entry: JournalEntry) : JournalUiEvent
    data class EntryDeleted(val entryId: String) : JournalUiEvent
    data class ErrorRaised(val message: String) : JournalUiEvent
    data object ErrorCleared : JournalUiEvent
}

class JournalScreenStateHolder(
    initialState: JournalUiState = JournalUiState()
) {
    private val lock = ReentrantLock()
    private var state: JournalUiState = initialState

    fun currentState(): JournalUiState = lock.withLock {
        state
    }

    fun reduce(event: JournalUiEvent): JournalUiState = lock.withLock {
        state = when (event) {
            is JournalUiEvent.EntryDraftChanged -> {
                state.copy(
                    draftTitle = event.title,
                    draftBody = event.body,
                    errorMessage = null
                )
            }
            is JournalUiEvent.EntrySaved -> {
                require(event.entry.id.isNotBlank()) { "JournalEntry.id must not be blank" }
                require(event.entry.title.isNotBlank()) { "JournalEntry.title must not be blank" }
                val updated = state.entries.filterNot { it.id == event.entry.id } + event.entry
                state.copy(
                    entries = updated,
                    draftTitle = "",
                    draftBody = "",
                    errorMessage = null
                )
            }
            is JournalUiEvent.EntryDeleted -> {
                if (event.entryId.isBlank()) return@withLock state
                state.copy(
                    entries = state.entries.filterNot { it.id == event.entryId },
                    errorMessage = null
                )
            }
            is JournalUiEvent.ErrorRaised -> {
                require(event.message.isNotBlank()) { "errorMessage must not be blank" }
                state.copy(errorMessage = event.message)
            }
            is JournalUiEvent.ErrorCleared -> {
                state.copy(errorMessage = null)
            }
        }
        state
    }
}
INNER

cat << 'INNER' > "$UI_TEST_DIR/JournalScreenContractTest.kt"
package security.skeleton.core.ui

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import security.skeleton.core.domain.JournalEntry

class JournalScreenContractTest {

    @Test
    fun reducesDraftSaveDeleteAndErrorEventsDeterministically() {
        val holder = JournalScreenStateHolder()

        holder.reduce(JournalUiEvent.EntryDraftChanged(title = "Note A", body = "Body A"))
        assertEquals("Note A", holder.currentState().draftTitle)
        assertEquals("Body A", holder.currentState().draftBody)

        val saved = JournalEntry(id = "u-1", title = "Note A", body = "Body A", createdAtEpochMs = 100L)
        holder.reduce(JournalUiEvent.EntrySaved(saved))
        assertEquals(1, holder.currentState().entries.size)
        assertEquals("", holder.currentState().draftTitle)

        holder.reduce(JournalUiEvent.ErrorRaised("Keystore locked"))
        assertEquals("Keystore locked", holder.currentState().errorMessage)

        holder.reduce(JournalUiEvent.ErrorCleared)
        assertNull(holder.currentState().errorMessage)

        holder.reduce(JournalUiEvent.EntryDeleted("u-1"))
        assertEquals(0, holder.currentState().entries.size)
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsSavedEntryWithBlankTitle() {
        val holder = JournalScreenStateHolder()
        val invalid = JournalEntry(id = "u-bad", title = "   ", body = "Body", createdAtEpochMs = 200L)
        holder.reduce(JournalUiEvent.EntrySaved(invalid))
    }

    @Test
    fun serializesConcurrentUiStateTransitions() {
        val holder = JournalScreenStateHolder()
        val pool = Executors.newFixedThreadPool(4)
        try {
            val tasks = (1..20).map { idx ->
                Callable {
                    val entry = JournalEntry(
                        id = "ui-$idx",
                        title = "UI Entry $idx",
                        body = "Ciphertext $idx",
                        createdAtEpochMs = 2_000L + idx
                    )
                    holder.reduce(JournalUiEvent.EntrySaved(entry))
                }
            }
            for (future in pool.invokeAll(tasks)) {
                future.get()
            }
        } finally {
            pool.shutdown()
        }

        assertEquals(20, holder.currentState().entries.size)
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
