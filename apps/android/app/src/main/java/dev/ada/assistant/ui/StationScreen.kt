package dev.ada.assistant.ui

import android.app.KeyguardManager
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay

data class StationState(val g:StationGrant?=null,val input:StationRequest?=null,
    val result:StationResult?=null,val busy:Boolean=false,val notice:String?=null){
    override fun toString()="StationState(redacted)"
}

class StationController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<StationState>(api,tasks,expired,{StationState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=StationState(notice="Unconfirmed. Check the desktop before requesting again.")}
    fun open(id:UUID){
        clear()
        request { c,n->
            val grant=read(n,api.stationGrant(c,id))
            require(grant.scope_id==id && grant.actions.all{it in stationActions})
            s=StationState(grant)
        }
    }
    fun stop(g:StationGrant){
        val id=g.grant_id?:return
        clear()
        request{c,n->
            val empty=read(n,api.stopStation(c,g.scope_id,StopStation(UUID.randomUUID(),id)))
            require(empty.scope_id==g.scope_id && !empty.online && empty.grant_id==null)
            s=StationState(notice="Sharing stopped")
        }
    }
    fun cancel(){
        val g=s.g?:return clear()
        val op=s.input?.operation_id?:return clear()
        clear()
        request {c,n->
            val result=read(n,api.dismissStation(c,g.scope_id,op))
            require(result.operation_id==op && result.scope_id==g.scope_id)
            s=StationState(notice="Closed · "+result.state)
        }
    }
    fun submit(g:StationGrant,b:StationRequest){
        if(s.g!=g || s.busy)return
        request { c,n->
            s=StationState(g,b,busy=true)
            val r=read(n,api.submitStation(c,g.scope_id,b))
            follow(c,n,g,b,r)
        }
    }
    fun keep(r:StationResult,safe:()->Boolean){
        val g=s.g?:return
        val b=s.input?:return
        if(s.busy || s.result!==r || !safe())return
        request{c,n->
            val a=read(n,api.sourceAccess(c,g.scope_id,"projects",null))
            val note=r.projectSample(b,g,a,System.currentTimeMillis())
            if(note==null){
                s=s.copy(notice="Enable Reviewed project activity in Private history, then request a fresh sample.")
            }else{
                val active=read(n,api.stationGrant(c,g.scope_id))
                require(active.grant_id==g.grant_id && active.online && b.action in active.actions &&
                    safe() && s.result===r && r.expires_at>System.currentTimeMillis())
                val saved=read(n,api.privateSave(c,g.scope_id,note))
                require(saved.record_id==note.record_id && saved.text==note.text && saved.source=="projects")
                s=StationState(g=g,notice="Saved the reviewed aggregate only.")
            }
        }
    }
    fun decide(approve:Boolean,safe:()->Boolean){
        val g=s.g?:return
        val b=s.input?:return
        val card=s.result?.preview?:return
        if(s.busy || !safe() || !card.matches(b,System.currentTimeMillis()))return
        request { c,n->
            require(safe() && card.matches(b,System.currentTimeMillis()))
            s=StationState(g,b,busy=true)
            val result=read(n,api.decideStation(c,g.scope_id,card.decision(b,approve)))
            follow(c,n,g,b,result)
        }
    }
    private suspend fun follow(c:ConnectionCredential,n:Long,g:StationGrant,b:StationRequest,first:StationResult){
        var r=first
        repeat(45){
            require(r.valid(b,g,System.currentTimeMillis()))
            s=StationState(g,b,r,busy=true)
            if(r.state !in listOf("requested","executing","approved"))return
            delay(1600)
            r=read(n,api.stationResult(c,g.scope_id,b.operation_id))
        }
        error("Result unavailable")
    }
}

@Composable fun StationScreen(ctrl:StationController,scopes:List<ScopeDto>){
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
    LaunchedEffect(s.result?.expires_at,s.g?.grant_id){
        val end=s.result?.preview?.expires_at?:s.result?.expires_at?:s.g?.expires_at?.takeIf{it>0}?:return@LaunchedEffect
        while(System.currentTimeMillis()<end && !lock.isDeviceLocked && !lock.isKeyguardLocked)delay(250)
        ctrl.clear()
    }
    AdaFeaturePage("Windows actions","Ask the laptop to do one reviewed thing.",AdaIcon.Monitor){
        AdaScopePicker(scopes,s.g?.scope_id,!s.busy,explanation="Choose Desktop in the signed-in Windows app first, then check its scope here.",preview = listOf(AdaIcon.Monitor to "See if the laptop is online.", AdaIcon.Wrench to "Choose one action, such as Workspace or Calculator.", AdaIcon.Shield to "Approve actions that need review before they run.")){ctrl.open(it)}
        s.notice?.let{AdaNotice(it)}
        if(s.busy)AdaBusy("Waiting for the desktop")
        s.g?.let {g->
            AdaCard(if(g.online)"Desktop connected" else "No active desktop",
                if(!g.online)"Check the folder and connection on the laptop." else if(g.private_display)"Private desktop. View and Calculator can open immediately." else "Shared desktop. Visible actions need review.",
                AdaIcon.Monitor,status=if(g.online)"Online" else "Offline",tone=if(g.online)AdaTone.Success else AdaTone.Quiet){
                if(g.grant_id!=null)AdaOutlinedButton({if(safe())ctrl.stop(g)}){Text("Stop sharing")}
            }
            if(g.online && s.result?.preview==null)key(g.grant_id){
                var target by remember{mutableStateOf("")}
                AdaCard("Choose an action","Find checks names, search checks text. Leave the box blank for Workspace or Calculator.",AdaIcon.Wrench){
                    AdaField(target,{target=it.take(220)},singleLine=true,label={Text("Query or relative path")},supportingText={Text("Use forward slashes for a path.")})
                    AdaActions{g.actions.forEach{a->
                        val b=g.input(a,target,System.currentTimeMillis())
                        AdaOutlinedButton({if(safe() && b!=null)ctrl.submit(g,b)},enabled=b!=null && !s.busy){
                            Text(a.replace('_',' ').replaceFirstChar{it.uppercase()})
                        }
                    }}
                }
            }
        }
        s.result?.let{r->
            r.preview?.let{card->
                AdaCard("Approve one action?",card.action,AdaIcon.Alert,highlighted=true,tone=AdaTone.Caution){
                    Text(card.target,style=MaterialTheme.typography.titleSmall)
                    Text(card.effects)
                    AdaFact("Target version",card.version.toString())
                    AdaFact("Expires",java.time.Instant.ofEpochMilli(card.expires_at).toString())
                    AdaButton({ctrl.decide(true,::safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Approve this action")}
                    AdaTextButton({ctrl.decide(false,::safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Decline")}
                }
            }
            AdaCard("Desktop result","Results here are temporary and cannot issue commands.",AdaIcon.Review,status=r.state+if(r.partial)" · partial" else "",
                tone=when(r.state){"completed"->AdaTone.Success;"unknown"->AdaTone.Caution;else->AdaTone.Accent}){
                if(r.state=="unknown")AdaCallout("Check the desktop before making a new request.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
                r.lines.forEach{Text(it,style=MaterialTheme.typography.bodyMedium)}
                if(s.input?.action in listOf("project","project_public") && r.state=="completed" && r.lines.size>=2){
                    AdaHint("The first two lines are the alias and seven-day snapshot. Keep at most one per alias each UTC day.")
                    AdaButton({ctrl.keep(r,::safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Save these two lines in project history")}
                }
            }
        }
        if(s.input!=null)AdaTextButton(ctrl::cancel){Text("Cancel or clear")}
    }
}
