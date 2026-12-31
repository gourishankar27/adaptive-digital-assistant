package dev.ada.assistant.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.core.content.ContextCompat
import androidx.core.net.toUri
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.audio.HelloAdaService
import dev.ada.assistant.audio.MicFirst
import dev.ada.assistant.audio.OpenAda
import dev.ada.assistant.audio.WakeArmInputs
import dev.ada.assistant.audio.WakeArmPolicy
import dev.ada.assistant.audio.WakeAuthority
import dev.ada.assistant.audio.WakePreference
import java.util.UUID

/** The owner grants this in Android settings. Until then a wake offers a tap instead of opening ADA. */
@Composable fun HelloAdaOpenPermission() {
    val context = LocalContext.current
    var allowed by remember { mutableStateOf(OpenAda.allowed(context)) }
    LifecycleResumeEffect(Unit) { allowed = OpenAda.allowed(context); onPauseOrDispose { } }
    if (allowed) {
        Text("Hello Ada can open ADA while the phone is unlocked.", style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("voice-wake-open-allowed"))
        return
    }
    Text("Optional. On Samsung, “Appear on top” can let ADA open when you say Hello Ada. This is a broad Android permission. ADA draws no overlays. Leave it off to get a notification you can tap.", modifier = Modifier.testTag("voice-wake-open-needed"))
    AdaButton(onClick = {
        val page = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, "package:${context.packageName}".toUri())
        runCatching { context.startActivity(page) }
    }, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-wake-open-allow")) { Text("Let Hello Ada open ADA") }
}

/** Samsung Voice Recorder will not start while another app listens, so ADA has to notice it opening. */
@Composable fun HelloAdaMicFirstPermission() {
    val context = LocalContext.current
    if (!remember { MicFirst.installed(context) }) return
    var allowed by remember { mutableStateOf(MicFirst.allowed(context)) }
    LifecycleResumeEffect(Unit) { allowed = MicFirst.allowed(context); onPauseOrDispose { } }
    if (allowed) {
        Text("Hello Ada pauses while Voice Recorder is open.", style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("voice-wake-mic-first-allowed"))
        return
    }
    Text("Voice Recorder will not record while ADA is listening. With Android’s “Usage data access”, ADA can pause when you open it. This is a broad permission that shows ADA which apps you open. ADA only checks for Voice Recorder, on this phone, and keeps no record.", modifier = Modifier.testTag("voice-wake-mic-first-needed"))
    AdaButton(onClick = {
        val page = Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS, "package:${context.packageName}".toUri())
        runCatching { context.startActivity(page) }
            .onFailure { runCatching { context.startActivity(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS)) } }
    }, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-wake-mic-first-allow")) { Text("Pause for Voice Recorder") }
}

internal fun helloAdaPermissions() = buildList {
    add(Manifest.permission.RECORD_AUDIO)
    if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
}

internal fun helloAdaPermissionsGranted(context: Context) =
    helloAdaPermissions().all { context.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

internal fun Context.cancelHelloAdaRestoreNotice() {
    getSystemService(android.app.NotificationManager::class.java)?.cancel(dev.ada.assistant.audio.BootReceiver.NOTIFICATION)
}

/** Fresh owner/conversation check, then the visible-start microphone service. */
internal fun startHelloAda(context: Context, vm: ChatViewModel, lifecycle: Lifecycle) {
    if (!lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return
    vm.armHelloAda(WakePreference(context).offlineEnabled) { allowed ->
        if (allowed && lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
            try { ContextCompat.startForegroundService(context, Intent(context, HelloAdaService::class.java)) }
            catch (_: Exception) { WakeAuthority.revoke() }
        } else WakeAuthority.revoke()
    }
}

/** With the switch on, re-arms once per app resume and conversation while ADA is open. No chat needs to be open. */
@Composable fun HelloAdaAutoArm(vm: ChatViewModel) {
    val state by vm.voice.state.collectAsStateWithLifecycle()
    val chat by vm.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val switchOn by remember { WakePreference(context).enabled }.collectAsStateWithLifecycle()
    val wakeStatus by HelloAdaService.status.collectAsStateWithLifecycle()
    var resumes by remember { mutableIntStateOf(0) }
    var resumed by remember { mutableStateOf(false) }
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) { resumes++; resumed = true }
            else if (event == Lifecycle.Event.ON_PAUSE) resumed = false
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    // Verifying or reinstalling speech files revokes the wake; finishing that is a new view too.
    var modelRuns by remember { mutableIntStateOf(0) }
    LaunchedEffect(state.modelWork) { if (!state.modelWork) modelRuns++ }
    var attempted by remember { mutableStateOf<Triple<Int, Int, UUID?>?>(null) }
    val view = Triple(resumes, modelRuns, chat.conversation?.id)
    val busy = chat.pending != null || vm.voice.captureActive || state.modelWork
    val ready = vm.wakeConversation() != null
    LaunchedEffect(switchOn, resumed, view, wakeStatus, busy, state.localModelsInstalled, ready) {
        val inputs = WakeArmInputs(
            switchOn = switchOn, resumed = resumed, conversationReady = ready,
            modelsInstalled = state.localModelsInstalled, permissionsGranted = helloAdaPermissionsGranted(context),
            grantActive = WakeAuthority.listener() != null, audioOrRequestBusy = busy, attemptedForThisView = attempted == view,
        )
        if (WakeArmPolicy.shouldAutoArm(inputs)) {
            attempted = view
            context.cancelHelloAdaRestoreNotice()
            startHelloAda(context, vm, lifecycle)
        }
    }
}
