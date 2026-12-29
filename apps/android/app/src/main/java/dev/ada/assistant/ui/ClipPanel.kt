package dev.ada.assistant.ui

import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.CancellationSignal
import android.os.SystemClock
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import dev.ada.assistant.audio.*
import dev.ada.assistant.data.*
import java.util.*
import kotlinx.coroutines.*

@Composable internal fun ClipPanel(ctrl:PersonalController,a:SourceAccess,items:List<ClipInfo>,busy:Boolean,
                                   tapOnly:Boolean,safe:()->Boolean){
    val context=LocalContext.current
    val signal=remember{CancellationSignal()}
    val scope=rememberCoroutineScope()
    var preview by remember{mutableStateOf<ByteArray?>(null)}
    var verified by remember{mutableLongStateOf(-1)}
    var minutes by remember{mutableStateOf("60")}
    var due by remember{mutableLongStateOf(0)}
    var playing by remember{mutableStateOf<Job?>(null)}
    var message by remember{mutableStateOf("")}
    DisposableEffect(signal){onDispose{signal.cancel();playing?.cancel();preview?.fill(0)}}
    fun discard(){preview?.fill(0);preview=null;due=0}
    fun allowed()=verified>=0 && SystemClock.elapsedRealtime()-verified in 0..60000 && safe()
    fun action(op:String,item:ClipInfo?=null){
        val id=privateRoute(context)
        if(!allowed() || op=="play" && (id==null || tapOnly)){message="Verify again and check the headset.";return}
        val bytes=preview.takeIf{op=="save"}
        val b=ClipAction(UUID.randomUUID(),a.epoch,a.sequence,a.revision,op,item?.record_id,item?.revision?:0,
            due.takeIf{bytes!=null},bytes?.let{Base64.getEncoder().encodeToString(it)},bytes?.let(::clipDigest),
            true,true,true,id!=null,true)
        val end=verified+60000
        fun live()=safe() && SystemClock.elapsedRealtime()<end && (op!="play" || id!=null && privateRoute(context)==id)
        ctrl.clip(a,b,::live){data-> playPrivate(context.applicationContext,data,requireNotNull(id),::live)}
        discard();verified=-1
    }
    Text("Future message · two seconds. Only record your own voice while alone. Encrypted on the laptop. The inbox invitation lasts one day and never plays audio automatically.")
    Text(message)
    if(Build.VERSION.SDK_INT>=33 && !busy && playing==null){
        AdaTextButton({
            verified=-1
            if(safe())runCatching{
                BiometricPrompt.Builder(context).setTitle("Verify private message access")
                    .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                    .build().authenticate(signal,context.mainExecutor,object:BiometricPrompt.AuthenticationCallback(){
                        override fun onAuthenticationSucceeded(result:BiometricPrompt.AuthenticationResult){
                            if(!signal.isCanceled)verified=SystemClock.elapsedRealtime()
                        }
                    })
            }
        }){Text("Verify device access")}
        if(verified>=0){
            if(preview==null){
                PrivateCapture("I am alone · record a new message",::allowed){bytes,_->preview=bytes.copyOf()}
            }else{
                OutlinedTextField(minutes,{minutes=it.filter(Char::isDigit).take(6);due=0},label={Text("Minutes from now")})
                AdaTextButton({minutes.toLongOrNull()?.takeIf{it in 1L..527040L}?.let{due=System.currentTimeMillis()+it*60000}}){Text("Preview reminder")}
                if(!tapOnly)AdaTextButton({
                    val id=privateRoute(context)
                    val bytes=preview
                    if(allowed() && id!=null && bytes!=null)playing=scope.launch{
                        try{playPrivate(context.applicationContext,bytes,id){allowed() && privateRoute(context)==id}}
                        catch(_:Exception){message="Preview stopped."}
                        finally{playing=null}
                    }else message="Use a private headset and verify device access."
                }){Text("Alone · preview through headset")}
                if(due>0){
                    Text("Laptop vault · two seconds · invite on "+Date(due))
                    AdaButton({action("save")}){Text("Confirm recording and reminder")}
                }
                AdaTextButton({discard()}){Text("Discard recording")}
            }
            if(tapOnly)Text("The speaker test cannot rule out a replay. Playback is off.")
            if(preview==null)items.forEach{item->
                Text("Saved ${Date(item.created_at)} · invitation ${Date(item.due_at)}")
                if(item.quarantined)Text("Isolated after recovery")
                else if(!tapOnly)AdaTextButton({action("play",item)}){Text("Alone · play once on private headset")}
                AdaTextButton({action("erase",item)}){Text("Confirm erasing this recording and invitation")}
            }
        }
    }else if(Build.VERSION.SDK_INT<33)Text("A verified headset route requires Android 13 or newer.")
    AdaButton({playing?.cancel();discard();ctrl.clear()}){Text("Guest or interruption · stop and clear")}
}