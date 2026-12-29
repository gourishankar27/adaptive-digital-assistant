package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test

class WakeLaunchPolicyTest {
    private fun decide(interactive: Boolean = true, locked: Boolean = false, verified: Boolean = true,
        visible: Boolean = false, mayOpen: Boolean = true) =
        WakeLaunchPolicy.decide(interactive, locked, verified, visible, mayOpen)

    @Test fun unlockedPhoneOpensAda() = assertEquals(WakeAction.Open, decide())

    @Test fun withoutThePermissionAWakeOffersATapInsteadOfFailingSilently() =
        assertEquals(WakeAction.OfferTap, decide(mayOpen = false))

    @Test fun lockedDarkOrUnverifiedPhoneOnlyVibratesWhateverElseIsTrue() {
        for (visible in listOf(true, false)) for (mayOpen in listOf(true, false)) {
            assertEquals(WakeAction.Cue, decide(locked = true, visible = visible, mayOpen = mayOpen))
            assertEquals(WakeAction.Cue, decide(interactive = false, visible = visible, mayOpen = mayOpen))
            assertEquals(WakeAction.Cue, decide(verified = false, visible = visible, mayOpen = mayOpen))
        }
    }

    @Test fun anOpenAdaIsNotLaunchedAgain() {
        assertEquals(WakeAction.AlreadyOpen, decide(visible = true))
        assertEquals(WakeAction.AlreadyOpen, decide(visible = true, mayOpen = false))
    }
}
