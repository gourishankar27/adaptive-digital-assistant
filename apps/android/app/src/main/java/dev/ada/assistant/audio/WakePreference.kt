package dev.ada.assistant.audio

import android.content.Context
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The owner's "Always listen for Hello Ada" switch. A single non-secret boolean in its own
 * preferences file: no identity, token, conversation or transcript. Re-arming still requires
 * a fresh signed-in owner check every time ([WakeAuthority] stays in memory only).
 */
class WakePreference(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    val enabled: StateFlow<Boolean>
        get() {
            synchronized(Companion) {
                if (!loaded) { shared.value = prefs.getBoolean(KEY, false); loaded = true }
            }
            return shared.asStateFlow()
        }

    fun set(on: Boolean) {
        prefs.edit { putBoolean(KEY, on) }
        synchronized(Companion) { shared.value = on; loaded = true }
    }

    companion object {
        private const val FILE = "ada-hello-ada"
        private const val KEY = "always_listen"
        private val shared = MutableStateFlow(false)
        private var loaded = false
    }
}

/** Inputs for automatically re-arming Hello Ada while ADA is open. */
data class WakeArmInputs(
    val switchOn: Boolean,
    val resumed: Boolean,
    val conversationOpen: Boolean,
    val modelsInstalled: Boolean,
    val permissionsGranted: Boolean,
    val grantActive: Boolean,
    val audioOrRequestBusy: Boolean,
    val attemptedForThisView: Boolean,
)

/**
 * Re-arm at most once per app resume and conversation, so a wake that gave up (or a failed
 * sign-in check) is retried on the next open rather than in a loop.
 */
object WakeArmPolicy {
    fun shouldAutoArm(i: WakeArmInputs) =
        i.switchOn && i.resumed && i.conversationOpen && i.modelsInstalled && i.permissionsGranted &&
            !i.grantActive && !i.audioOrRequestBusy && !i.attemptedForThisView
}
