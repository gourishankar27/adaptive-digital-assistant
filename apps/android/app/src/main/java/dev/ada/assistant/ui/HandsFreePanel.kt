package dev.ada.assistant.ui

import android.app.KeyguardManager
import android.content.Context
import android.hardware.display.DisplayManager
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.SystemClock
import android.view.Display
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.BuildConfig
import dev.ada.assistant.audio.*
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*

internal fun Context.privateDisplay()=getSystemService(DisplayManager::class.java).displays.all {it.displayId==Display.DEFAULT_DISPLAY}
internal fun Context.unlocked()=getSystemService(KeyguardManager::class.java).let { !it.isDeviceLocked && !it.isKeyguardLocked }

/** No replaying a background wake on resume. The only capture is a new, foreground utterance. */
@Composable fun HandsFreePanel(vm:ChatViewModel,conversation:ConversationDto) {
    val context=LocalContext.current
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val state by vm.state.collectAsStateWithLifecycle()
    val audio by vm.voice.state.collectAsStateWithLifecycle()
    val available=state.capabilities?.hands_free_voice==HANDS_FREE && BuildConfig.DEBUG &&
        context.packageName.startsWith("dev.ada.validation.") && audio.localModelsInstalled
    var opted by remember(conversation.id,state.account?.owner){mutableStateOf(false)}
    var stage by remember(conversation.id){mutableStateOf<String?>(null)}
    var session by remember { mutableStateOf<Job?>(null) }
    if(available){
        AdaToggle(opted,"Hands-free in this chat · send unreviewed speech after a wake",{
            opted=it
            if(!it){ session?.cancel();stage=null }
        })
        if(opted) {
            Text("Arm Hello Ada separately. Wait for the cue. Unreviewed words are saved in chat. Private answers stay on screen.")
            stage?.let{ Text(it) }
            if(session?.isActive==true) AdaTextButton({ session?.cancel();stage="Listening stopped" }){Text("Cancel listening")}
        }
    }
    LaunchedEffect(available,opted,conversation.id,lifecycle) {
        if(!available || !opted) return@LaunchedEffect
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            HelloAdaService.foregroundCues.collect { signal ->
                val grant=WakeAuthority.current()?.takeIf { it.leaseId==signal && it.conversation==conversation.id } ?: return@collect
                fun eligible()=HandsFreeGate(context.unlocked() && !pauseForCall(context.getSystemService(AudioManager::class.java).mode),vm.wakeSessionMatches(grant),context.privateDisplay(),
                    lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED),opted,
                    !vm.voice.captureActive && audio.draft==null && state.pending==null && state.draft.isEmpty() && !audio.playing).mayListen()
                if(!eligible() || session?.isActive==true) return@collect
                session=launch {
                    val recorder=ContinuousSpeechCapture(context.applicationContext,LocalSpeechFactory.create(context))
                    try {
                        stage="Checking the current session…"
                        val hold=vm.holdWake(grant)
                        if(hold==null || !eligible()){stage="Wake unavailable. Type your message.";return@launch}
                        val started=SystemClock.elapsedRealtime()
                        var last:Long?=null
                        var heard=""
                        val response=CompletableDeferred<String?>()
                        val tone=runCatching{ToneGenerator(AudioManager.STREAM_NOTIFICATION,40)}.getOrNull()
                        try {tone?.startTone(ToneGenerator.TONE_PROP_BEEP,120);delay(160)}finally{tone?.release()}
                        if(!eligible()) return@launch
                        recorder.start("en-US",object:CaptureListener{
                            override fun ready(){stage="Listening…"}
                            override fun ended(){stage="Checking words…"}
                            override fun partial(text:String) {
                                if(text.isNotBlank() && spokenKey(text)!=spokenKey(heard)){heard=text;last=SystemClock.elapsedRealtime()-started}
                            }
                            override fun checkpoint(segments:List<TranscriptSegmentDto>,duration:Long,saved:(Boolean)->Unit){saved(eligible())}
                            override fun failed(code:String){response.complete(null)}
                            override fun result(text:String){response.complete(text)}
                        })
                        while(!response.isCompleted && eligible()) {
                            delay(80)
                            when(captureDeadline(SystemClock.elapsedRealtime()-started,last,recorder.quietMs)){
                                "drop"->{response.complete(null);break}
                                "finish"->{recorder.stop();break}
                            }
                        }
                        val words=if(eligible()) withTimeoutOrNull(4500){response.await()} else null
                        val ms=recorder.capturedDurationMs()
                        if(words==null || ms !in 1..60000 || !eligible() || !eligibleSpoken(words)) {
                            stage="No chat sent. Repeat clearly or use reviewed input."
                        } else {
                            stage="Sending unreviewed speech. The reply will appear on screen."
                            vm.submitWake(grant,hold.turn(grant.scope,words,ms,recorder.modelSha256)) {
                                context.unlocked() && context.privateDisplay() && opted &&
                                    lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)
                            }
                        }
                    } catch(e:CancellationException){throw e}
                    catch(_:Exception){stage="Interrupted. Check the chat before repeating."}
                    finally {recorder.close();session=null}
                }
            }
        }
    }
}

@Composable fun ReviewSpokenEvent(event:EventDto,vm:ChatViewModel){
    var review by remember(event.id){mutableStateOf(false)}
    if(!review) AdaTextButton({review=true}){Text("Review as evidence")}
    else {
        Text("Create a separate, explicit note with these exact words? The spoken source keeps its unreviewed label.")
        SafeChatText(event.content,links=false)
        AdaButton({review=false;vm.endorseSpoken(event)}){Text("Confirm this exact wording")}
        AdaTextButton({review=false}){Text("Leave unreviewed")}
    }
}
