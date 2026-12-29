package dev.ada.assistant.ui

import dev.ada.assistant.audio.WakeTurn
import dev.ada.assistant.audio.drainKeywords
import org.junit.Assert.*
import org.junit.Test

class FeatureDirectoryTest {
    @Test fun directoryCoversEveryWorkspaceAndKeepsUnavailableFeaturesSearchable() {
        val contextual = setOf(ChatDestination.Connect, ChatDestination.Conversations,
            ChatDestination.NewConversation, ChatDestination.Sources, ChatDestination.Retrieval, ChatDestination.Settings)
        assertEquals(ChatDestination.entries.toSet() - contextual, Feature.entries.map { it.route }.toSet())
        // Only device-local actions stay available in an already selected, owner-bound chat.
        assertEquals(listOf(Feature.Offline), Feature.entries.filter { it.offered(null) })
        assertTrue(Feature.entries.none { it.stateFor(null, false) == FeatureState.Ready })
        assertEquals(listOf(Feature.Offline), Feature.entries.filter { it.stateFor(null, true) == FeatureState.Ready })
        assertTrue(Feature.Accounts.matches("google email"))
        assertTrue(Feature.Voice.matches("HELLO ADA"))
        assertTrue(Feature.Signals.matches("sleep"))
        assertTrue(Feature.Camera.matches("vision"))
        assertFalse(Feature.Goals.matches("camera"))
        assertEquals(Feature.entries.size, Feature.entries.map { it.title }.distinct().size)
    }

    @Test fun detectorHitIsConsumedBeforeAnotherFrameCanOverwriteIt() {
        var position = 0
        var resets = 0
        assertTrue(drainKeywords({position < 4},{position++},{position == 2},{resets++}))
        assertEquals(2,position)
        assertEquals(1,resets)
        assertFalse(drainKeywords({position < 4},{position++},{false},{resets++}))
        assertEquals(1,resets)
    }

    @Test fun aCueCanStartOnlyAnExplicitlyArmedLocalDraft() {
        val ok = WakeTurn(true,true,true,true,true,true,true,false)
        assertTrue(ok.mayDraft())
        listOf(ok.copy(optedIn=false),ok.copy(visible=false),ok.copy(privateDisplay=false),
            ok.copy(currentLease=false),ok.copy(idle=false),ok.copy(continuous=false),
            ok.copy(canUseMicrophone=false),ok.copy(inCall=true)).forEach { assertFalse(it.mayDraft()) }
    }
}
