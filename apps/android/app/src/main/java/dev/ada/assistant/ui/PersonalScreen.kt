package dev.ada.assistant.ui

import android.Manifest
import android.app.KeyguardManager
import android.content.pm.PackageManager
import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.CancellationSignal
import android.os.SystemClock
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.audio.*
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*

data class PersonalState(val access:SourceAccess?=null,val speaker:SpeakerStatus?=null,
    val busy:Boolean=false,val failed:Boolean=false){
    override fun toString()="PersonalState(redacted)"
}
class PersonalController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<PersonalState>(api,tasks,expired,{PersonalState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=PersonalState(failed=true)}
    fun open(id:UUID,source:String,body:SourceConsent?=null){
        clear()
        request{c,n-> load(c,n,id,source,body)}
    }
    private suspend fun load(c:ConnectionCredential,n:Long,id:UUID,source:String,body:SourceConsent?=null){
        val a=read(n,api.personalAccess(c,id,source,body))
        require(a.version==PERSONAL && a.scope_id==id && a.source==source &&
            (c.dataEpoch==null || c.dataEpoch==a.epoch) && (body==null || a.last_operation==body.operation_id && a.enabled==body.enabled))
        s=PersonalState(a,busy=true)
        if(a.enabled && source=="speaker")s=s.copy(speaker=read(n,api.speakerStatus(c,id)))
    }
    fun consent(a:SourceAccess){
        if(a==s.access && !s.busy)open(a.scope_id,a.source,SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,!a.enabled))
    }
    fun submit(a:SourceAccess,b:VoiceCheck){
        if(a!=s.access || !a.enabled || a.source!="speaker" || s.busy)return
        request{c,n->
            val v=read(n,api.speakerCheck(c,a.scope_id,b))
            require(!v.private_audio && v.replay_risk && v.samples in 0..8)
            if(b.action=="erase") load(c,n,a.scope_id,a.source)
            else s=s.copy(speaker=v)
        }
    }
}

@Composable internal fun PersonalScreen(ctrl:PersonalController,scopes:List<ScopeDto>,cap:CapabilitiesDto){
    val s by ctrl.state.collectAsStateWithLifecycle()
    val life=LocalLifecycleOwner.current.lifecycle
    val lock=LocalContext.current.getSystemService(KeyguardManager::class.java)
    val view=LocalView.current
    fun safe()=view.hasWindowFocus() && life.currentState.isAtLeast(Lifecycle.State.RESUMED) &&
        !lock.isDeviceLocked && !lock.isKeyguardLocked
    DisposableEffect(ctrl,life){
        val observer=LifecycleEventObserver{_,e->if(e==Lifecycle.Event.ON_PAUSE)ctrl.clear()}
        life.addObserver(observer)
        onDispose{life.removeObserver(observer);ctrl.clear()}
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        AdaSectionHeading("Voice privacy and check-ins")
        scopes.forEach{area->
            if(cap.speaker_check)AdaTextButton({if(safe())ctrl.open(area.id,"speaker")},enabled=!s.busy){Text("Voice comparison · "+area.name)}
        }
        if(s.failed)Text("Unconfirmed. Reopen to check your access and records.")
        s.access?.let{a->key(a.scope_id,a.source,a.revision){
            Text(a.warning)
            AdaTextButton({if(safe())ctrl.consent(a)},enabled=!s.busy){Text(if(a.enabled)"Turn off · keep records" else "Confirm access · "+a.source)}
            if(a.enabled && !s.busy){
                s.speaker?.let{v-> SpeakerPanel(ctrl,a,v,::safe)}
            }
        }}
        AdaTextButton({ctrl.clear()}){Text("Close and clear")}
    }
}

@Composable internal fun PrivateCapture(label:String,safe:()->Boolean,accept:(ByteArray,String)->Unit){
    val context=LocalContext.current
    val scope=rememberCoroutineScope()
    var job by remember{ mutableStateOf<Job?>(null) }
    var notice by remember{mutableStateOf("")}
    val prompt=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){
        notice=if(it)"Tap again to record." else "Microphone unavailable."
    }
    if(job!=null){
        Text("Recording · two seconds")
        AdaTextButton({job?.cancel();job=null}){Text("Stop and discard")}
    }else{
        Text(notice)
        AdaButton({
            if(context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED)
                prompt.launch(Manifest.permission.RECORD_AUDIO)
            else if(safe())job=scope.launch{
                try{measureVoice(context.applicationContext,safe,accept);notice="Ready for review"}
                catch(_:Exception){notice="No usable sample. Try a clear phrase in private."}
                finally{job=null}
            }
        }){Text(label)}
    }
}

@Composable private fun SpeakerPanel(ctrl:PersonalController,a:SourceAccess,v:SpeakerStatus,safe:()->Boolean){
    val context=LocalContext.current
    val signal=remember{ CancellationSignal() }
    var verified by remember{mutableLongStateOf(-1)}
    var sample by remember{ mutableStateOf<Pair<List<Int>,String>?>(null)}
    DisposableEffect(signal){ onDispose{signal.cancel()} }
    Text("Test only · replay can match. Private answers stay on screen. Calendar requires a tap.")
    Text("${v.samples} of 8 samples · ${v.sessions} sign-ins. Use three or more across two sign-ins on the same microphone.")
    v.similar?.let{Text(if(it)"Similar acoustics. This does not establish identity." else "No reliable match.")}
    if(Build.VERSION.SDK_INT>=30){
        AdaTextButton({
            verified=-1
            if(safe()) runCatching {
                BiometricPrompt.Builder(context).setTitle("Check device access for voice comparison")
                    .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                    .build().authenticate(signal,context.mainExecutor,object:BiometricPrompt.AuthenticationCallback(){
                        override fun onAuthenticationSucceeded(result:BiometricPrompt.AuthenticationResult){
                            if(!signal.isCanceled) verified=SystemClock.elapsedRealtime()
                        }
                    })
            }
        }){Text("Verify device access")}
        fun allowed()=safe() && verified>=0 && SystemClock.elapsedRealtime()-verified in 0..60000
        fun submit(action:String){
            val entry=sample.takeUnless{action=="erase"}
            if(allowed() && (entry!=null || action=="erase")){
                ctrl.submit(a,VoiceCheck(UUID.randomUUID(),a.epoch,a.sequence,a.revision,v.record_id,v.revision,
                    action,entry?.second,entry?.first,true,true,true,if(entry==null)0 else 2000,true,true,true))
            }
            verified=-1;sample=null
        }
        if(verified>=0){
            if(!v.reset_required && sample==null)
                PrivateCapture("Alone · record my own live phrase",::allowed){data,route-> sample=requireNotNull(voiceBands(data)) to route}
            sample?.let{entry->
                Text("Two seconds · ${entry.second}. Send only 16 acoustic measurements to the laptop.")
                if(v.samples<8)AdaButton({submit("enroll")}){Text("Confirm encrypted enrollment")}
                if(v.samples>=3 && v.sessions>=2)AdaButton({submit("compare")}){Text("Compare once · do not store")}
                AdaTextButton({sample=null}){Text("Discard measurements")}
            }
            if(v.record_id!=null)AdaTextButton({submit("erase")}){Text("Erase all ${v.samples} samples and reset")}
        }
    }else Text("Device verification needs Android 11 or newer.")
}