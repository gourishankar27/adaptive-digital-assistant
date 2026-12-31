package dev.ada.assistant.ui

import android.Manifest
import android.app.KeyguardManager
import android.content.Context
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.audio.LaptopCapture
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*

data class DictationState(val busy:Boolean=false,val active:Boolean=false,val grant:SourceAccess?=null,
    val result:LaptopInterpretation?=null,val notice:String?=null) {
    override fun toString()="DictationState(redacted)"
}

class LaptopSpeechController(api:AdaApi,scope:CoroutineScope,expired:()->Unit):
    PrivateScreen<DictationState>(api,scope,expired,{DictationState()}) {
    private val device=UUID.randomUUID()
    private var recorder:LaptopCapture?=null
    override fun busy(value:Boolean){ s=s.copy(busy=value) }
    override fun failed(){ s=DictationState(notice="Laptop unavailable or capture interrupted. Part or all of the recording may be missing. Close this and record again, or type your message.") }
    fun open(id:UUID,change:SourceConsent?=null) {
        clear()
        request { c,n ->
            check(speechOrigin(c.server.toString()))
            val a=read(n,api.speechAccess(c,id,change))
            check(a.scope_id==id && a.version==LAPTOP_SPEECH && a.source=="laptop_speech" &&
                a.epoch==c.dataEpoch && (change==null || a.enabled==change.enabled && a.last_operation==change.operation_id))
            s=s.copy(grant=a)
        }
    }
    fun toggle(){
        val a=s.grant ?: return
        open(a.scope_id,SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,!a.enabled))
    }
    fun stop(){recorder?.stop()}
    fun record(context:Context) {
        val grant=s.grant?.takeIf { it.enabled && !s.busy && s.result==null } ?: return
        val id=grant.scope_id
        val lock=context.getSystemService(KeyguardManager::class.java)
        request { c,n ->
            check(!lock.isDeviceLocked && grant.epoch==c.dataEpoch)
            val key=SpeechKey(device_id=device,stream_id=UUID.randomUUID(),epoch=grant.epoch)
            val mic=LaptopCapture(context.applicationContext)
            var ended=false
            try {
                check(read(n,api.speechStart(c,id,key.start())).valid(key,0))
                recorder=mic
                s=s.copy(active=true,notice="Recording for the laptop · up to five minutes")
                var count=0
                var ms=0
                try {
                    mic.send { bytes ->
                        val ack=read(n,api.speechChunk(c,id,key.chunk(count,bytes)))
                        check(ack.valid(key,count+1))
                        ms+=bytes.size/32
                        count++
                    }
                } catch(e:CancellationException) {
                    currentCoroutineContext().ensureActive()
                    error("Interrupted")
                }
                s=s.copy(active=false,notice="Transcribing on the laptop…")
                val result=read(n,api.speechFinish(c,id,key.finish(count)))
                check(!lock.isDeviceLocked && result.valid(key,ms))
                ended=true
                s=s.copy(result=result,notice="Laptop · ${result.engine} · review before copying")
            } finally {
                if(recorder===mic) recorder=null
                if(!ended) withContext(NonCancellable){runCatching { api.speechCancel(c,id,key) }}
            }
        }
    }
}

@Composable fun LaptopSpeechPanel(vm:ChatViewModel,id:UUID,close:()->Unit) {
    val controller=vm.dictation
    val state by controller.state.collectAsStateWithLifecycle()
    val context=LocalContext.current
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    DisposableEffect(id) {
        controller.open(id)
        onDispose { controller.clear() }
    }
    AlertDialog(onDismissRequest=close,title={Text("Laptop dictation")},confirmButton={
        AdaTextButton(close){Text(if(state.busy) "Cancel" else "Close")}
    },text={
        Column(Modifier.verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            state.notice?.let{ AdaNotice(it) }
            state.grant?.let { grant ->
                AdaCallout(grant.warning,icon=AdaIcon.Shield)
                if(!state.busy) AdaTextButton({controller.toggle()}) {Text(if(grant.enabled) "Turn off for this scope" else "Enable for this scope")}
                if(state.active) AdaButton({controller.stop()},Modifier.fillMaxWidth()){Text("Finish recording")}
                val result=state.result
                if(grant.enabled && !state.busy && result==null) {
                    AdaButton({
                        if(context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED)
                            permission.launch(Manifest.permission.RECORD_AUDIO)
                        else controller.record(context)
                    },Modifier.fillMaxWidth()){Text("Record over Tailscale")}
                    AdaHint("After granting microphone access, tap Record again. For a longer recording use Voice at the top of the chat.")
                }
                if(result!=null) {
                    var draft by remember(result.transcript_id){mutableStateOf(result.text)}
                    AdaField(draft,{ draft=it },label={Text("Check transcription")})
                    AdaHint("Only the approved text goes to the composer. It will be saved as a text draft. Press Send separately.")
                    AdaButton({if(vm.approveDictation(id,result,draft)) close()},Modifier.fillMaxWidth(),enabled=draft.isNotBlank() && draft.codePointCount(0,draft.length)<=4000){Text("Approve text for draft")}
                }
            }
        }
    })
}