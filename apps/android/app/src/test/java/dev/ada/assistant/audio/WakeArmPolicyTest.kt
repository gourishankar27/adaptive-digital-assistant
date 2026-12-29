package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test

class WakeArmPolicyTest {
    @Test fun offlineContinuationNeedsExplicitPermissionAndValidationBuild() {
        for (debug in listOf(true,false)) for (optIn in listOf(true,false)) {
            assertFalse(WakeArmPolicy.offlineEnabled("dev.ada.assistant.debug",debug,optIn))
            assertEquals(debug && optIn,WakeArmPolicy.offlineEnabled("dev.ada.validation.test.debug",debug,optIn))
        }
    }

    private val ready = WakeArmInputs(
        switchOn = true, resumed = true, conversationReady = true, modelsInstalled = true,
        permissionsGranted = true, grantActive = false, audioOrRequestBusy = false, attemptedForThisView = false,
    )

    @Test fun armsWhenEverythingIsReady() = assertTrue(WakeArmPolicy.shouldAutoArm(ready))

    @Test fun eachBlockingConditionPreventsArming() {
        listOf(
            ready.copy(switchOn = false),
            ready.copy(resumed = false),
            ready.copy(conversationReady = false),
            ready.copy(modelsInstalled = false),
            ready.copy(permissionsGranted = false),
            ready.copy(grantActive = true),
            ready.copy(audioOrRequestBusy = true),
            ready.copy(attemptedForThisView = true),
        ).forEach { assertFalse(it.toString(), WakeArmPolicy.shouldAutoArm(it)) }
    }
}
