package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import org.junit.Assert.*
import org.junit.Test

/** Explore is the promise that no feature is hidden, so a new screen without an entry must fail here. */
class ExploreCatalogueTest {
    private val server = adaJson.decodeFromString<CapabilitiesDto>(fixture("capabilities-current.json"))

    @Test fun everyFeatureScreenCanBeOpenedFromExplore() {
        val listed = adaFeatures.map { it.destination }.toSet()
        val missing = ChatDestination.entries.filter { it !in adaFrameDestinations && it !in listed }
        assertTrue("No Explore entry for $missing", missing.isEmpty())
        AdaPanelTarget.entries.forEach { panel -> assertTrue("No Explore entry for $panel", adaFeatures.any { it.panel == panel }) }
    }

    @Test fun entriesAreDistinctAndSelfExplanatory() {
        assertEquals(adaFeatures.size, adaFeatures.map { it.key }.toSet().size)
        assertEquals(adaFeatures.size, adaFeatures.map { it.title }.toSet().size)
        assertEquals(AdaFeatureGroup.entries.toSet(), adaFeatures.map { it.group }.toSet())
        adaFeatures.forEach { assertTrue(it.key, it.summary.length in 20..90 && it.summary.endsWith(".")) }
    }

    @Test fun aSwitchedOffFeatureIsNeverShownAsReady() {
        val debate = adaFeatures.single { it.key == "debate" }
        assertEquals(AdaFeatureState.Unknown, debate.stateFor(null, true))
        assertEquals(AdaFeatureState.Off, debate.stateFor(server.copy(debate_protocol = "disabled"), true))
        assertEquals(AdaFeatureState.Off, debate.stateFor(server.copy(debate_protocol = "ada-future-v9"), true))
        val on = server.copy(debate_protocol = DEBATE)
        assertEquals(AdaFeatureState.NeedsChat, debate.stateFor(on, false))
        assertEquals(AdaFeatureState.Ready, debate.stateFor(on, true))
    }

    @Test fun offlineQuestionNeedsNoServerSetting() {
        val offline = adaFeatures.single { it.key == "offline" }
        assertEquals(AdaFeatureState.NeedsChat, offline.stateFor(null, false))
        assertEquals(AdaFeatureState.Ready, offline.stateFor(null, true))
    }
}
