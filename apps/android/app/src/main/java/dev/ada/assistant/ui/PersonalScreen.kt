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
import androidx.compose.ui.unit.dp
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

data class PersonalState(val access:SourceAccess?=null,val speaker:SpeakerStatus?=null,val energy:EnergyPage?=null,val clips:List<ClipInfo>?=null,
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
        if(a.enabled && source in setOf("tone","energy")){
            val page=read(n,api.energyPage(c,id,source))
            require(page.items.size<=64 && page.items.all{it.expires_at>it.at && it.origin in setOf("report","estimate","correction")})
            s=s.copy(energy=page)
        }
        if(a.enabled && source=="clips"){
            val page=read(n,api.clips(c,id))
            require(page.pcm==null && page.items.size<=32 && page.items.all{it.duration_ms==2000})
            s=s.copy(clips=page.items)
        }
        if(a.enabled && source=="speaker")s=s.copy(speaker=read(n,api.speakerStatus(c,id)))
    }
    fun energy(a:SourceAccess,b:EnergyChange){
        if(a!=s.access || !a.enabled || s.busy)return
        request{c,n->
            if(a.source=="tone")read(n,api.toneSample(c,a.scope_id,b))
            else read(n,api.energyReport(c,a.scope_id,b))
            load(c,n,a.scope_id,a.source)
        }
    }
    fun clip(a:SourceAccess,b:ClipAction,safe:()->Boolean,play:suspend(ByteArray)->Unit){
        if(s.access!=a || !a.enabled || s.busy || a.source!="clips")return
        request{c,n->
            check(safe())
            val page=read(n,api.clipAction(c,a.scope_id,b))
            if(b.action=="play"){
                require(safe() && page.playing==b.record_id)
                val data=java.util.Base64.getDecoder().decode(requireNotNull(page.pcm))
                try{
                    require(data.size==64000 && clipDigest(data)==page.digest && usable(data))
                    play(data)
                }finally{data.fill(0)}
            }else load(c,n,a.scope_id,a.source)
        }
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
    AdaFeaturePage("Voice privacy and check-ins","Optional. Nothing is saved until you confirm it.",AdaIcon.Wave){
        val kinds=buildList{
            if(cap.energy_checkins)add("energy" to "My energy")
            if(cap.voice_mood)add("tone" to "Experimental voice estimates")
            if(cap.future_clips)add("clips" to "Future message")
            if(cap.speaker_check)add("speaker" to "Voice comparison")
        }
        AdaSourcePicker(scopes,kinds,s.access?.scope_id,s.access?.source,!s.busy,{ctrl.clear()},preview = listOf(AdaIcon.Shield to "Each tool has its own access switch. Turning it off keeps its records.", AdaIcon.Review to "Check measurements before anything is saved.", AdaIcon.Close to "Correct or erase saved records.")){area,kind->if(safe())ctrl.open(area,kind)}
        if(s.failed)AdaNotice("Unconfirmed. Reopen to check your access and records.",error=true)
        if(s.busy)AdaBusy("Checking your records")
        s.access?.let{a->key(a.scope_id,a.source,a.revision){
            AdaAccessCard(kinds.firstOrNull{it.first==a.source}?.second?:a.source,a.warning,a.enabled,!s.busy,"Confirm access","Turn off · keep records"){if(safe())ctrl.consent(a)}
            if(a.enabled)s.clips?.let{clips->ClipPanel(ctrl,a,clips,s.busy,cap.speaker_check,::safe)}
            if(a.enabled && !s.busy){
                s.energy?.let{page-> EnergyPanel(ctrl,a,page,::safe)}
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
        AdaBusy("Recording · two seconds")
        AdaOutlinedButton({job?.cancel();job=null},Modifier.fillMaxWidth()){Text("Stop and discard")}
    }else{
        if(notice.isNotBlank())AdaHint(notice)
        AdaButton({
            if(context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED)
                prompt.launch(Manifest.permission.RECORD_AUDIO)
            else if(safe())job=scope.launch{
                try{measureVoice(context.applicationContext,safe,accept);notice="Ready for review"}
                catch(_:Exception){notice="No usable sample. Try a clear phrase in private."}
                finally{job=null}
            }
        },Modifier.fillMaxWidth()){AdaIconGlyph(AdaIcon.Microphone,Modifier.size(20.dp));Text(label,Modifier.padding(start=AdaSpacing.small))}
    }
}

@Composable private fun SpeakerPanel(ctrl:PersonalController,a:SourceAccess,v:SpeakerStatus,safe:()->Boolean){
    val context=LocalContext.current
    val signal=remember{ CancellationSignal() }
    var verified by remember{mutableLongStateOf(-1)}
    var sample by remember{ mutableStateOf<Pair<List<Int>,String>?>(null)}
    DisposableEffect(signal){ onDispose{signal.cancel()} }
    AdaCallout("Test only · replay can match. Private answers stay on screen. Calendar requires a tap.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
    AdaCard("Voice samples","Use three or more across two sign-ins on the same microphone.",AdaIcon.Wave,status="${v.samples} of 8"){
        AdaFact("Sign-ins used",v.sessions.toString())
        v.similar?.let{AdaCallout(if(it)"Similar acoustics. This does not establish identity." else "No reliable match.",icon=AdaIcon.Review)}
    }
    if(Build.VERSION.SDK_INT>=30){
        AdaOutlinedButton({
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
        },Modifier.fillMaxWidth()){AdaIconGlyph(AdaIcon.Lock,Modifier.size(20.dp));Text(if(verified>=0)"Verified for one minute" else "Verify device access",Modifier.padding(start=AdaSpacing.small))}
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
                AdaCard("Review before sending","Two seconds · ${entry.second}. Send only 16 acoustic measurements to the laptop.",AdaIcon.Review,highlighted=true){
                    if(v.samples<8)AdaButton({submit("enroll")},Modifier.fillMaxWidth()){Text("Confirm encrypted enrollment")}
                    if(v.samples>=3 && v.sessions>=2)AdaOutlinedButton({submit("compare")},Modifier.fillMaxWidth()){Text("Compare once · do not store")}
                    AdaTextButton({sample=null}){Text("Discard measurements")}
                }
            }
            if(v.record_id!=null)AdaTextButton({submit("erase")}){Text("Erase all ${v.samples} samples and reset")}
        }
    }else AdaHint("Device verification needs Android 11 or newer.")
}

@Composable private fun EnergyPanel(ctrl:PersonalController,a:SourceAccess,page:EnergyPage,safe:()->Boolean){
    var style by remember{mutableStateOf("neutral")}
    var correction by remember{mutableStateOf<EnergyItem?>(null)}
    var signal by remember{mutableStateOf<VoiceMeasures?>(null)}
    val tone=a.source=="tone"
    fun change(op:String,item:EnergyItem?=null,level:String?=null,measures:VoiceMeasures?=null){
        if(safe())ctrl.energy(a,EnergyChange(UUID.randomUUID(),a.epoch,a.sequence,a.revision,
            item?.record_id,item?.revision?:0,op,level,style,measures))
    }
    AdaCard("Last 28 days",page.reply,AdaIcon.Pulse){
        AdaActions{
            AdaStatusPill("Low ${page.low}",AdaTone.Caution)
            AdaStatusPill("Steady ${page.steady}")
            AdaStatusPill("High ${page.high}",AdaTone.Success)
            AdaStatusPill("Uncertain ${page.missing}",AdaTone.Quiet)
        }
        AdaOptions(listOf("gentle","neutral","direct").map{it to it.replaceFirstChar{c->c.uppercase()}},style,label="Response style"){style=it}
    }
    if(tone)AdaCallout("Uncertain, non-medical estimates. Only your own live voice in private. Skip if ill, interrupted, noisy or sharing a room. You can override the result.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
    if(correction!=null || !tone)AdaCard(if(correction!=null)"Correct this check-in" else "How is your energy?",
        if(correction!=null)"Replace the selected level with my report" else "Save my own report",AdaIcon.Heart,highlighted=true){
        AdaActions{listOf("low","steady","high").forEach{level->
            AdaOutlinedButton({change(if(correction==null)"add" else "correct",correction,level)}){Text("Confirm $level")}
        }}
        if(correction!=null)AdaTextButton({correction=null}){Text("Cancel correction")}
    }else{
        if(signal==null)PrivateCapture("Conditions met · measure my phrase",safe){data,route->
            signal=requireNotNull(speechMeasures(data,route))
        }
        signal?.let{m->
            AdaCard("Review the measurements","Two seconds · ${m.route}",AdaIcon.Review,highlighted=true){
                AdaFact("Pitch","${m.pitch} Hz")
                AdaFact("Pauses","${m.pause}%")
                AdaFact("Energy",m.energy.toString())
                AdaFact("Sound starts","${m.rate/10.0}/s")
                AdaButton({change("add",measures=m)},Modifier.fillMaxWidth()){Text("Only me, clean audio · save measurements")}
                AdaTextButton({signal=null}){Text("Discard")}
            }
        }
    }
    if(page.items.isNotEmpty())AdaSectionHeading("Check-ins")
    page.items.forEach{item->
        AdaCard((item.level?:"unsure").replaceFirstChar{it.uppercase()},"${java.util.Date(item.at)}",AdaIcon.Pulse,
            tone=when(item.level){"low"->AdaTone.Caution;"high"->AdaTone.Success;"steady"->AdaTone.Accent;else->AdaTone.Quiet}){
            AdaHint("${item.origin} · ${item.confidence}")
            AdaActions{
                AdaTextButton({correction=item;signal=null}){Text("Wrong · correct above")}
                AdaTextButton({change("erase",item)}){Text("Confirm erasing this check-in")}
            }
        }
    }
}
