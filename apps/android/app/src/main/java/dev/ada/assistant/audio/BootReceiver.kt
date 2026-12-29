package dev.ada.assistant.audio

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import dev.ada.assistant.R

/**
 * After a reboot or app update, offers a tap to turn Hello Ada back on. Android 14+ does not
 * allow a microphone foreground service to start from these broadcasts, and the wake grant
 * needs a fresh owner check, so this never starts listening by itself.
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED && intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        if (!WakePreference(context).enabled.value) return
        HelloAdaOffNotice.post(context)
    }

    companion object {
        const val NOTIFICATION = 3205
    }
}

/** Tells the owner that listening ended without them turning it off. Tapping opens ADA, which re-arms. */
object HelloAdaOffNotice {
    private const val CHANNEL = "ada-hello-ada-restore-v1"

    fun post(context: Context, text: String = "Tap to turn Hello Ada back on") {
        if (Build.VERSION.SDK_INT >= 33 &&
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val manager = context.getSystemService(NotificationManager::class.java) ?: return
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Hello Ada restore", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(context, 3204, OpenAda.intent(context),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        manager.notify(BootReceiver.NOTIFICATION, NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_ada_notification)
            .setContentTitle("Hello Ada is off")
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setContentIntent(open)
            .setAutoCancel(true)
            .build())
    }
}
