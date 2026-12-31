package dev.ada.assistant.ui

import android.media.AudioManager
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.audio.*
import java.util.UUID
import kotlinx.coroutines.*

/**
 * Speaks ADA's answer when the question was spoken. A typed question gets a silent answer.
 * The answer to an ordinary "Hello Ada" message is read by [WakeConversation].
 */
internal class ReplyReader(private val vm: ChatViewModel, private val mayTalk: () -> Boolean) {
    private var said: Pair<UUID, CalendarStep>? = null

    suspend fun run(): Unit = coroutineScope {
        launch { vm.calendar.state.collect(::calendar) }
        launch { vm.state.collect(::chat) }
    }

    private fun calendar(now: CalendarAnswerState) {
        val id = now.id
        if (id == null || now.step == CalendarStep.Idle) {
            // The answer has left the screen, so ADA stops saying it.
            said?.let { if (vm.voice.state.value.playbackRequest == it.first) vm.voice.stopPlayback() }
            said = null
            return
        }
        if (now.busy || now.step == CalendarStep.Asking || !now.spoken || said == id to now.step) return
        said = id to now.step
        if (!mayTalk()) return
        val words = if (now.mail) (if (now.step == CalendarStep.Answered) "What I found in your inbox is on your screen." else "I couldn’t check your mail. The reason is on your screen.")
            else spokenCalendarReply(calendarReply(now))
        vm.voice.say(id, words)
    }

    private fun chat(now: ChatState) {
        val request = vm.readNext ?: return
        if (now.pending?.message?.body?.request_id == request || now.sources[request]?.response == null) return
        vm.readTaken(request)
        val voice = vm.voice.state.value
        if (now.destination == ChatDestination.Chat && now.draft.isEmpty() && voice.draft == null && !vm.voice.captureActive && mayTalk()) vm.voice.play(request)
    }
}

@Composable fun SpokenReplies(vm: ChatViewModel) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val on by remember { WakePreference(context).aloud }.collectAsStateWithLifecycle()
    LaunchedEffect(on, lifecycle) {
        if (!on) return@LaunchedEffect
        val reader = ReplyReader(vm) { context.unlocked() && context.privateDisplay() &&
            !pauseForCall(context.getSystemService(AudioManager::class.java).mode) }
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) { reader.run() }
    }
}
