package dev.ada.assistant.ui

import android.os.SystemClock
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay

data class ModePanel(
    val mode:ModeChoice?=null, val until:Long=0,val busy:Boolean=false,
    val pending:String?=null,val conflict:Boolean=false,val inbox:QuietInbox?=null,
){
    fun canSpeak(now:Long)= mode?.let { it.effective=="home" && it.speech_allowed && it.enabled &&
        it.speech && !it.paused && !busy && pending==null && !conflict && now<until }==true
    override fun toString()="ModePanel(redacted)"
}

class ModeController(api:AdaApi,tasks:CoroutineScope,val store:SessionStore,expired:()->Unit):
    PrivateScreen<ModePanel>(api,tasks,expired,{ModePanel()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=s.copy(conflict=true,until=0)}
    fun hold(){
        val before=s
        super.clear()
        s=before.copy(inbox=null,until=0,busy=false,conflict=before.conflict || before.pending!=null)
    }
    fun signal(m:ModeChoice,v:PlaceDecision?,accepted:()->Unit):Boolean{
        if(s.busy || s.conflict || s.mode!=m || s.pending!=null)return false
        val hint=ContextHint(UUID.randomUUID(),m.epoch,m.revision,System.currentTimeMillis(),
            v?.mode?:"clear",v?.count?:0,v?.dwell?:0,v?.interrupted?:false)
        request{c,n->
            val r=read(n,api.contextHint(c,m.scope_id,hint))
            require(r.valid(m.scope_id,m) && r.revision==m.revision)
            s=s.copy(mode=r,until=0)
            if(r.place_inbox)accepted()
        }
        return true
    }
    fun opportunity(m:ModeChoice,safe:()->Boolean,play:()->Unit){
        if(s.mode?.revision!=m.revision || s.mode?.scope_id!=m.scope_id || s.conflict || s.pending!=null || !safe())return
        request { c,n->
            val start=SystemClock.elapsedRealtime()
            val result=read(n,api.checkPresence(c,m.scope_id,PresenceCheck(m.epoch,m.revision,true,true,true,true,false,false,false,false)))
            require(result.valid(m.scope_id,m) && result.revision==m.revision)
            val until=if(result.speech_allowed)start+12000 else 0L
            s=s.copy(mode=result,until=until)
            fun ok()=SystemClock.elapsedRealtime()<until && safe() && !s.conflict && s.pending==null && s.mode==result
            if(ok() && deliverChecked(api,c,result,"speech"){ok()}!=null && ok())play()
        }
    }
    fun focus(m:ModeChoice,minutes:Int,allowDue:Boolean=false){
        if(m!=s.mode || minutes !in 0..180 || s.pending!=null || s.conflict)return
        hold()
        s=s.copy(pending="focus")
        request{c,n->
            val updated=read(n,api.focusWindow(c,m.scope_id,FocusWindow(UUID.randomUUID(),m.epoch,m.revision,minutes,allowDue)))
            require(updated.valid(m.scope_id,m) && updated.revision==m.revision+1 && (updated.focus_until>0)==(minutes>0))
            s=ModePanel(updated)
            val queue=read(n,api.quietInbox(c,m.scope_id))
            require(queue.valid(updated))
            s=s.copy(inbox=queue)
        }
    }
    fun inbox(m:ModeChoice){
        request { c,n->
            val result=read(n,api.quietInbox(c,m.scope_id))
            require(result.valid(m))
            s=s.copy(inbox=result)
        }
    }
    fun topic(m:ModeChoice,topic:String,action:String){
        hold()
        s=s.copy(pending="topic")
        request { c,n->
            val result=read(n,api.topicEdit(c,m.scope_id,TopicEdit(UUID.randomUUID(),m.epoch,m.revision,topic,action)))
            require(result.valid(m.scope_id,m) && result.revision==m.revision+1)
            s=ModePanel(result)
        }
    }
    fun sync(area:UUID,manual:Boolean=false,edit:ModeEdit?=null,check:PresenceCheck?=null){
        if(!manual && (s.conflict || s.pending!=null))return
        if(edit!=null){
            hold()
            s=s.copy(pending=edit.selected,until=0)
        }
        request {c,n->
            val start=SystemClock.elapsedRealtime()
            val result=read(n,if(check==null)api.outreachMode(c,area,edit) else api.checkPresence(c,area,check))
            require(result.valid(area,s.mode))
            if(edit!=null)require(result.revision==edit.expected_revision+1 && result.selected==edit.selected)
            val released=(s.mode?.focus_until?:0)>0 && result.focus_until==0L
            s=ModePanel(result,if(check!=null && result.speech_allowed) start+12000 else 0,inbox=s.inbox?.takeIf{it.valid(result)})
            if(released){
                val queue=read(n,api.quietInbox(c,area))
                require(queue.valid(result))
                s=s.copy(inbox=queue)
            }
        }
    }
}

private fun clockText(m:Int)="%02d:%02d".format(java.util.Locale.ROOT,m/60,m%60)
private fun minutes(s:String)=runCatching {
    require(Regex("([01][0-9]|2[0-3]):[0-5][0-9]").matches(s))
    s.take(2).toInt()*60+s.takeLast(2).toInt()
}.getOrNull()

@OptIn(ExperimentalLayoutApi::class)
@Composable fun ModeBar(controller:ModeController,area:UUID?,owner:AccountSummary,notifications:Boolean,contextEnabled:Boolean,canFocus:Boolean,idle:Boolean,showStatus:Boolean=true) {
    val panel by controller.state.collectAsStateWithLifecycle()
    val life=LocalLifecycleOwner.current.lifecycle
    val m=panel.mode
    var dialog by remember(area){mutableStateOf(false)}
    val panels=LocalAdaPanelRequests.current
    LaunchedEffect(panels.target){ if(panels.target==AdaPanelTarget.Modes){dialog=area!=null;panels.target=null} }
    var tick by remember{mutableLongStateOf(0)}
    var privateUntil by remember(area,m?.revision){ mutableLongStateOf(0L) }
    val declared=tick<privateUntil && !panel.conflict && panel.pending==null
    val places=rememberPlaces(controller,owner,m,contextEnabled)
    val allowHere=places?.meeting!=true && (places?.active==null || places.evidence?.mode=="home") &&
        (m?.selected!="auto" || places?.evidence?.mode=="home")
    Opener(controller,m,declared && allowHere,idle && !dialog)
    ForegroundNotices(m,notifications && !panel.conflict && panel.pending==null)
    LaunchedEffect(life,area) {
        if(area!=null)life.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            try {
                while(true){
                    controller.sync(area)
                    repeat(12){ tick=SystemClock.elapsedRealtime();delay(1000) }
                }
            } finally {privateUntil=0L;controller.hold();dialog=false}
        }
    }
    val status=when{
        area==null->"Auto · select a chat · quiet"
        panel.conflict->"Quiet · offline or changed · check mode"
        panel.pending!=null->"Quiet · pending "+panel.pending
        m==null->"Checking mode · quiet"
        else->m.selected.replaceFirstChar { it.uppercase() }+" → "+m.effective+" · "+m.reason+
            if(panel.canSpeak(tick)) " · opener allowed" else " · quiet"
    }
    val prompt=if(places!=null && m!=null && !panel.conflict && panel.pending==null)places.prompt(m) else null
    val inboxStatus=(if(prompt!=null)" · private inbox" else "")+(if((m?.focus_until?:0)>0)" · focus" else "")
    if(showStatus) Row(Modifier.fillMaxWidth().heightIn(min=AdaSpacing.touch).testTag("mode-status").clickable(enabled=area!=null,role=Role.Button){dialog=true}
        .padding(horizontal=AdaSpacing.medium),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {
        AdaStatusPill(if(m==null || panel.conflict)"Quiet" else m.effective.replaceFirstChar { it.uppercase() },
            if(panel.conflict)AdaTone.Caution else if(m!=null && panel.canSpeak(tick))AdaTone.Success else AdaTone.Accent)
        Text(status+inboxStatus+if(declared)" · private window" else "",Modifier.weight(1f),style=MaterialTheme.typography.labelMedium,
            color=MaterialTheme.colorScheme.onSurfaceVariant,maxLines=1,overflow=TextOverflow.Ellipsis)
        CompositionLocalProvider(LocalContentColor provides MaterialTheme.colorScheme.onSurfaceVariant){ AdaIconGlyph(AdaIcon.Expand,Modifier.size(18.dp)) }
    }
    if(dialog && area!=null) Dialog(onDismissRequest={dialog=false}){
        AdaGlassSurface{
            Column(Modifier.verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),verticalArrangement=Arrangement.spacedBy(12.dp)){
                AdaFeatureHeader("Mode and outreach","Decide when ADA may speak first.",AdaIcon.Options)
                AdaCallout(status)
                if(panel.conflict) Text("Your change was not confirmed. Check the server choice and select again.")
                if(panel.conflict || m==null) AdaTextButton({controller.sync(area,manual=true)}){Text("Check server choice")}
                else {
                    val ready=panel.pending==null
                    fun change(e:ModeEdit){controller.sync(area,edit=e)}
                    AdaOptions(knownModes.map { it to it.replaceFirstChar{c->c.uppercase()} },m.selected,ready,"Mode"){ choice -> change(m.change(choice)) }
                    if(canFocus || m.focus_until>0){
                        if(m.focus_until>0){
                            Text("Holding ADA outreach until "+java.time.Instant.ofEpochMilli(m.focus_until))
                            if(m.focus_due)Text("Only due reminder notices may pass other checks.")
                            if(canFocus)AdaTextButton({controller.focus(m,0)},enabled=ready){Text("End focus and show waiting items")}
                        }else{
                            var due by remember{mutableStateOf(false)}
                            if(notifications && m.notices)AdaToggle(due,"Let scheduled reminders through quietly",{due=it})
                            AdaTextButton({controller.focus(m,25,due && notifications && m.notices)},enabled=ready){Text("Focus for 25 minutes · ADA only")}
                        }
                    }
                    if(places!=null){
                        if(prompt!=null){
                            Text("Place inbox · this visit only")
                            Text(prompt)
                            val here=places.active
                            if(here!=null && here.items.isNotEmpty())AdaTextButton({places.finishItem(here)}){Text("Mark this item done and leave")}
                            AdaTextButton({places.dismissed=places.arrival}){Text("Dismiss for this visit")}
                        }
                        PlaceControls(places)
                    }
                    m.cause?.let {Text("Paused · "+it)}
                    AdaHint("Home needs a private space and safe route. Windows stays quiet. Owner requests work in every mode.")
                    AdaButton({change(m.change(enabled=true,paused=m.enabled && !m.paused))},Modifier.fillMaxWidth(),enabled=ready){
                        Text(if(m.enabled && !m.paused)"Pause outreach" else "Resume outreach")
                    }
                    AdaTextButton({change(m.change(speech=!m.speech))},enabled=ready){
                        Text(if(m.speech)"Disable neutral opener" else "Allow a neutral opener in private")
                    }
                    if(m.speech && m.effective=="home" && m.enabled && !m.paused){
                        Text("Only when alone in your own space with a private headset. End this if anyone arrives.")
                        AdaTextButton({
                            privateUntil=if(declared)0L else SystemClock.elapsedRealtime()+120000
                            if(declared)controller.hold()
                            dialog=false
                        }){Text(if(declared)"End private time" else "I am alone here for two minutes")}
                    }
                    if(notifications){
                        AdaTextButton({change(m.change(notices=!m.notices))},enabled=ready){
                            Text(if(m.notices)"Disallow system notices" else "Allow generic notices")
                        }
                        QuietOptions(m,owner)
                    } else Text("System notices are off. Use the inbox.")
                    AdaOutlinedButton({controller.inbox(m)} ,Modifier.fillMaxWidth(),enabled=ready){Text("Check outreach inbox")}
                    panel.inbox?.takeIf{it.valid(m)}?.let { page ->
                        val waiting=page.items.count{it.expires_at>System.currentTimeMillis() && it.state=="waiting"}
                        Text((if(m.focus_until>0)"Focus queue" else "Current inbox")+" · $waiting waiting in this view")
                        if(page.items.none { it.expires_at>System.currentTimeMillis() })Text("No active suggestions")
                        page.items.filter{it.expires_at>System.currentTimeMillis()}.forEach {
                            Text(it.topic.replaceFirstChar{v->v.uppercase()}+" · "+it.reason.replace('_',' ')+" · "+it.state)
                        }
                        Text("Open Reminders for scheduled details. Topic choices apply across devices.")
                        var selected by remember {mutableStateOf("goal")}
                        AdaOptions(topics.map { it to it.replaceFirstChar{c->c.uppercase()} },selected,label="Topic"){selected=it}
                        Text(selected+" · "+when(page.holds[selected]){ null->"Available";-1L->"Stopped";else->"Deferred" })
                        AdaActions{
                            AdaTextButton({controller.topic(m,selected,"today")}){Text("Not today")}
                            AdaTextButton({controller.topic(m,selected,"stop")}){Text("Stop topic")}
                            AdaTextButton({controller.topic(m,selected,"resume")}){Text("Resume topic")}
                        }
                    }
                    AdaSettingsHeading("Quiet hours")
                    key(m.revision){
                        var zone by remember { mutableStateOf(m.zone) }
                        var first by remember { mutableStateOf(clockText(m.quiet_start)) }
                        var end by remember { mutableStateOf(clockText(m.quiet_end)) }
                        AdaField(zone,{zone=it},label={Text("IANA time zone")},singleLine=true)
                        AdaTextButton({zone=java.time.ZoneId.systemDefault().id}){Text("Use this device’s zone")}
                        AdaField(first,{first=it},label={Text("Quiet from HH:mm")},singleLine=true)
                        AdaField(end,{end=it},label={Text("Until HH:mm")},singleLine=true)
                        AdaOutlinedButton({change(m.change(zone=zone,start=minutes(first)!!,end=minutes(end)!!))},
                            enabled=ready && minutes(first)!=null && minutes(end)!=null && zone.isNotBlank()){
                            Text("Save quiet hours")
                        }
                    }
                }
                AdaTextButton({dialog=false}){Text("Close")}
            }
        }
    }
}
