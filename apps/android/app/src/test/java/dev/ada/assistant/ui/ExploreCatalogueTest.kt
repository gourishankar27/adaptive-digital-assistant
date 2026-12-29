package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import org.junit.Assert.*
import org.junit.Test

/** Explore is the promise that no feature is hidden, so a new screen without an entry must fail here. */
class ExploreCatalogueTest {
    private val server = adaJson.decodeFromString<CapabilitiesDto>(fixture("capabilities-current.json"))

    @Test fun everyFeatureScreenCanBeOpenedFromExplore() {
        val listed = Feature.entries.map { it.route }.toSet()
        val adaFrameDestinations = setOf(ChatDestination.Connect, ChatDestination.Conversations,
            ChatDestination.NewConversation, ChatDestination.Chat, ChatDestination.Sources, ChatDestination.Retrieval,
            ChatDestination.Settings, ChatDestination.Explore)
        val missing = ChatDestination.entries.filter { it !in adaFrameDestinations && it !in listed }
        assertTrue("No Explore entry for $missing", missing.isEmpty())
        ChatPanel.entries.forEach { panel -> assertTrue("No Explore entry for $panel", Feature.entries.any { it.panel == panel }) }
    }

    @Test fun entriesAreDistinctAndSelfExplanatory() {
        assertEquals(Feature.entries.size, Feature.entries.map { it.key }.toSet().size)
        assertEquals(Feature.entries.size, Feature.entries.map { it.title }.toSet().size)
        assertEquals(Section.entries.toSet(), Feature.entries.map { it.section }.toSet())
        Feature.entries.forEach { assertTrue(it.key, it.summary.length in 20..90 && it.summary.endsWith(".")) }
    }

    @Test fun aSwitchedOffFeatureIsNeverShownAsReady() {
        val debate = Feature.entries.single { it.key == "debate" }
        assertEquals(FeatureState.Unknown, debate.stateFor(null, true))
        assertEquals(FeatureState.Off, debate.stateFor(server.copy(debate_protocol = "disabled"), true))
        assertEquals(FeatureState.Off, debate.stateFor(server.copy(debate_protocol = "ada-future-v9"), true))
        val on = server.copy(debate_protocol = DEBATE)
        assertEquals(FeatureState.NeedsChat, debate.stateFor(on, false))
        assertEquals(FeatureState.Ready, debate.stateFor(on, true))
    }

    @Test fun offlineQuestionNeedsNoServerSetting() {
        val offline = Feature.entries.single { it.key == "offline" }
        assertEquals(FeatureState.NeedsChat, offline.stateFor(null, false))
        assertEquals(FeatureState.Ready, offline.stateFor(null, true))
    }
}
