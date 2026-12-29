package dev.ada.assistant.ui

import android.Manifest
import android.app.KeyguardManager
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.unit.dp
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.audio.AndroidSpeechCapture
import dev.ada.assistant.data.*
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import kotlinx.coroutines.delay

@Composable internal fun ConnectedScreen(ctrl:ConnectedController,scopes:List<ScopeDto>,allowCreate:Boolean,allowChanges:Boolean=false,allowMail:Boolean=false,allowDelete:Boolean=false,tapOnly:Boolean=false){
    val s by ctrl.state.collectAsStateWithLifecycle()
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val lock=LocalContext.current.getSystemService(KeyguardManager::class.java)
    val view=androidx.compose.ui.platform.LocalView.current
    fun safe()=view.isShown && view.hasWindowFocus() && lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) && !lock.isDeviceLocked && !lock.isKeyguardLocked
    DisposableEffect(ctrl,lifecycle){
        val observer=LifecycleEventObserver{_,event->if(event==Lifecycle.Event.ON_PAUSE)ctrl.clear()}
        lifecycle.addObserver(observer)
        onDispose{lifecycle.removeObserver(observer);ctrl.clear()}
    }
    LaunchedEffect(s.card,s.grant,s.preview,s.edit,s.change){
        val end=s.card?.expires_at ?: s.edit?.expires_at ?: s.change?.expires_at?.takeIf{s.change?.enabled==true} ?: s.preview?.expires_at ?: s.grant?.expires_at?.takeIf{s.grant?.enabled==true} ?: return@LaunchedEffect
        while(System.currentTimeMillis()<end && !lock.isDeviceLocked && !lock.isKeyguardLocked)delay(250)
        ctrl.clear()
    }
    AdaFeaturePage(if(allowMail)"Temporary Calendar and Gmail" else "Temporary Calendar","A private lookup. No chat history or spoken results. Close to clear.",AdaIcon.Calendar){
        val kinds=buildList{add(false to "Calendar");if(allowMail)add(true to "Gmail")}
        AdaSourcePicker(scopes,kinds,s.grant?.scope_id,s.grant?.let{it.source=="gmail"},!s.busy,{ctrl.clear()},preview = listOf(AdaIcon.Shield to "Allow one account at a time, for 30 days. You can turn it off sooner.", AdaIcon.Calendar to "Read up to 7 days in one request.", AdaIcon.Review to "See the result here only. Leaving this screen clears it.")){area,mail->if(mail)ctrl.open(area,true) else ctrl.open(area)}
        s.notice?.let{AdaNotice(it)}
        if(s.busy)AdaBusy("Checking with Google")
        val a=s.grant
        if(a!=null)key(a.scope_id,a.source,a.revision){
            val mail=a.source=="gmail"
            if(!a.enabled)AdaCard(if(mail)"Allow Gmail reads" else "Allow Calendar reads",a.warning,AdaIcon.Shield,status="Off",tone=AdaTone.Quiet){
                val options=s.accounts.filter{it.purpose==a.source}
                if(options.isEmpty())AdaHint("Enroll an account on the laptop first.")
                var voice by remember{mutableStateOf(false)}
                AdaToggle(voice,"Also allow direct voice requests",{voice=it})
                options.forEach{account->
                    AdaButton({if(safe())ctrl.consent(account.account_id,true,voice)},Modifier.fillMaxWidth(),enabled=!s.busy){
                        Text("Allow ${account.label} for 30 days · up to 7 days per read")}
                }
            } else {
                AdaCard(a.label.orEmpty(),a.warning,AdaIcon.Shield,status="On",tone=AdaTone.Success){
                    AdaFact("Source",if(mail)"Gmail" else "Primary calendar")
                    AdaFact("Allowed through",Instant.ofEpochMilli(a.expires_at).toString())
                    AdaTextButton({ctrl.consent(requireNotNull(a.account_id),false,false)},enabled=!s.busy){Text(if(mail)"Turn off Gmail reads" else "Turn off Calendar reads")}
                }
                val card=s.card
                if(card==null){
                    if(s.change!=null)ChangePanel(ctrl,s,requireNotNull(s.change),::safe)
                    else if(s.creation==null){
                        CalendarForm(ctrl,s,a,::safe)
                        if(!mail && (allowCreate || allowChanges || allowDelete))AdaCard("Change my calendar","Each change has its own permission and preview.",AdaIcon.Calendar){
                            if(allowCreate && a.checked)AdaOutlinedButton({ctrl.creation()},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Create on my calendar")}
                            else if(allowCreate)AdaHint("Complete a primary calendar read and reopen to check ownership.")
                            if(allowChanges)AdaOutlinedButton({ctrl.changes()},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Reschedule a private event")}
                            if(allowDelete)AdaTextButton({ctrl.changes(deletion=true)},enabled=!s.busy){Text("Review deleting a private event")}
                        }
                    }else CreationPanel(ctrl,s,requireNotNull(s.creation),::safe,tapOnly)
                }
                else AdaCard(card.label,"${card.timezone} · observed ${Instant.ofEpochMilli(card.observed_at)}",if(mail)AdaIcon.Chat else AdaIcon.Calendar,highlighted=true){
                    when(card.state){
                        "deleted"->AdaCallout("Calendar confirmed deletion.",tone=AdaTone.Success,icon=AdaIcon.Check)
                        "moved"->AdaCallout("New times checked.",tone=AdaTone.Success,icon=AdaIcon.Check)
                        "created"->AdaCallout("Event created and checked.",tone=AdaTone.Success,icon=AdaIcon.Check)
                        "stale"->AdaCallout("The event changed. Your requested change was refused.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
                        "unknown"->AdaCallout("Result unknown. Check your calendar. Do not retry.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
                        "denied"->AdaCallout("Provider request declined.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
                    }
                    if(card.partial)AdaCallout("Incomplete coverage. Request a narrower range.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
                    card.lines.forEach{Text(it)}
                    card.challenge?.let{prompt->
                        AdaSettingsHeading("Google requests approval")
                        Text(prompt.title,style=MaterialTheme.typography.titleSmall)
                        Text(prompt.message)
                        AdaHint("Provider text only. This decision applies once to the current request.")
                        AdaButton({ctrl.answer(card,true,::safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Allow once at Google")}
                        AdaTextButton({ctrl.answer(card,false,::safe)},enabled=!s.busy){Text("Deny once")}
                    }
                }
            }
        }
        AdaTextButton(ctrl::clear){Text("Stop and clear")}
    }
}
@Composable private fun CalendarForm(ctrl:ConnectedController,s:ConnectedState,a:ConnectedGrant,safe:()->Boolean){
    val mail=a.source=="gmail"
    var day by remember{mutableStateOf(LocalDate.now().toString())}
    var zone by remember{mutableStateOf(ZoneId.systemDefault().id)}
    var days by remember{mutableStateOf("1")}
    var words by remember{mutableStateOf("")}
    AdaCard(if(mail)"Search my inbox" else "Check my calendar",icon=AdaIcon.Search){
        AdaField(words,{words=it.take(96)},label={Text(if(mail)"Required subject phrase" else "Optional search words")},enabled=!s.busy,singleLine=true)
        AdaField(day,{day=it.take(10)},label={Text("Starting day · YYYY-MM-DD")},enabled=!s.busy,singleLine=true)
        AdaField(days,{days=it.take(2)},label={Text("Days · 1 to ${a.days}")},enabled=!s.busy,singleLine=true)
        AdaField(zone,{zone=it.take(80)},label={Text("Time zone")},enabled=!s.busy,singleLine=true)
        AdaButton({if(safe())ctrl.readDay(day,zone,days.toIntOrNull()?:0,words,false)},Modifier.fillMaxWidth(),
            enabled=!s.busy && (!mail || words.isNotBlank()) && (days.toIntOrNull() ?: 0) in 1..a.days){Text(if(mail)"Read inbox extracts" else "Check this calendar")}
    }
    if(a.voice && !s.busy && mail){
        AdaHint("Say only the subject words. This searches the displayed date range immediately.")
        ShortLocalInput("Speak subject",safe){phrase->
            val value=phrase.trim().trimEnd('.','?','!')
            if(value.length in 1..96)ctrl.readDay(day,zone,days.toIntOrNull()?:0,value,true)
            value.length in 1..96
        }
    }
    if(a.voice && !s.busy && !mail){
        AdaHint("Say today or tomorrow for one day without a filter. Your voice request runs immediately.")
        ShortLocalInput("Ask by voice",safe){phrase->
            val offset=parseSpokenDate(phrase)
            if(offset!=null)ctrl.readDay(LocalDate.now().plusDays(offset.toLong()).toString(),ZoneId.systemDefault().id,1,"",true)
            offset!=null
        }
    }
}
@Composable internal fun ShortLocalInput(label:String,safe:()->Boolean,submit:(String)->Boolean){
    val context=LocalContext.current
    val capture=remember{AndroidSpeechCapture(context)}
    var recording by remember{mutableStateOf(false)}
    var notice by remember{mutableStateOf("")}
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){
        notice=if(it)"Permission granted. Start a fresh request." else "Microphone unavailable."
    }
    DisposableEffect(capture){onDispose{recording=false;capture.cancel();capture.close()}}
    LaunchedEffect(recording){if(recording){delay(8000);recording=false;capture.cancel();notice="Timed out."}}
    AdaOutlinedButton({
        when {
            recording->{recording=false;capture.cancel();notice=""}
            !safe()->notice="Unlock first."
            context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED->
                permission.launch(Manifest.permission.RECORD_AUDIO)
            else->{
                recording=true;notice="Listening on this device…"
                capture.start("en-US",object:CaptureListener{
                    override fun ready()=Unit
                    override fun ended(){notice="Checking…"}
                    override fun failed(code:String){recording=false;notice="No local recognition."}
                    override fun result(text:String){
                        if(!recording)return
                        recording=false
                        notice=if(safe() && submit(text))"" else "Unclear. Nothing sent."
                    }
                })
            }
        }
    }){AdaIconGlyph(if(recording)AdaIcon.Stop else AdaIcon.Microphone,Modifier.size(20.dp));Text(if(recording)"Cancel listening" else label,Modifier.padding(start=AdaSpacing.small))}
    if(notice.isNotBlank())AdaHint(notice)
}

@Composable private fun CreationPanel(ctrl:ConnectedController,s:ConnectedState,g:ConnectedGrant,safe:()->Boolean,tapOnly:Boolean){
    val v=s.preview
    if(v!=null)AdaCard("Create this event?","${v.label} · primary calendar",AdaIcon.Calendar,highlighted=true){
        Text(v.title,style=MaterialTheme.typography.titleMedium)
        AdaFact("When","${v.start_local} to ${v.end_local}")
        AdaFact("Time zone",v.timezone)
        AdaFact("Preview expires",Instant.ofEpochMilli(v.expires_at).toString())
        AdaCallout(v.effects)
        AdaButton({ctrl.confirmEvent(v,safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Confirm this event")}
        if(tapOnly)AdaHint("Voice comparison cannot rule out replay. Confirm by tap.")
        if(!tapOnly && g.voice && !s.busy){
            AdaHint("Start a dedicated check and say yes for this preview only. A nearby voice or recording could also be recognized.")
            key(v.preview_id){ShortLocalInput("Listen for yes",safe){words->
                val accepted=v.spoken(words,safe(),g.voice,System.currentTimeMillis())!=null
                if(accepted)ctrl.confirmEvent(v,safe,words)
                accepted
            }}
        }
        AdaTextButton(ctrl::clear){Text("Cancel preview")}
    } else AdaCard("Create one event",g.warning,AdaIcon.Calendar,status=if(g.enabled)"On" else "Off",tone=if(g.enabled)AdaTone.Success else AdaTone.Quiet){
        fun choose(id:java.util.UUID,on:Boolean,voice:Boolean){
            if(safe())ctrl.creation(ConnectedChoice(java.util.UUID.randomUUID(),g.epoch,g.sequence,g.revision,
                on,id,7,voice,System.currentTimeMillis()+30*OBS_DAY))
        }
        if(!g.enabled){
            var spoken by remember{mutableStateOf(false)}
            if(!tapOnly)AdaToggle(spoken,"Also accept a spoken yes for the current unlocked preview",{spoken=it})
            val options=s.accounts.filter{it.purpose=="calendar_create"}
            if(options.isEmpty())AdaHint("Enroll a separate write credential on the laptop first.")
            options.forEach{account->
                AdaButton({choose(account.account_id,true,spoken)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Allow creation for 30 days · ${account.label}")}
            }
        }else {
            var title by remember{mutableStateOf("")}
            var start by remember{mutableStateOf("")}
            var zone by remember{mutableStateOf(ZoneId.systemDefault().id)}
            var duration by remember{mutableStateOf("30")}
            AdaField(title,{title=it.take(120)},enabled=!s.busy,label={Text("Event title")},singleLine=true)
            AdaField(start,{start=it.take(16)},enabled=!s.busy,label={Text("Start · YYYY-MM-DDTHH:MM")},singleLine=true)
            AdaField(zone,{zone=it.take(80)},enabled=!s.busy,label={Text("IANA time zone")},singleLine=true)
            AdaField(duration,{duration=it.take(3)},enabled=!s.busy,label={Text("Minutes")},singleLine=true)
            AdaButton({if(safe())ctrl.previewEvent(title,start,zone,duration.toIntOrNull()?:0)},Modifier.fillMaxWidth(),
                enabled=!s.busy && title.isNotBlank() && (duration.toIntOrNull()?:0) in 1..720){Text("Preview only")}
            AdaTextButton({choose(requireNotNull(g.account_id),false,false)},enabled=!s.busy){Text("Turn off creation")}
        }
    }
}

@Composable private fun ChangePanel(ctrl:ConnectedController,s:ConnectedState,g:ConnectedGrant,safe:()->Boolean){
    val deleting=g.source=="calendar_delete"
    fun allow(id:java.util.UUID,on:Boolean){
        if(safe())ctrl.changes(ConnectedChoice(java.util.UUID.randomUUID(),g.epoch,g.sequence,g.revision,on,id,1,false,System.currentTimeMillis()+30*OBS_DAY),deleting)
    }
    AdaCard(if(deleting)"Delete a private event" else "Reschedule a private event",g.warning,AdaIcon.Calendar,highlighted=true,
        status=if(g.enabled)"On" else "Off",tone=if(g.enabled)AdaTone.Success else AdaTone.Quiet){
    if(s.hold?.operation_id!=null){
        AdaCallout("Check this calendar yourself. A past change is uncertain. Wait at least two minutes after the attempt.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
        AdaButton({ctrl.reconcile(safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("I checked the result in Calendar")}
    }else if(!g.enabled){
        AdaHint(if(deleting)"Complete a verified move first. Only that account can enable deletion." else "Complete a verified creation and enroll a separate change credential first. Otherwise reschedule directly in Calendar.")
        s.accounts.filter{it.purpose=="calendar_change"}.forEach{a->
            AdaButton({allow(a.account_id,true)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Allow ${if(deleting)"deletion" else "rescheduling"} for 30 days · ${a.label}")}
        }
    }else {
        val v=s.edit
        if(v!=null){
            Text(v.title,style=MaterialTheme.typography.titleMedium)
            AdaHint("${v.label} · ${v.timezone}")
            AdaFact("Now","${v.start_local} to ${v.end_local}")
            if(!deleting)AdaFact("Proposed","${v.new_start_local} to ${v.new_end_local}")
            AdaCallout(v.effects,tone=if(deleting)AdaTone.Caution else AdaTone.Accent,icon=if(deleting)AdaIcon.Alert else AdaIcon.Info)
            AdaButton({ctrl.confirmChange(v,safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text(if(deleting)"Delete this event once" else "Move this event once")}
        }else{
            var title by remember{mutableStateOf("")}
            var old by remember{mutableStateOf("")}
            var zone by remember{mutableStateOf(ZoneId.systemDefault().id)}
            var minutes by remember{mutableStateOf("30")}
            var next by remember{mutableStateOf("")}
            AdaHint("Private events only. If unavailable, check and change the event directly in Calendar.")
            AdaField(title,{title=it.take(120)},enabled=!s.busy,label={Text("Exact title")},singleLine=true)
            AdaField(zone,{zone=it.take(80)},enabled=!s.busy,label={Text("Time zone")})
            AdaField(old,{old=it.take(16)},enabled=!s.busy,label={Text("Current start · YYYY-MM-DDTHH:MM")},singleLine=true)
            AdaField(minutes,{minutes=it.take(3)},enabled=!s.busy,label={Text("Length in minutes")},singleLine=true)
            if(!deleting)AdaField(next,{next=it.take(16)},enabled=!s.busy,label={Text("New start · YYYY-MM-DDTHH:MM")},singleLine=true)
            AdaButton({if(safe())ctrl.previewChange(title,old,zone,minutes.toIntOrNull()?:0,if(deleting)null else next,if(deleting)"delete" else "move")},Modifier.fillMaxWidth(),enabled=!s.busy){Text(if(deleting)"Review deletion" else "Review move")}
        }
    }
    g.account_id?.let{id->if(g.enabled)AdaTextButton({allow(id,false)},enabled=!s.busy){Text(if(deleting)"Turn off deletion" else "Turn off rescheduling")}}
    }
}
