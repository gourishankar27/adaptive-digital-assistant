package dev.ada.assistant.audio
import org.junit.Assert.*
import org.junit.Test

class WakeProfileTest {
    @Test fun ordinaryAndPreviewStartWithTheSameDetector() {
        assertEquals(WakeProfile.Tuned, WakeProfile.ordinary)
        assertEquals(WakeProfile.Tuned, WakeProfile.allowed("unknown",true,"dev.ada.validation.studio.debug"))
        assertEquals(WakeProfile.Short, WakeProfile.allowed("Short",true,"dev.ada.validation.studio.debug"))
    }

    @Test fun trialCannotChangeOrdinaryDetector() {
        val test="dev.ada.validation.fixture.debug"
        val base=WakeProfile.Baseline
        val everyday=WakeProfile.Tuned
        assertEquals("▁HE LL O ▁A D A :1.8 #0.25 @HELLO_ADA",everyday.keyword)
        assertEquals(4,everyday.blanks)
        assertEquals(8,base.blanks)
        assertEquals("▁HE LL O ▁A D A :1.8 #0.5 @HELLO_ADA",base.keyword)
        for (profile in WakeProfile.entries) {
            assertEquals(everyday,WakeProfile.allowed(profile.name,false,test))
            assertEquals(everyday,WakeProfile.allowed(profile.name,true,"dev.ada.assistant.debug"))
            assertEquals(profile,WakeProfile.allowed(profile.name,true,test))
            if(profile!=base && profile!=everyday) assertEquals(1,listOf(profile.blanks!=base.blanks,profile.tokens!=base.tokens,profile.threshold!=base.threshold).count{it})
        }
        assertEquals(everyday,WakeProfile.allowed("unknown",true,test))
    }
}
