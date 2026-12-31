package dev.ada.assistant.ui

import android.content.Context
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.PowerManager
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.BuildConfig
import dev.ada.assistant.audio.*
import dev.ada.assistant.data.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.filterNotNull
import java.util.UUID

const val WAKE_GREETING = "What do you have in mind?"

/** What to do with the words heard after the greeting. */
internal enum class WakeWords { Send, Review }

/**
 * Speech after a wake is sent without a tap only over the server's unreviewed-speech route, which
 * keeps it labelled as unreviewed and out of memory. Everything else waits in the message box.
 */
internal fun wakeWords(text: String, durationMs: Long, serverAccepts: Boolean, connected: Boolean) =
    if (serverAccepts && durationMs in 1..60_000 && eligibleSpoken(text) && !(connected && temporaryIntent(text))) WakeWords.Send
    else WakeWords.Review

/**
 * One turn after "Hello Ada": open the chat, ask, listen, send. The greeting finishes before the
 * microphone opens, and playback pauses the wake listener, so ADA never hears her own voice.
 */
internal class WakeConversation(
    private val vm: ChatViewModel,
    private val clock: () -> Long,
    /** Unlocked, on this phone's own screen, in front, and not in a call. */
    private val mayTalk: () -> Boolean,
    /** The screen is on and unlocked, so a turn cut off before listening may start over. */
    private val mayRepeat: () -> Boolean,
    /** The owner wants answers read aloud. */
    private val aloud: () -> Boolean = { true },
    /** True: the microphone is open. False: the greeting could not be spoken. */
    private val cue: (Boolean) -> Unit,
) {
    private fun voice() = vm.voice.state.value
    private fun idle() = voice().let { !vm.voice.captureActive && !it.playing && !it.playbackLoading && !it.modelWork &&
        it.draft == null && !it.saving && !it.draftLoading } && vm.state.value.let { it.pending == null && it.draft.isEmpty() }

    private var listening = false
    /** A pause ended the turn. A tap on Stop means the person wants to look first. */
    private var paused = false

    /**
     * Opening ADA a second time, such as from her notification, pauses the screen for a moment and
     * cancels this turn. Nothing has been recorded before [listen], so the same wake may start over.
     */
    suspend fun answer(call: WakeCall) {
        if (!WakeCalls.take(call, clock()) || !mayTalk()) return
        listening = false
        try { turn(call) }
        catch (cancelled: CancellationException) {
            if (!listening && mayRepeat()) WakeCalls.again(call, clock())
            throw cancelled
        }
    }

    private suspend fun turn(call: WakeCall) {
        val grant = chat(call) ?: return
        // A chat that has just opened is still reading its saved draft and choosing a recorder.
        withTimeoutOrNull(VOICE_READY_MS) { while (voice().let { it.draftLoading || !it.enabled || !it.longFormEnabled }) delay(STEP_MS) }
        if (!idle()) { say("Finish or clear the current message, then say Hello Ada again."); return }
        if (!voice().longFormEnabled) { say("Turn on continuous recording in Voice to talk after Hello Ada."); return }
        try {
            if (!greet() || !mayTalk() || !vm.wakeOwnerMatches(grant) || !idle()) { vm.voice.wakeNotice(null); return }
            vm.calendar.settle(open = true)
            vm.reminders.clear()
            listening = true
            listen()
            // A calendar question was taken before it became a draft. ReplyReader reads its answer.
            if (vm.calendar.state.value.step != CalendarStep.Idle) { vm.voice.wakeNotice(null); return }
            if (vm.reminders.state.value.step != ReminderStep.Idle) { say(CHECK_REMINDER); return }
            val draft = voice().draft
            if (draft == null) {
                say(if (!mayTalk()) null else if (voice().phase == VoicePhase.Error) voice().notice else "I didn't hear anything. Say Hello Ada to try again.")
                return
            }
            deliver(draft)
        } catch (cancelled: CancellationException) {
            vm.voice.stopPlayback()
            if (vm.voice.captureActive) vm.voice.discard()
            vm.voice.wakeNotice(null)
            throw cancelled
        }
    }

    /** Opening ADA may first renew the sign-in, which closes and reopens the chat. */
    private suspend fun chat(call: WakeCall): WakeAuthority.Grant? {
        var asked = false
        return withTimeoutOrNull(OPEN_MS) {
            while (true) {
                if (!mayTalk()) return@withTimeoutOrNull null
                val chat = vm.state.value
                val grant = WakeAuthority.current()
                if (grant != null && grant.identity == call.identity && grant.dataEpoch == call.dataEpoch && vm.wakeOwnerMatches(grant))
                    return@withTimeoutOrNull grant
                if (!asked && chat.account != null && !chat.connecting && chat.destination != ChatDestination.Chat) {
                    asked = true
                    // Opening a loaded chat again would clear it for a moment, which ends Hello Ada.
                    if (chat.conversation?.id == call.conversation) vm.navigate(ChatDestination.Chat)
                    else vm.openConversation(call.conversation)
                }
                delay(STEP_MS)
            }
            @Suppress("UNREACHABLE_CODE") null
        }
    }

    private suspend fun greet(): Boolean {
        vm.voice.wakeNotice(WAKE_GREETING)
        withTimeoutOrNull(VOICE_READY_MS) { while (voice().voiceId == null) delay(STEP_MS) }
        var spoken = false
        // Stopping playback does not report an end, so watch the player as well.
        if (vm.voice.greet(WAKE_GREETING) { spoken = it }) withTimeoutOrNull(GREETING_MS) { while (voice().playing) delay(STEP_MS) }
        if (!spoken) { vm.voice.stopPlayback(); cue(false) }
        delay(QUIET_MS)
        return true
    }

    private suspend fun listen() {
        if (!vm.requestVoiceRecording()) return
        vm.voice.permissionResult(true)
        var opened: Long? = null
        var words = ""
        var last: Long? = null
        paused = false
        while (vm.voice.captureActive) {
            if (!mayTalk()) { vm.voice.discard(); break }
            if (voice().phase == VoicePhase.Recording) {
                val start = opened ?: clock().also { opened = it; cue(true) }
                val heard = voice().partialText.orEmpty()
                if (heard.isNotBlank() && spokenKey(heard) != spokenKey(words)) { words = heard; last = clock() - start }
                val elapsed = clock() - start
                val quiet = last?.let { minOf(elapsed - it, vm.voice.quietMs ?: Long.MAX_VALUE) } ?: 0
                vm.voice.wakeNotice(if (quiet < 1_500) LISTENING
                    else "Done in ${((SPEECH_PAUSE_MS - quiet + 999) / 1_000).coerceAtLeast(1)} · keep talking, or tap Stop to check first")
                // Someone who talks for more than a minute is never cut off. Those words then wait for a tap.
                when (captureDeadline(elapsed, last, vm.voice.quietMs, LONG_VOICE_DURATION)) {
                    "drop" -> { vm.voice.discard(); break }
                    "finish" -> { paused = true; vm.voice.stopCapture() }
                }
            }
            delay(STEP_MS)
        }
    }

    private suspend fun deliver(draft: VoiceDraft) {
        val text = draft.transcript.original_text
        val chat = vm.state.value
        val grant = WakeAuthority.current()?.takeIf { vm.wakeOwnerMatches(it) }
        // The words follow the same rule as other spoken turns. Saving the reminder still needs a tap.
        if (grant != null && mayTalk() && vm.wakeSessionMatches(grant) && vm.askReminder(text)) {
            vm.voice.discard()
            say(CHECK_REMINDER)
            return
        }
        val model = draft.transcript.modelSha256?.takeIf { it in SPOKEN_ENGINES }
        val send = paused && grant != null && model != null && mayTalk() && wakeWords(text, draft.transcript.duration_ms, vm.wakeSessionMatches(grant),
            chat.capabilities?.connected_protocol == CONNECTED) == WakeWords.Send
        val hold = if (send) vm.holdWake(grant!!) else null
        // An edit or a tap on Send while checking belongs to the person, not to this turn.
        if (hold == null || !mayTalk() || voice().draft?.let { it.transcript == draft.transcript && it.reviewedText == draft.reviewedText } != true) {
            say(if (voice().draft != null) "Check your words, then tap Send." else null)
            return
        }
        vm.voice.discard()
        withTimeoutOrNull(STORE_MS) { while (voice().draft != null) delay(STEP_MS) }
        if (voice().draft != null) { say("Check your words, then tap Send."); return }
        val turn = hold.turn(grant!!.scope, text, draft.transcript.duration_ms, model!!)
        vm.submitWake(grant, turn) { mayTalk() }
        if (vm.state.value.pending == null) { vm.updateComposerDraft(text); say("Check your words, then tap Send.") }
        else { vm.voice.wakeNotice("Waiting for the answer"); readAnswer(turn.request_id) }
    }

    /** Only while the phone stays unlocked and ADA stays in front. The text is on screen either way. */
    private suspend fun readAnswer(request: UUID) {
        withTimeoutOrNull(ANSWER_MS) { while (mayTalk() && vm.state.value.pending?.message?.body?.request_id == request) delay(STEP_MS) }
        if (!aloud() || !mayTalk() || !idle() || vm.state.value.sources[request]?.response == null) { vm.voice.wakeNotice(null); return }
        vm.voice.wakeNotice("Reading the answer · tap Stop to end")
        vm.voice.play(request)
        while (voice().playing || voice().playbackLoading) {
            if (!mayTalk()) { vm.voice.stopPlayback(); break }
            delay(STEP_MS)
        }
        vm.voice.wakeNotice(null)
    }

    private suspend fun say(text: String?) {
        vm.voice.wakeNotice(text)
        if (text != null) { delay(NOTICE_MS); if (voice().wakeNotice == text) vm.voice.wakeNotice(null) }
    }

    companion object {
        const val LISTENING = "Listening · I answer after 5 quiet seconds"
        const val CHECK_REMINDER = "Check the reminder, then tap Set reminder."
        const val STEP_MS = 80L
        const val OPEN_MS = 15_000L
        const val VOICE_READY_MS = 2_000L
        const val GREETING_MS = 8_000L
        const val QUIET_MS = 250L
        const val STORE_MS = 3_000L
        const val ANSWER_MS = 180_000L
        const val NOTICE_MS = 6_000L
    }
}

private fun Context.mayTalk() = unlocked() && privateDisplay() && helloAdaPermissionsGranted(this) &&
    !pauseForCall(getSystemService(AudioManager::class.java).mode)

/** Regular app only. The validation builds keep their separate hands-free trial. */
internal fun wakeTalkSupported(context: Context) = WakeProfile.regularApp(BuildConfig.DEBUG, context.packageName)

@Composable fun HelloAdaConversation(vm: ChatViewModel) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val on by remember { WakePreference(context).talk }.collectAsStateWithLifecycle()
    LaunchedEffect(on, lifecycle) {
        if (!on || !wakeTalkSupported(context)) { WakeCalls.clear(); return@LaunchedEffect }
        val talk = WakeConversation(vm, SystemClock::elapsedRealtime,
            { context.mayTalk() && lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) },
            { context.unlocked() && context.getSystemService(PowerManager::class.java).isInteractive },
            { WakePreference(context).aloud.value }) { listening ->
            // A tone would be recorded once the microphone is open, so that moment is only felt.
            if (listening) context.getSystemService(Vibrator::class.java)?.vibrate(VibrationEffect.createOneShot(40, VibrationEffect.DEFAULT_AMPLITUDE))
            else launch {
                val tone = runCatching { ToneGenerator(AudioManager.STREAM_NOTIFICATION, 40) }.getOrNull()
                try { tone?.startTone(ToneGenerator.TONE_PROP_BEEP, 90); delay(150) } finally { tone?.release() }
            }
        }
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            WakeCalls.waiting.filterNotNull().collect { talk.answer(it) }
        }
    }
}
