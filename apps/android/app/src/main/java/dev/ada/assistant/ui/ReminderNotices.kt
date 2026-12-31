package dev.ada.assistant.ui

import android.Manifest
import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.PowerManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.core.app.NotificationCompat
import androidx.core.content.edit
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.BuildConfig
import dev.ada.assistant.R
import dev.ada.assistant.audio.OpenAda
import dev.ada.assistant.data.*
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * A phone notification when a reminder is due, also with ADA closed. The phone keeps only the time of
 * the next reminder. When that alarm rings it asks the server, which decides whether anything is due.
 * Reminder text is never stored here and stays hidden wherever Android hides private notifications.
 */
internal object ReminderNotices {
    const val OPEN = "dev.ada.assistant.OPEN_REMINDERS"
    private const val CHANNEL = "ada-reminders-v1"
    private const val ID = 4162
    private const val WAITING = "waiting"
    private val turn = Mutex()

    private fun saved(c: Context) = c.getSharedPreferences("ada-reminder-notices", Context.MODE_PRIVATE)
    private fun notifications(c: Context) = c.getSystemService(NotificationManager::class.java)
    private fun permitted(c: Context) = Build.VERSION.SDK_INT < 33 ||
        c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    fun on(c: Context) = saved(c).getString("binding", null) != null

    /** False when nobody is signed in or Android does not allow notifications. */
    suspend fun turnOn(c: Context): Boolean {
        val credential = AndroidSessionStore(c).readCredential() ?: return false
        if (!permitted(c) || notifications(c)?.areNotificationsEnabled() != true) return false
        // Reminders that were already waiting are in the inbox and are not announced again.
        saved(c).edit(commit = true) {
            clear(); putString("binding", ReminderPlan.binding(credential.identity, credential.dataEpoch))
            putLong("since", System.currentTimeMillis())
        }
        check(c, rang = false)
        return true
    }

    suspend fun turnOff(c: Context) = turn.withLock { forget(c); saved(c).edit(commit = true) { clear() } }

    private fun forget(c: Context) {
        c.getSystemService(AlarmManager::class.java)?.cancel(alarm(c))
        posted(c).forEach { notifications(c)?.cancel(it, ID) }
    }

    private fun posted(c: Context) = notifications(c)?.activeNotifications.orEmpty().filter { it.id == ID }.mapNotNull { it.tag }

    /** [rang] is true only for the alarm: opening ADA without a connection says nothing about a reminder. */
    suspend fun check(c: Context, rang: Boolean) = turn.withLock {
        val state = saved(c)
        val binding = state.getString("binding", null) ?: return@withLock
        val reader = ReminderReader(HttpAdaApi(6000), AndroidSessionStore(c), BuildConfig.DEBUG)
        var answer = reader.look(binding)
        if (rang && answer is ReminderAnswer.Found && answer.look.overdue) { delay(3000); answer = reader.look(binding) }
        val now = System.currentTimeMillis()
        val tries = state.getInt("tries", 0)
        when (answer) {
            // The switch stays as it was for the same person signing in again.
            ReminderAnswer.SignedOut -> {
                forget(c)
                val other = AndroidSessionStore(c).readCredential()
                if (other != null && ReminderPlan.binding(other.identity, other.dataEpoch) != binding) state.edit(commit = true) { clear() }
            }
            ReminderAnswer.Unreachable -> {
                val next = state.getLong("next", 0)
                if (next > now) ring(c, next + ReminderPlan.SETTLE)
                else if (next > 0 && rang) {
                    if (state.getLong("told", 0) != next) {
                        post(c, WAITING, "A reminder is due. ADA can't be reached right now, so open ADA later to read it.", next, quiet = false)
                        state.edit(commit = true) { putLong("told", next) }
                    }
                    state.edit(commit = true) { putInt("tries", tries + 1) }
                    ReminderPlan.retry(now, tries)?.let { ring(c, it) }
                }
            }
            is ReminderAnswer.Found -> {
                val look = answer.look
                val since = state.getLong("since", now)
                val seen = state.getStringSet("seen", emptySet()).orEmpty()
                val due = look.due.filter { it.available_at >= since }
                val quiet = WAITING in posted(c)
                due.filter { ReminderPlan.key(it) !in seen }.forEach { post(c, ReminderPlan.key(it), it.text.orEmpty(), it.available_at, quiet) }
                val current = due.map(ReminderPlan::key).toSet()
                posted(c).filter { it !in current }.forEach { notifications(c)?.cancel(it, ID) }
                val again = if (look.overdue) ReminderPlan.retry(now, tries) else null
                val at = listOfNotNull(look.next?.plus(ReminderPlan.SETTLE), again).minOrNull()
                state.edit(commit = true) {
                    putStringSet("seen", current)
                    putInt("tries", if (look.overdue) tries + 1 else 0)
                    putLong("next", look.next ?: 0)
                }
                if (at != null) ring(c, at) else c.getSystemService(AlarmManager::class.java)?.cancel(alarm(c))
            }
        }
    }

    private fun alarm(c: Context) = PendingIntent.getBroadcast(c, ID, Intent(c, ReminderReceiver::class.java).setAction(ReminderReceiver.DUE),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    private fun ring(c: Context, at: Long) {
        val alarms = c.getSystemService(AlarmManager::class.java) ?: return
        val exact = Build.VERSION.SDK_INT < 31 || alarms.canScheduleExactAlarms()
        try {
            if (exact) alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, alarm(c))
            else alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, alarm(c))
        } catch (_: SecurityException) { alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, alarm(c)) }
    }

    private fun post(c: Context, tag: String, text: String, at: Long, quiet: Boolean) {
        val manager = notifications(c) ?: return
        if (!permitted(c)) return
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Reminders", NotificationManager.IMPORTANCE_HIGH))
        val open = PendingIntent.getActivity(c, ID, OpenAda.intent(c).setAction(OPEN), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        fun base() = NotificationCompat.Builder(c, CHANNEL).setSmallIcon(R.drawable.ic_ada_notification)
            .setCategory(Notification.CATEGORY_REMINDER).setContentTitle("ADA reminder").setWhen(at).setShowWhen(true)
        manager.notify(tag, ID, base().setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(base().setContentText("You have a reminder").build())
            .setSilent(quiet).setAutoCancel(true).setContentIntent(open).build())
    }
}

/** The next reminder's alarm, and a new look after a restart or update, which both clear alarms. */
class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action !in setOf(DUE, Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED)) return
        val app = context.applicationContext
        if (!ReminderNotices.on(app)) return
        val result = goAsync()
        val awake = app.getSystemService(PowerManager::class.java)?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ada:reminder")
        awake?.acquire(45_000)
        CoroutineScope(Dispatchers.IO).launch {
            try { withTimeout(40_000) { ReminderNotices.check(app, rang = true) } }
            catch (_: Exception) { /* The inbox still has it. Opening ADA looks again. */ }
            finally { runCatching { if (awake?.isHeld == true) awake.release() }; result.finish() }
        }
    }
    companion object { const val DUE = "dev.ada.assistant.REMINDER_DUE" }
}

/** Looks again while ADA is open: after signing in or out, and whenever its reminders change. */
@Composable internal fun ReminderNoticeUpdates(vm: ChatViewModel, asked: Boolean, answered: () -> Unit) {
    val context = LocalContext.current.applicationContext
    val chat by vm.state.collectAsStateWithLifecycle()
    val reminders by vm.scheduling.state.collectAsStateWithLifecycle()
    LaunchedEffect(chat.account?.owner, chat.connecting, reminders.schedules, reminders.inbox, reminders.policy) {
        if (chat.connecting) return@LaunchedEffect
        delay(500)
        withContext(Dispatchers.IO) { runCatching { if (ReminderNotices.on(context)) ReminderNotices.check(context, rang = false) } }
    }
    val spaces = chat.scopes.items.isNotEmpty()
    LaunchedEffect(asked, chat.account?.owner, chat.capabilities, spaces) {
        if (asked && chat.account != null && chat.capabilities != null) {
            if (!spaces) delay(4000) // After a cold start the page needs a space to show its schedules.
            vm.navigate(ChatDestination.Schedules); answered()
        }
    }
}

@Composable internal fun ReminderNoticeSwitch() {
    val context = LocalContext.current.applicationContext
    val tasks = rememberCoroutineScope()
    var on by remember { mutableStateOf(ReminderNotices.on(context)) }
    var problem by remember { mutableStateOf("") }
    fun start() { tasks.launch {
        on = withContext(Dispatchers.IO) { runCatching { ReminderNotices.turnOn(context) }.getOrDefault(false) }
        problem = if (on) "" else "Not turned on. Allow notifications for ADA in Android settings, then try again."
    } }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { start() }
    AdaCard("On this phone", icon = AdaIcon.Bell, status = if (on) "On" else "Off", tone = if (on) AdaTone.Success else AdaTone.Quiet) {
        AdaToggle(on, "Notify me when a reminder is due", { wanted ->
            if (!wanted) tasks.launch { withContext(Dispatchers.IO) { ReminderNotices.turnOff(context) }; on = false; problem = "" }
            else if (Build.VERSION.SDK_INT >= 33) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
            else start()
        }, Modifier.testTag("reminder-notices"), switch = true)
        AdaHint("Works while ADA is closed. The text follows your phone's own setting for private notifications on the lock screen. If your ADA computer is off, you only see that a reminder is due.")
        if (problem.isNotEmpty()) AdaNotice(problem)
    }
}
