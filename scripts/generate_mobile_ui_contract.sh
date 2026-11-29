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

data class JournalEntrySummary(
    val id: String,
    val title: String,
    val createdAtEpochMs: Long
)

data class JournalScreenState(
    val isLoading: Boolean = false,
    val entries: List<JournalEntrySummary> = emptyList(),
    val selectedEntryId: String? = null,
    val draftTitle: String = "",
    val draftBody: String = "",
    val errorMessage: String? = null
)

sealed interface JournalScreenEvent {
    data object RefreshRequested : JournalScreenEvent
    data class DraftTitleChanged(val value: String) : JournalScreenEvent
    data class DraftBodyChanged(val value: String) : JournalScreenEvent
    data object SaveDraftClicked : JournalScreenEvent
    data class EntrySelected(val entryId: String?) : JournalScreenEvent
    data class DeleteEntryRequested(val entryId: String) : JournalScreenEvent
    data object ErrorDismissed : JournalScreenEvent
}

fun reduceJournalScreenState(
    current: JournalScreenState,
    event: JournalScreenEvent
): JournalScreenState = when (event) {
    is JournalScreenEvent.RefreshRequested -> current.copy(
        isLoading = true,
        errorMessage = null
    )
    is JournalScreenEvent.DraftTitleChanged -> current.copy(
        draftTitle = event.value
    )
    is JournalScreenEvent.DraftBodyChanged -> current.copy(
        draftBody = event.value
    )
    is JournalScreenEvent.SaveDraftClicked -> current.copy(
        isLoading = true,
        errorMessage = null
    )
    is JournalScreenEvent.EntrySelected -> current.copy(
        selectedEntryId = event.entryId
    )
    is JournalScreenEvent.DeleteEntryRequested -> current.copy(
        isLoading = true,
        errorMessage = null
    )
    is JournalScreenEvent.ErrorDismissed -> current.copy(
        errorMessage = null
    )
}
INNER

cat << 'INNER' > "$UI_TEST_DIR/JournalScreenContractTest.kt"
package security.skeleton.core.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class JournalScreenContractTest {

    @Test
    fun reducesDraftEditsSelectionAndErrorDismissalCleanly() {
        val initial = JournalScreenState(errorMessage = "Integrity check failed")
        val clearedError = reduceJournalScreenState(initial, JournalScreenEvent.ErrorDismissed)
        assertNull(clearedError.errorMessage)

        val editedTitle = reduceJournalScreenState(
            clearedError,
            JournalScreenEvent.DraftTitleChanged("Session Note")
        )
        val editedBody = reduceJournalScreenState(
            editedTitle,
            JournalScreenEvent.DraftBodyChanged("Encrypted payload")
        )
        assertEquals("Session Note", editedBody.draftTitle)
        assertEquals("Encrypted payload", editedBody.draftBody)

        val selected = reduceJournalScreenState(
            editedBody,
            JournalScreenEvent.EntrySelected("entry-42")
        )
        assertEquals("entry-42", selected.selectedEntryId)

        val saving = reduceJournalScreenState(selected, JournalScreenEvent.SaveDraftClicked)
        assertTrue(saving.isLoading)
        assertFalse(saving.entries.isNotEmpty())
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
