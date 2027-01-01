package dev.ada.assistant.audio

import android.content.Context
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Local wake preferences contain only switches. Re-arming still requires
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

    /** After a wake on an unlocked phone: greet, listen in the chat and send. On until the owner turns it off. */
    val talk: StateFlow<Boolean>
        get() {
            synchronized(Companion) {
                if (!talkLoaded) { sharedTalk.value = prefs.getBoolean(TALK, true); talkLoaded = true }
            }
            return sharedTalk.asStateFlow()
        }

    fun setTalk(on: Boolean) {
        prefs.edit { putBoolean(TALK, on) }
        synchronized(Companion) { sharedTalk.value = on; talkLoaded = true }
        if (!on) WakeCalls.clear()
    }

    /** Answers to spoken questions are read aloud. On until the owner turns it off. */
    val aloud: StateFlow<Boolean>
        get() {
            synchronized(Companion) {
                if (!aloudLoaded) { sharedAloud.value = prefs.getBoolean(ALOUD, true); aloudLoaded = true }
            }
            return sharedAloud.asStateFlow()
        }

    fun setAloud(on: Boolean) {
        prefs.edit { putBoolean(ALOUD, on) }
        synchronized(Companion) { sharedAloud.value = on; aloudLoaded = true }
    }

    /** ADA speaks with the laptop's Breeze whenever the laptop offers it, unless the owner picked another voice. */
    var laptopVoice: Boolean
        get() = prefs.getBoolean("laptop_voice", true)
        set(value) { prefs.edit { putBoolean("laptop_voice", value) } }

    var joined: Boolean
        get() = prefs.getBoolean("joined_pronunciation", false)
        set(value) { prefs.edit { putBoolean("joined_pronunciation", value) } }

    val offlineEnabled: Boolean
        get() = WakeArmPolicy.offlineEnabled(contextPackage, dev.ada.assistant.BuildConfig.DEBUG,
            prefs.getBoolean(LOCAL_OFFLINE, false))
    private val contextPackage = context.packageName
    fun setOffline(on: Boolean) {
        prefs.edit { putBoolean(LOCAL_OFFLINE, on) }
        if (!on) WakeAuthority.listener()?.takeIf { it.offlineAllowed }?.let {
            WakeAuthority.revokeLease(it.leaseId)
        }
    }

    fun set(on: Boolean) {
        prefs.edit { putBoolean(KEY, on) }
        synchronized(Companion) { shared.value = on; loaded = true }
    }

    companion object {
        private const val FILE = "ada-hello-ada"
        private const val KEY = "always_listen"
        private const val LOCAL_OFFLINE = "offline_keyword_only"
        private const val TALK = "talk_after_wake"
        private const val ALOUD = "answer_aloud"
        private val sharedAloud = MutableStateFlow(true)
        private var aloudLoaded = false
        private val sharedTalk = MutableStateFlow(true)
        private var talkLoaded = false
        private val shared = MutableStateFlow(false)
        private var loaded = false
    }
}

/** Inputs for automatically re-arming Hello Ada while ADA is open. */
data class WakeArmInputs(
    val switchOn: Boolean,
    val resumed: Boolean,
    val conversationReady: Boolean,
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
    fun offlineEnabled(packageName: String, debug: Boolean, optIn: Boolean) =
        optIn && debug && packageName.startsWith("dev.ada.validation.")

    fun shouldAutoArm(i: WakeArmInputs) =
        i.switchOn && i.resumed && i.conversationReady && i.modelsInstalled && i.permissionsGranted &&
            !i.grantActive && !i.audioOrRequestBusy && !i.attemptedForThisView
}
