package dev.ada.assistant.audio
import org.junit.Assert.*
import org.junit.Test

class WakeProfileTest {
    @Test fun shortTimingOnlyDefaultsInTheStudioPreview() {
        assertEquals(WakeProfile.Short,WakeProfile.initial(true,"dev.ada.validation.studio.debug"))
        assertEquals(WakeProfile.Baseline,WakeProfile.initial(false,"dev.ada.validation.studio.debug"))
        assertEquals(WakeProfile.Baseline,WakeProfile.initial(true,"dev.ada.assistant.debug"))
        assertEquals(WakeProfile.Baseline,WakeProfile.initial(true,"dev.ada.validation.privatevoice.debug"))
    }

    @Test fun trialCannotChangeOrdinaryDetector() {
        val test="dev.ada.validation.fixture.debug"
        val base=WakeProfile.Baseline
        assertEquals(8,base.blanks)
        assertEquals("▁HE LL O ▁A D A :1.8 #0.5 @HELLO_ADA",base.keyword)
        for (profile in WakeProfile.entries) {
            assertEquals(base,WakeProfile.allowed(profile.name,false,test))
            assertEquals(base,WakeProfile.allowed(profile.name,true,"dev.ada.assistant.debug"))
            assertEquals(profile,WakeProfile.allowed(profile.name,true,test))
            if(profile!=base) assertEquals(1,listOf(profile.blanks!=base.blanks,profile.tokens!=base.tokens,profile.threshold!=base.threshold).count{it})
        }
        assertEquals(base,WakeProfile.allowed("unknown",true,test))
    }
}
