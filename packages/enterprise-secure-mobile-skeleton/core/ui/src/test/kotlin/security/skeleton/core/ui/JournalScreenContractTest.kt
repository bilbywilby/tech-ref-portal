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
