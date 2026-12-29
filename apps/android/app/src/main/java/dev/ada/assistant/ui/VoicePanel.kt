package dev.ada.assistant.ui

import android.Manifest
import android.app.Activity
import android.media.AudioManager
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.BuildConfig
import dev.ada.assistant.audio.WakeTurn
import dev.ada.assistant.audio.pauseForCall
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.net.toUri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.util.UUID
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import android.content.Context
import android.os.PowerManager
import androidx.lifecycle.LifecycleEventObserver
import dev.ada.assistant.audio.HelloAdaService
import dev.ada.assistant.audio.WakeArmInputs
import dev.ada.assistant.audio.WakeArmPolicy
import dev.ada.assistant.audio.WakeAuthority
import dev.ada.assistant.audio.WakePreference
import dev.ada.assistant.audio.WakeProfile

@Composable fun VoicePanel(vm: ChatViewModel) {
    val state by vm.voice.state.collectAsStateWithLifecycle()
    val chat by vm.state.collectAsStateWithLifecycle()
    // Speaking does not generate touch events. Let the foreground view keep the display
    // awake while the user dictates, without changing any device or lock settings.
    if (state.keepScreenOn) {
        val host = LocalView.current
        DisposableEffect(host) {
            val previous = host.keepScreenOn
            host.keepScreenOn = true
            onDispose { host.keepScreenOn = previous }
        }
    }
    var expanded by remember(chat.conversation?.id) { mutableStateOf(false) }
    var shortAccepted by remember(chat.conversation?.id) { mutableStateOf(false) }
    val context = LocalContext.current
    val permissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val permanent = !granted && (context as? Activity)?.shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO) == false
        vm.voice.permissionResult(granted, permanent)
    }
    fun permission() {
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) vm.voice.permissionResult(true)
        else {
            vm.voice.permissionDialogLaunched()
            try { permissions.launch(Manifest.permission.RECORD_AUDIO) }
            catch (_: Exception) { vm.voice.discard() }
        }
    }
    LaunchedEffect(chat.requestedPanel) {
        if (chat.requestedPanel == ChatPanel.Voice) {
            expanded = true
            vm.requestPanel(null)
        }
    }
    // This opt-in is held only for the visible chat and exact listener lease.
    var draftLease by remember(chat.account,chat.conversation?.id) { mutableStateOf<UUID?>(null) }
    val life = LocalLifecycleOwner.current.lifecycle
    val window = LocalWindowInfo.current
    val manualOnly = chat.capabilities?.hands_free_voice == HANDS_FREE &&
        context.packageName.startsWith("dev.ada.validation.")
    val wake by HelloAdaService.status.collectAsStateWithLifecycle()
    LaunchedEffect(wake,state.longFormEnabled) {
        if (!state.longFormEnabled || WakeAuthority.current()?.leaseId != draftLease) draftLease = null
    }
    LaunchedEffect(life,chat.conversation?.id,manualOnly) {
        if (manualOnly) return@LaunchedEffect // The validation flow has its own separate capture protocol.
        life.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            try {
                HelloAdaService.foregroundCues.collect { signal ->
                    val grant = WakeAuthority.current()?.takeIf { it.leaseId == signal } ?: return@collect
                    val current = vm.state.value
                    val audio = vm.voice.state.value
                    val turn = WakeTurn(
                        optedIn = draftLease == signal,
                        visible = !expanded && window.isWindowFocused && context.unlocked() &&
                            life.currentState.isAtLeast(Lifecycle.State.RESUMED),
                        privateDisplay = context.privateDisplay(), currentLease = vm.wakeOwnerMatches(grant),
                        idle = !vm.voice.captureActive && !audio.playing && !audio.playbackLoading &&
                            !audio.modelWork && audio.draft == null && current.pending == null && current.draft.isEmpty(),
                        continuous = audio.longFormEnabled, canUseMicrophone = helloAdaPermissionsGranted(context),
                        inCall = pauseForCall(context.getSystemService(AudioManager::class.java).mode)
                    )
                    if (!turn.visible || !turn.currentLease || !turn.idle || turn.inCall) return@collect
                    if (turn.mayDraft() && vm.requestVoiceRecording()) vm.voice.permissionResult(true)
                    else if (turn.privateDisplay) expanded = true
                }
            } finally { draftLease = null }
        }
    }
    HelloAdaAutoArm(vm, state, chat)
    MicButton(onClick = {
        when {
            state.phase == VoicePhase.Recording -> vm.voice.stopCapture()
            vm.voice.captureActive -> Unit // Permission, language check or transcript: wait for it.
            state.localModelsIncluded && !state.localModelsInstalled && state.longFormSupported && !shortAccepted -> expanded = true
            vm.requestVoiceRecording() -> permission()
            else -> expanded = true // Voice controls show why recording could not start.
        }
    }, onLongClick = { expanded = true }, recording = state.phase == VoicePhase.Recording,
        modifier = Modifier.testTag("voice-toggle").semantics {
            stateDescription = when {
                vm.voice.captureActive -> "Recording or processing on device"
                state.draft != null -> "Transcript ready for review"
                state.playing || state.playbackLoading -> "Reply playback active"
                else -> if (expanded) "Open" else "Closed"
            }
        })
    // Final/recovered transcripts are reviewed in the ordinary composer. Controls
    // remain an explicit tap, including original-ASR inspection and discard.
    LaunchedEffect(state.draft?.transcript?.transcript_id) {
        if (state.draft != null) expanded = false
    }
    if (!expanded) return
    val canDismiss = !vm.voice.captureActive
    Dialog(
        onDismissRequest = { if (canDismiss) expanded = false },
        properties = DialogProperties(dismissOnBackPress = canDismiss, dismissOnClickOutside = canDismiss),
    ) {
        BoxWithConstraints(Modifier.fillMaxWidth().imePadding()) {
            AdaGlassSurface(Modifier.widthIn(max = AdaLayout.form).fillMaxWidth()
                .heightIn(max = (maxHeight - 24.dp).coerceAtLeast(96.dp)).testTag("voice-controls-dialog")) {
                Column(Modifier.padding(AdaSpacing.medium), verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Voice controls", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                        AdaIconButton(AdaIcon.Close, "Close voice controls", onClick = { expanded = false },
                            enabled = canDismiss, modifier = Modifier.testTag("voice-controls-close"))
                    }
                    Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()),
                        verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
                        if (!canDismiss) Text("Stop or discard the recording before closing.", style = MaterialTheme.typography.bodySmall)
                        VoiceControlsContent(vm, state, chat, draftLease, !manualOnly, { draftLease=it }) {
                            if (!state.longFormEnabled) shortAccepted = true
                            if (vm.requestVoiceRecording()) permission()
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable private fun VoiceControlsContent(vm: ChatViewModel, state: VoiceState, chat: ChatState,
    draftLease: UUID?, allowDraft: Boolean, chooseDraft: (UUID?) -> Unit, record: () -> Unit) {
    val context = LocalContext.current
    var discardDraft by remember { mutableStateOf(false) }
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    val host=LocalLifecycleOwner.current
    val wakeStatus by HelloAdaService.status.collectAsStateWithLifecycle()
    val wakePreference=remember { WakePreference(context) }
    val alwaysListen by wakePreference.enabled.collectAsStateWithLifecycle()
    var permissionDenied by remember { mutableStateOf(false) }
    fun turnWakeOn() { wakePreference.set(true); context.cancelHelloAdaRestoreNotice(); startHelloAda(context,vm,host.lifecycle) }
    val wakePermission=rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { grants ->
        permissionDenied = grants.isEmpty() || !helloAdaPermissionsGranted(context)
        if(!permissionDenied) turnWakeOn()
    }
    Eyebrow("On-device voice")
    Text(if (state.longFormEnabled) "Continuous local recording" else "Android short recording",
        style=MaterialTheme.typography.titleLarge, modifier=Modifier.testTag("voice-recording-mode"))
    Text(when {
        state.longFormEnabled -> "Tap the mic, pause as you speak, then tap again to finish. The screen stays awake while recording. Locking or leaving this chat interrupts it."
        !state.localModelsIncluded -> "Pauses may end your turn. Continuous recording needs the PersonalVoice APK."
        !state.longFormSupported -> "Pauses may end your turn. This server does not offer long voice messages."
        else -> "Pauses may end your turn. Use continuous English recording to talk through silence."
    }, style=MaterialTheme.typography.bodyMedium)
    if (state.localModelsIncluded && state.longFormSupported && !state.localModelsInstalled) {
        AdaButton({vm.voice.installModels()},Modifier.fillMaxWidth().testTag("voice-install-local"),
            enabled=!state.modelWork && !vm.voice.captureActive && state.draft==null) {
            Text(if(state.modelWork) "Verifying files…" else "Install bundled local speech files")
        }
        Text("Copies about 400 MiB from the app. Continuous recording will be selected after verification.",
            style=MaterialTheme.typography.bodySmall)
    }
    if(state.localModelsInstalled && state.longFormSupported) {
        AdaToggle(state.longFormEnabled,"Long-form local recording",vm.voice::longForm,
            Modifier.testTag("voice-long-form"), enabled=!state.modelWork && !vm.voice.captureActive && state.draft==null,switch=true)
    }
    if(state.localModelsInstalled && !vm.voice.captureActive) {
        HorizontalDivider()
        Eyebrow("Wake word")
        if (BuildConfig.DEBUG && context.packageName == "dev.ada.validation.studio.debug") {
            var timing by remember { mutableStateOf(WakeProfile.selected(context)) }
            AdaToggle(timing==WakeProfile.Short, "Recognize a shorter pause after Hello Ada", { short ->
                timing=WakeProfile.choose(context,if(short) WakeProfile.Short else WakeProfile.Baseline)
            }, enabled=!alwaysListen && WakeAuthority.listener()==null, switch=true)
            Text("Choose before arming. Shorter timing can help with a command immediately after the phrase. It can also cause more false wakes. The preview returns to short timing when the app process restarts.",
                style=MaterialTheme.typography.bodySmall)
        }
        AdaToggle(alwaysListen,"Always listen for Hello Ada",{ on ->
            if(on) {
                if(helloAdaPermissionsGranted(context)) turnWakeOn()
                else wakePermission.launch(helloAdaPermissions().toTypedArray())
            } else {
                wakePreference.set(false); WakeAuthority.revoke()
                context.stopService(Intent(context,HelloAdaService::class.java))
            }
        },Modifier.testTag("voice-always-listen"),enabled=!state.modelWork,switch=true)
        Text(wakeStatus,modifier=Modifier.testTag("voice-wake-status"))
        val active = WakeAuthority.current()?.takeIf { vm.wakeOwnerMatches(it) }
        if (alwaysListen && allowDraft && state.longFormEnabled && active != null) {
            AdaToggle(draftLease == active.leaseId,"Start a draft when I say Hello Ada",
                { chooseDraft(if(it) active.leaseId else null) },Modifier.testTag("wake-to-draft"),switch=true)
            Text("Close these controls and wait for the recording indicator after the phrase. Tap Stop, review and Send. This option resets when you leave the chat or lock the screen.",
                style=MaterialTheme.typography.bodySmall)
        }
        Text("Listens locally without saving audio. A detection vibrates and offers Open ADA. Unlock before recording. Stop listening turns off automatic re-arm.", style=MaterialTheme.typography.bodySmall)
        if(permissionDenied || (alwaysListen && !helloAdaPermissionsGranted(context))) {
            Text("Allow microphone and notifications in Android settings to use Hello Ada.",color=MaterialTheme.colorScheme.error)
            AdaTextButton({context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                "package:${context.packageName}".toUri()))}) {Text("Open app permissions")}
        } else if(alwaysListen && WakeAuthority.listener()==null) {
            AdaOutlinedButton({startHelloAda(context,vm,host.lifecycle)},enabled=!state.modelWork && chat.pending==null) {
                Text("Retry listening")
            }
        }
        HorizontalDivider()
    }
    Text("Review the transcript before sending. Audio stays on this phone.",style=MaterialTheme.typography.bodySmall)
    var engineDetails by remember { mutableStateOf(false) }
    AdaTextButton(onClick = { engineDetails = !engineDetails }, modifier = Modifier.testTag("voice-engine-details-toggle")) {
        Text(if (engineDetails) "Hide engine & model details" else "Engine & model details")
    }
    if (engineDetails) {
        Text("Recognition: ${if(state.longFormEnabled) "local continuous English" else "Android on-device service"} · ${speechAvailabilityLabel(state.availability)}", modifier = Modifier.testTag("voice-engine-status"))
        Text(if(state.voiceId?.startsWith("neural/")==true) "Playback: selected local neural voice from verified bundled files." else "Playback: installed offline Android voices. Android manages their model files; ADA does not verify their model digests.")
        Text(if(state.localModelsInstalled) "Verified bundled speech files installed. Continuous recording: ${if(state.longFormEnabled) "on" else "off"}." else if(state.localModelsIncluded) "Bundled local speech files are available to install explicitly." else "Additional local speech files are not included in this build.")
        Text("Voice names describe playback only, not recognition accuracy. Optional native speech is available only in explicitly prepared evaluation builds. Text entry remains available.")
        Text("Style: normal. This adapter offers voice and rate selection; no separate style or generated shorter reply is applied.")
        state.captureAdapter?.let { Text(it.id, style = MaterialTheme.typography.bodySmall) }
        state.playbackAdapter?.let { Text(it.id, style = MaterialTheme.typography.bodySmall) }
    }
    if (state.draftLoading) Text("Checking encrypted voice draft…")
    state.savedDraftConversation?.let { saved ->
        AdaOutlinedButton(onClick = { vm.openConversation(saved) }, modifier = Modifier.heightIn(min = AdaSpacing.touch)) { Text("Open saved voice draft") }
        AdaOutlinedButton(onClick = { discardDraft = true }, modifier = Modifier.heightIn(min = AdaSpacing.touch)) { Text("Discard saved voice draft") }
    }
    if (!state.enabled) {
        Text(if(chat.capabilities?.hasVoiceInput()==true) "Continuous recording is unavailable. You can type, reinstall local speech files or explicitly choose Android short recording." else "Reviewed voice input is unavailable on this server. You can type your message.")
        if(chat.capabilities?.hasVoiceInput()==true) AdaOutlinedButton(onClick={vm.voice.longForm(false)},modifier=Modifier.testTag("voice-choose-platform")) {Text("Choose Android short recording")}
    }
    else if (state.draft == null && !vm.voice.captureActive) {
        OutlinedTextField(state.language, vm.voice::language, label = { Text("Recognition language") }, supportingText = { Text("Installed on-device language, such as en-US") }, singleLine = true, modifier = Modifier.fillMaxWidth().testTag("voice-language"))
        if (state.availability != SpeechAvailability.Available) Text(when(state.availability) {
            SpeechAvailability.UnsupportedDevice -> "On-device recording requires Android 12 or later. Text entry remains available."
            SpeechAvailability.NoMicrophone -> "This device has no microphone. Text entry remains available."
            else -> "No on-device recognition engine is available. Text entry remains available."
        })
        AdaButton(onClick = { focus.clearFocus(); keyboard?.hide(); record() }, enabled = !state.modelWork && chat.pending == null && !state.saving && !state.draftLoading && state.savedDraftConversation == null, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-record")) { Text(if (!state.longFormEnabled && state.localModelsIncluded && !state.localModelsInstalled) "Use short recording instead" else "Record voice") }
    }
    if (vm.voice.captureActive) {
        Text("${voicePhaseLabel(state.phase)} · ${state.durationMs / 1000}s · limit ${if(state.longFormEnabled) "2h / 32,768 characters" else "60s"}", modifier = Modifier.testTag("voice-recording-state"))
        if (state.phase == VoicePhase.Recording) AdaButton(onClick = vm.voice::stopCapture, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-stop-recording")) { Text("Stop recording") }
        AdaOutlinedButton(onClick = vm.voice::discard, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-discard-recording")) { Text("Discard recording") }
    }
    state.notice?.let { AdaNotice(it, Modifier.testTag("voice-notice")) }
    if (state.phase == VoicePhase.Denied && state.permissionPermanent) AdaOutlinedButton(onClick = {
        context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:${context.packageName}".toUri()))
    }, modifier = Modifier.heightIn(min = AdaSpacing.touch)) { Text("Open microphone settings") }
    state.draft?.let { draft ->
        if(draft.transcript.isLong() && draft.reviewedText.codePointCount(0,draft.reviewedText.length)>4000) {
            var start by remember(draft.transcript.transcript_id) { mutableStateOf("0") }
            var end by remember(draft.transcript.transcript_id) { mutableStateOf("4000") }
            Text("Choose an exact excerpt for this reply. Send retains the full reviewed story; only the selected excerpt enters model context. Positions count Unicode characters from zero.")
            OutlinedTextField(start,{start=it},label={Text("Context start")},modifier=Modifier.testTag("voice-context-start"))
            OutlinedTextField(end,{end=it},label={Text("Context end (exclusive)")},modifier=Modifier.testTag("voice-context-end"))
            AdaOutlinedButton(onClick={ val a=start.toIntOrNull(); val b=end.toIntOrNull(); if(a!=null && b!=null) vm.voice.chooseContext(a,b) },modifier=Modifier.testTag("voice-context-select")) { Text("Review this excerpt") }
            draft.contextText()?.let { Text("Exact reply context:"); SafeChatText(it,links=false) }
        }

        Text("Review generated transcript", style = MaterialTheme.typography.titleMedium)
        Text("Speech recognition may mishear words. Only your approved wording becomes the conversational input.")
        var showOriginal by remember(draft.transcript.transcript_id) { mutableStateOf(false) }
        AdaTextButton(onClick = { showOriginal = !showOriginal }, modifier = Modifier.heightIn(min = AdaSpacing.touch)) { Text(if (showOriginal) "Hide original ASR words" else "Original ASR words (generated)") }
        if (showOriginal) SafeChatText(draft.transcript.original_text, links = false)
        OutlinedTextField(draft.reviewedText, vm.voice::edit, label = { Text("Reviewed wording") }, supportingText = { Text("${draft.reviewedText.codePointCount(0, draft.reviewedText.length)}/4000 characters") }, enabled = chat.pending == null, modifier = Modifier.fillMaxWidth().testTag("voice-review"))
        AdaToggle(draft.approved, "I approve this wording for this conversation", vm.voice::approve, Modifier.testTag("voice-approve"), enabled = chat.pending == null && voiceTextValid(draft.reviewedText))
        if (state.saving) Text("Saving encrypted review draft…")
        if (state.fault != null && !state.saving) AdaOutlinedButton(onClick = vm.voice::saveAgain, modifier = Modifier.heightIn(min = AdaSpacing.touch)) { Text("Try saving draft again") }
        AdaButton(onClick = vm::sendReviewedVoice, enabled = vm.voice.approvedDraft() != null, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-send")) { Text("Send reviewed voice") }
        AdaOutlinedButton(onClick = { discardDraft = true }, enabled = !state.saving && chat.pending == null, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-discard")) { Text("Discard voice draft") }
    }
    if(state.longFormEnabled && !vm.voice.captureActive && state.draft==null) {
        Text("For this voice story")
        FlowRow { listOf("listen" to "Just listen","questions" to "Gentle questions","suggestions" to "Practical suggestions").forEach { (key,label) -> AdaChoiceChip(state.conversationStyle==key,label,{vm.voice.conversationStyle(key)}) } }
        Text("Expression choices apply to the next long-form voice turn. They do not save memories or change curiosity consent.",style=MaterialTheme.typography.bodySmall)
    }
    Text("Reply playback", style = MaterialTheme.typography.titleMedium)
    AdaToggle(state.conversationPlayback,"Conversation mode · read completed replies aloud",vm.voice::conversationPlayback,Modifier.testTag("voice-conversation-mode"))
    Text("Reply playback stops on leaving ADA or locking the screen. Sources and the full saved reply remain on screen.",style=MaterialTheme.typography.bodySmall)
    if(state.localModelsIncluded) {
        Text("Private speech models",style=MaterialTheme.typography.titleMedium)
        Text("Local evaluation: about 400 MiB plus runtime. Installation copies verified data from this APK; it makes no network request. Native quality, battery and redistribution gates are recorded separately.",style=MaterialTheme.typography.bodySmall)
        if(state.localModelsInstalled) {
            AdaOutlinedButton(onClick={ vm.voice.installModels() },enabled=!state.modelWork && !vm.voice.captureActive && state.draft == null,modifier=Modifier.testTag("voice-install-local")) { Text("Verify local speech files") }
            AdaOutlinedButton(onClick={ vm.voice.installModels(true) },enabled=!state.modelWork && !vm.voice.captureActive && state.draft == null,modifier=Modifier.testTag("voice-remove-local")) { Text("Remove local speech files") }
            Text("Long-form limit: 2 hours or 32,768 characters; up to 512 internal segments. Full reviewed wording is retained. Choose a context excerpt of up to 4,000 characters when needed before Send. The server prompt byte budget can require a shorter excerpt; a rejection keeps the draft editable.",style=MaterialTheme.typography.bodySmall)
            if (dev.ada.assistant.BuildConfig.DEBUG && context.packageName.startsWith("dev.ada.validation.")) {
                if (context.packageName != "dev.ada.validation.studio.debug") {
                    var profile by remember { mutableStateOf(WakeProfile.selected(context)) }
                    Text("Wake trial · ${profile.label}")
                    Text("Stop listening to change one setting. Choices reset after process exit. No training clips are stored.")
                    WakeProfile.entries.forEach { candidate ->
                        AdaTextButton({profile=WakeProfile.choose(context,candidate)},enabled=!alwaysListen && profile!=candidate) {
                            Text(candidate.label)
                        }
                    }
                }
                var offline by remember { mutableStateOf(wakePreference.offlineEnabled) }
                AdaToggle(offline, "Keep local wake cues while the server is offline", { on ->
                    if (!on && alwaysListen) wakePreference.set(false)
                    wakePreference.setOffline(on)
                    offline = wakePreference.offlineEnabled
                }, Modifier.testTag("voice-local-offline"), enabled = !alwaysListen || offline, switch = true)
                Text("Choose before arming. Offline listening allows only a vibration and a generic notice. Remote sign-out is detected after reconnect. Stop listening works immediately.",
                    style = MaterialTheme.typography.bodySmall)
            }
            if(alwaysListen && context.getSystemService(PowerManager::class.java)?.isIgnoringBatteryOptimizations(context.packageName)==false) {
                Text("Some phones may stop listening to save battery. Measure with your normal settings before considering any change.",style=MaterialTheme.typography.bodySmall,modifier=Modifier.testTag("voice-battery-hint"))
                AdaOutlinedButton(onClick={
                    context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,"package:${context.packageName}".toUri()))
                },modifier=Modifier.heightIn(min=AdaSpacing.touch).testTag("voice-battery-settings")) { Text("Open app settings") }
            }
        }
    } else Text("Additional local speech models are not included in this build. Platform speech stays available.",style=MaterialTheme.typography.bodySmall)
    if (state.voices.isEmpty()) Text("No installed offline playback voice is available. Replies remain readable.")
    else {
        if(state.voices.any { it.id=="neural/1" }) AdaOutlinedButton(onClick={vm.voice.selectVoice("neural/1")},modifier=Modifier.testTag("voice-choose-bella")) { Text("Choose Bella · calm feminine voice") }
        var menu by remember { mutableStateOf(false) }
        Box {
            AdaOutlinedButton(onClick = { menu = true }, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-choice")) { Text(state.voices.firstOrNull { it.id == state.voiceId }?.label ?: "Choose playback voice") }
            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                state.voices.forEach { voice -> DropdownMenuItem(text = { Text(voice.label) }, onClick = { vm.voice.selectVoice(voice.id); menu = false }, modifier = Modifier.heightIn(min = AdaSpacing.touch).semantics { selected = state.voiceId == voice.id }) }
            }
        }
        FlowRow { listOf(.75f, 1f, 1.25f, 1.5f).forEach { speed -> AdaChoiceChip(speed == state.speed, "${speed}×", { vm.voice.speed(speed) }) } }
        if (state.voiceId == null) Text("The selected voice or language is unavailable. Choose a local alternative or continue with text.")
        AdaOutlinedButton(onClick = vm.voice::previewVoice, enabled = state.voiceId != null && !vm.voice.captureActive,
            modifier = Modifier.testTag("voice-preview")) { Text("Preview voice") }
    }
    if (state.playing || state.playbackLoading) AdaButton(onClick = vm.voice::stopPlayback, modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("voice-stop-playback")) { Text("Stop playback") }
    if (state.history.isNotEmpty()) {
        var historyOpen by remember { mutableStateOf(false) }
        AdaTextButton(onClick = { historyOpen = !historyOpen }, modifier = Modifier.heightIn(min = AdaSpacing.touch)) { Text("Recent reviewed voice inputs (up to 25)") }
        if (historyOpen) state.history.forEach { VoiceLineageCard(it) }
    }
    if (discardDraft) AdaConfirmation("Discard this voice draft?", "This removes the saved transcript review from this device. It does not cancel a submitted message or delete server history.", "Discard draft", { discardDraft = false }, { discardDraft = false; vm.voice.discard() }, "voice-discard")

}

private fun helloAdaPermissions() = buildList {
    add(Manifest.permission.RECORD_AUDIO)
    if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
}

private fun helloAdaPermissionsGranted(context: Context) =
    helloAdaPermissions().all { context.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

private fun Context.cancelHelloAdaRestoreNotice() {
    getSystemService(android.app.NotificationManager::class.java)?.cancel(dev.ada.assistant.audio.BootReceiver.NOTIFICATION)
}

/** Fresh owner/conversation check, then the visible-start microphone service. */
private fun startHelloAda(context: Context, vm: ChatViewModel, lifecycle: Lifecycle) {
    if (!lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return
    vm.armHelloAda(WakePreference(context).offlineEnabled) { allowed ->
        if (allowed && lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
            try { ContextCompat.startForegroundService(context, Intent(context, HelloAdaService::class.java)) }
            catch (_: Exception) { WakeAuthority.revoke() }
        } else WakeAuthority.revoke()
    }
}

/** With the switch on, re-arms once per app resume and conversation while ADA is open. */
@Composable private fun HelloAdaAutoArm(vm: ChatViewModel, state: VoiceState, chat: ChatState) {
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
    LaunchedEffect(switchOn, resumed, view, wakeStatus, busy, state.localModelsInstalled) {
        val inputs = WakeArmInputs(
            switchOn = switchOn, resumed = resumed, conversationOpen = chat.conversation != null,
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

private fun speechAvailabilityLabel(value: SpeechAvailability) = when (value) {
    SpeechAvailability.Available -> "engine available; selected language checked when recording"
    SpeechAvailability.UnsupportedDevice -> "requires Android 12 or later"
    SpeechAvailability.NoMicrophone -> "microphone unavailable"
    SpeechAvailability.NoEngine -> "engine unavailable"
}

@Composable fun ReadReplyButton(vm: ChatViewModel, request: UUID) {
    val state by vm.voice.state.collectAsStateWithLifecycle()
    if (state.voices.isNotEmpty()) AdaTextButton(onClick = { vm.voice.play(request) }, enabled = !vm.voice.captureActive && state.voiceId != null,
        modifier = Modifier.heightIn(min = AdaSpacing.touch).testTag("read-reply-$request")) { Text("Read reply") }
}

@Composable fun VoiceLineageCard(row: VoiceLineageDto) {
    Card(Modifier.fillMaxWidth().testTag("voice-lineage-${row.request_id}")) { Column(Modifier.padding(AdaSpacing.medium), verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
        Text("Reviewed voice input", style = MaterialTheme.typography.titleSmall)
        Text("Original recognition · generated interpretation")
        SafeChatText(row.original_text, links = false)
        Text("Approved wording · explicit user endorsement")
        SafeChatText(row.reviewed_text, links = false)
        Text("${row.language} · ${row.duration_ms}ms · ${row.engine_version} (client reported)", style = MaterialTheme.typography.bodySmall)
        Text("Audio was not received by the server. No server audio hash exists.", style = MaterialTheme.typography.bodySmall)
    } }
}

@Composable fun LongVoiceLineageCard(row: LongVoiceLineageDto) {
    Card(Modifier.fillMaxWidth().testTag("long-voice-lineage-${row.request_id}")) { Column(Modifier.padding(AdaSpacing.medium),verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)) {
        Text("Reviewed voice story",style=MaterialTheme.typography.titleMedium)
        Text("Original recognition · generated interpretation")
        SafeChatText(row.transcript.segments.joinToString(" ") { it.text },links=false)
        Text("Full reviewed wording · explicit endorsement")
        SafeChatText(row.reviewed_text,links=false)
        Text("Only the explicitly selected excerpt entered this reply's model context. The full story is retained without automatic factual-memory promotion.")
        Text("${row.transcript.language} · ${row.transcript.duration_ms}ms · engine/model client reported. Server received no audio.",style=MaterialTheme.typography.bodySmall)
    } }
}
