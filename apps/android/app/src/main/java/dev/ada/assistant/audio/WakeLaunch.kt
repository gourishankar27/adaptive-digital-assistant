package dev.ada.assistant.audio

import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.provider.Settings
import dev.ada.assistant.MainActivity

/** What one detected "Hello Ada" does. None of these signs in, records, sends or reads anything. */
enum class WakeAction {
    /** Locked, screen off, or the sign-in is unverified: vibrate only. */
    Cue,
    /** ADA is already on screen. */
    AlreadyOpen,
    /** Unlocked with the owner's "Display over other apps" permission: bring ADA to the front. */
    Open,
    /** Unlocked without that permission: Android blocks a background launch, so offer a tap. */
    OfferTap,
}

/** Owner decision: hands-free only while the phone is unlocked. A locked phone just vibrates. */
object WakeLaunchPolicy {
    fun decide(interactive: Boolean, locked: Boolean, verified: Boolean, visible: Boolean, mayOpen: Boolean) = when {
        locked || !interactive || !verified -> WakeAction.Cue
        visible -> WakeAction.AlreadyOpen
        mayOpen -> WakeAction.Open
        else -> WakeAction.OfferTap
    }
}

object OpenAda {
    /** Returns to the running screen. Without SINGLE_TOP a second activity, and sign-in check, would stack. */
    fun intent(context: Context): Intent = Intent(context, MainActivity::class.java)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)

    /**
     * ADA draws no overlay. Android lets an app that holds this owner-granted permission start its
     * own activity from the background; a microphone foreground service alone does not qualify.
     */
    fun allowed(context: Context): Boolean = Settings.canDrawOverlays(context)

    fun visible(): Boolean {
        val mine = ActivityManager.RunningAppProcessInfo()
        ActivityManager.getMyMemoryState(mine)
        return mine.importance <= ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND
    }
}
