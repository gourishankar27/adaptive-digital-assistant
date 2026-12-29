package dev.ada.assistant.ui

import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.CancellationSignal
import android.os.SystemClock
import androidx.compose.foundation.layout.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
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
    AdaCallout("Future message · two seconds. Only record your own voice while alone. Encrypted on the laptop. The inbox invitation lasts one day and never plays audio automatically.")
    if(message.isNotBlank())AdaNotice(message)
    if(playing!=null)AdaBusy("Playing on your headset")
    if(Build.VERSION.SDK_INT>=33 && !busy && playing==null){
        AdaOutlinedButton({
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
        },Modifier.fillMaxWidth()){AdaIconGlyph(AdaIcon.Lock,Modifier.size(20.dp));Text(if(verified>=0)"Verified for one minute" else "Verify device access",Modifier.padding(start=AdaSpacing.small))}
        if(verified>=0){
            if(preview==null){
                PrivateCapture("I am alone · record a new message",::allowed){bytes,_->preview=bytes.copyOf()}
            }else AdaCard("Your new message","Choose when ADA should invite you to hear it.",AdaIcon.Wave,highlighted=true){
                AdaField(minutes,{minutes=it.filter(Char::isDigit).take(6);due=0},label={Text("Minutes from now")},singleLine=true)
                AdaOutlinedButton({minutes.toLongOrNull()?.takeIf{it in 1L..527040L}?.let{due=System.currentTimeMillis()+it*60000}},Modifier.fillMaxWidth()){Text("Preview reminder")}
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
                    AdaCallout("Laptop vault · two seconds · invite on "+Date(due),icon=AdaIcon.Calendar)
                    AdaButton({action("save")},Modifier.fillMaxWidth()){Text("Confirm recording and reminder")}
                }
                AdaTextButton({discard()}){Text("Discard recording")}
            }
            if(tapOnly)AdaHint("The speaker test cannot rule out a replay. Playback is off.")
            if(preview==null)items.forEach{item->
                AdaCard("Saved ${Date(item.created_at)}","Invitation ${Date(item.due_at)}",AdaIcon.Wave,tone=if(item.quarantined)AdaTone.Quiet else AdaTone.Accent){
                    if(item.quarantined)AdaHint("Isolated after recovery")
                    else if(!tapOnly)AdaOutlinedButton({action("play",item)}){Text("Alone · play once on private headset")}
                    AdaTextButton({action("erase",item)}){Text("Confirm erasing this recording and invitation")}
                }
            }
        }
    }else if(Build.VERSION.SDK_INT<33)AdaHint("A verified headset route requires Android 13 or newer.")
    AdaOutlinedButton({playing?.cancel();discard();ctrl.clear()},Modifier.fillMaxWidth()){Text("Guest or interruption · stop and clear")}
}
