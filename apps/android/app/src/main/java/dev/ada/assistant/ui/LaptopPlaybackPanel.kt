package dev.ada.assistant.ui

import android.content.Context
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.audio.LaptopPlayback
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*

data class ReadAloudState(val busy:Boolean=false,val access:SourceAccess?=null,val notice:String?=null)

class ReadAloudController(api:AdaApi,scope:CoroutineScope,expired:()->Unit):
    PrivateScreen<ReadAloudState>(api,scope,expired,{ReadAloudState()}) {
    private var active:LaptopPlayback?=null
    private var turn:Pair<UUID,Int>?=null
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){ s=ReadAloudState(notice="Laptop audio incomplete or unavailable. Check the final answer on screen. Phone playback is separate.") }
    fun stop(incomplete:Boolean=false){
        active?.stop()
        active=null
        turn=null
        clear()
        if(incomplete) failed()
    }
    fun observe(next:ChatState){
        val (id,attempt)=turn ?: return
        val stream=next.stream
        val pending=next.pending
        if (next.destination!=ChatDestination.Chat || next.stopping ||
            stream!=null && (stream.request_id!=id || stream.attempt!=attempt || stream.stream_state !in setOf("running","completed")) ||
            pending!=null && (pending.message.body.request_id!=id || pending.phase in setOf(PendingPhase.Failed,PendingPhase.Unknown,PendingPhase.Conflict)) ||
            stream==null && next.sources[id]?.let { it.status=="completed" && it.attempt==attempt }!=true)
            stop(true)
    }
    fun access(area:UUID,change:SourceConsent?=null){
        stop()
        request { c,n ->
            val a=read(n,api.playAccess(c,area,change))
            check(a.source=="laptop_playback" && a.version==LAPTOP_SPEECH && a.scope_id==area &&
                a.epoch==c.dataEpoch && (change==null || a.enabled==change.enabled && a.last_operation==change.operation_id))
            s=s.copy(access=a)
        }
    }
    fun toggle(){
        val a=s.access ?: return
        access(a.scope_id,SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,!a.enabled))
    }
    fun play(context:Context,id:UUID,attempt:Int){
        val a=s.access?.takeIf { it.enabled && !s.busy } ?: return
        request { c,n ->
            val player=LaptopPlayback(context.applicationContext)
            active=player
            turn=id to attempt
            s=s.copy(notice="Checking this reply before reading with laptop Bella…")
            try {
                player.play(PlaybackCursor(id,attempt,a.epoch)) { frame ->
                    var result=api.speechFrame(c,a.scope_id,frame)
                    var waiting=0
                    while(result is ApiResult.Failure && result.code=="speech_wait" && waiting++<10) {
                        delay(300)
                        result=api.speechFrame(c,a.scope_id,frame)
                    }
                    read(n,result)
                }
                s=s.copy(notice="Laptop playback finished.")
            } catch(cancel:CancellationException){
                currentCoroutineContext().ensureActive()
                error("Audio interrupted")
            } finally {
                player.stop()
                if(active===player){active=null;turn=null}
            }
        }
    }
}

@Composable fun LaptopPlaybackPanel(state:ChatState,vm:ChatViewModel){
    val context=LocalContext.current
    val area=state.conversation?.scope_id
    val controller=vm.readAloud
    val ui by controller.state.collectAsStateWithLifecycle()
    val live=state.stream?.takeIf { it.stream_state=="running" }
    val target=live?.result ?: state.sources.values.lastOrNull { it.conversation_id==state.conversation?.id && it.status=="completed" }
    if(area!=null) {
        DisposableEffect(area){onDispose {controller.stop()}}
        ui.notice?.let {AdaNotice(it)}
        val a=ui.access
        if(ui.busy) AdaTextButton({controller.stop()}) {Text("Stop laptop audio")}
        else if(a==null) AdaTextButton({controller.access(area)}) {Text("Laptop Bella · public explanations")}
        else {
            AdaHint("Only checked public sentences can play early. Your phone voice selection stays unchanged.")
            AdaTextButton({controller.toggle()}) { Text(if(a.enabled) "Disable laptop Bella" else "Enable laptop Bella in this scope") }
            if(a.enabled && target!=null && (live!=null || state.pending==null))
                AdaButton({controller.play(context,target.request_id,target.attempt)}) {
                    Text(if(live!=null) "Read safe sentences so far" else "Read latest public answer")
                }
        }
    }
}