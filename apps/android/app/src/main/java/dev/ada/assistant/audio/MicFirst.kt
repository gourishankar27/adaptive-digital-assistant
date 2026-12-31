package dev.ada.assistant.audio

import android.app.AppOpsManager
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.Context
import android.os.Build
import android.os.PowerManager
import android.os.Process

/**
 * Apps that refuse to record while any other app has the microphone open. Android would hand
 * them the audio, but they check first, so the wake must let go before they ask.
 */
object MicFirst {
    const val VOICE_RECORDER = "com.sec.android.app.voicenote"
    val packages = setOf(VOICE_RECORDER)

    @Suppress("DEPRECATION") // The replacement needs Android 13; ADA supports Android 8.
    fun installed(context: Context): Boolean =
        packages.any { runCatching { context.packageManager.getPackageInfo(it, 0) }.isSuccess }

    /** Usage data access. The owner grants it in Android settings and can remove it there. */
    @Suppress("DEPRECATION")
    fun allowed(context: Context): Boolean {
        val ops = context.getSystemService(AppOpsManager::class.java)
        val mode = if (Build.VERSION.SDK_INT >= 29)
            ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), context.packageName)
        else ops.checkOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), context.packageName)
        return mode == AppOpsManager.MODE_ALLOWED
    }
}

/** Follows which app is on screen. Holds one package name in memory and nothing else. */
internal class ScreenApp {
    var current: String? = null
        private set

    fun resumed(app: String) { current = app }

    /** Android reports the new app before or after the old one pauses, so ignore a stale pause. */
    fun paused(app: String) { if (current == app) current = null }
}

/** Answers one question: is an app from [MicFirst] on screen now? Never logs or stores app use. */
internal class MicFirstWatch(private val context: Context) {
    private val screen = ScreenApp()
    private var since = System.currentTimeMillis() - LOOK_BACK_MS

    fun onScreen(): Boolean {
        // With the screen off only a real recording matters, and WakeSharing covers that.
        if (!context.getSystemService(PowerManager::class.java).isInteractive) return false
        if (!MicFirst.allowed(context)) return false
        val now = System.currentTimeMillis()
        val events = context.getSystemService(UsageStatsManager::class.java).queryEvents(since, now + 1) ?: return false
        val event = UsageEvents.Event()
        while (events.getNextEvent(event)) {
            @Suppress("DEPRECATION") // Same values as ACTIVITY_RESUMED and ACTIVITY_PAUSED.
            when (event.eventType) {
                UsageEvents.Event.MOVE_TO_FOREGROUND -> screen.resumed(event.packageName)
                UsageEvents.Event.MOVE_TO_BACKGROUND -> screen.paused(event.packageName)
            }
        }
        // Overlap the next query, because Android can report an event slightly late.
        since = now - OVERLAP_MS
        return screen.current in MicFirst.packages
    }

    companion object {
        const val CHECK_MS = 400L
        private const val LOOK_BACK_MS = 10_000L
        private const val OVERLAP_MS = 2_000L
    }
}
