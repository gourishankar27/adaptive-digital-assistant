package dev.ada.assistant.audio
import org.junit.Assert.*
import org.junit.Test

class WakeProfileTest {
    @Test fun ordinaryAndPreviewStartWithTheSameDetector() {
        assertEquals(WakeProfile.Tuned, WakeProfile.ordinary)
        assertEquals(WakeProfile.Tuned, WakeProfile.allowed("unknown",true,"dev.ada.validation.studio.debug"))
        assertEquals(WakeProfile.Short, WakeProfile.allowed("Short",true,"dev.ada.validation.studio.debug"))
    }

    @Test fun joinedPronunciationRequiresExplicitChoice() {
        val preview = "dev.ada.validation.studio.debug"
        val joined = WakeProfile.Joined
        assertEquals(WakeProfile.Tuned, WakeProfile.initial(false, true, preview))
        assertEquals(joined, WakeProfile.initial(true, true, preview))
        assertEquals(WakeProfile.Tuned, WakeProfile.initial(true, false, preview))
        assertEquals(WakeProfile.Tuned, WakeProfile.initial(true, true, "dev.ada.validation.privatevoice.debug"))
        assertEquals(4, joined.blanks)
        val lines = joined.keyword.lines()
        assertEquals(WakeProfile.Tuned.keyword, lines.first())
        assertEquals(3, lines.distinct().size)
        assertTrue(lines.all { it.startsWith("▁HE LL O ") && it.endsWith(" @HELLO_ADA") })
        assertTrue(lines.drop(1).all { it.endsWith(" :2.25 #0.18 @HELLO_ADA") })
    }

    @Test fun personalAppRestoresOnlyTheTwoPronunciationsAndDefaultsToEveryday() {
        for ((app, debug) in listOf("dev.ada.assistant.debug" to true, "dev.ada.assistant" to false)) {
            assertEquals(WakeProfile.Tuned, WakeProfile.initial(false, debug, app))
            assertEquals(WakeProfile.Natural, WakeProfile.initial(true, debug, app))
            for (profile in WakeProfile.entries) {
                val expected = if (profile == WakeProfile.Natural) profile else WakeProfile.Tuned
                assertEquals(expected, WakeProfile.allowed(profile.name, debug, app))
            }
            assertEquals(WakeProfile.Tuned, WakeProfile.allowed("unknown", debug, app))
        }
    }

    @Test fun similarNamesAndWrongBuildTypesDoNotEnableAdditionalProfiles() {
        for ((app, debug) in listOf(
            "dev.ada.assistant.debug.other" to true, "dev.ada.assistant.debug" to false,
            "dev.ada.assistant" to true, "dev.ada.assistant.test" to false,
            "dev.ada.validation.studio.debug" to false,
        )) {
            assertEquals(WakeProfile.Tuned, WakeProfile.initial(true, debug, app))
            assertEquals(WakeProfile.Tuned, WakeProfile.allowed("Joined", debug, app))
            assertEquals(WakeProfile.Tuned, WakeProfile.allowed("Natural", debug, app))
        }
    }

    @Test fun otherTrialsRemainValidationOnly() {
        val test="dev.ada.validation.fixture.debug"
        val base=WakeProfile.Baseline
        val everyday=WakeProfile.Tuned
        assertEquals("▁HE LL O ▁A D A :1.8 #0.25 @HELLO_ADA",everyday.keyword)
        assertEquals(4,everyday.blanks)
        assertEquals(8,base.blanks)
        assertEquals("▁HE LL O ▁A D A :1.8 #0.5 @HELLO_ADA",base.keyword)
        for (profile in WakeProfile.entries) {
            assertEquals(everyday,WakeProfile.allowed(profile.name,false,test))
            assertEquals(profile,WakeProfile.allowed(profile.name,true,test))
            if(profile !in setOf(base,everyday,WakeProfile.Joined,WakeProfile.Natural)) assertEquals(1,listOf(profile.blanks!=base.blanks,profile.tokens!=base.tokens,profile.threshold!=base.threshold).count{it})
        }
        assertEquals(everyday,WakeProfile.allowed("unknown",true,test))
    }

    @Test fun naturalKeepsTheOriginalPathAndTagsOnlyTheTwoBlendedForms() {
        val natural = WakeProfile.Natural
        assertEquals(WakeProfile.Tuned.keyword,natural.keyword.lines().first())
        val tagged = WakeProfile.Joined.keyword.lines().drop(1).map { it.replace("@HELLO_ADA","@HELLO_ADA_JOINED") }
        assertEquals(tagged,natural.keyword.lines().drop(1))
        assertEquals(listOf(natural),WakeProfile.entries.filter { it.staggered })
    }
}
