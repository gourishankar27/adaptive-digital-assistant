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
        val end=s.result?.expires_at?:s.g?.expires_at?.takeIf{it>0}?:return@LaunchedEffect
        while(System.currentTimeMillis()<end && !lock.isDeviceLocked && !lock.isKeyguardLocked)delay(250)
        ctrl.clear()
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        AdaSectionHeading("Windows actions")
        Text("Choose Desktop in the signed-in Windows app first. Results here are temporary and cannot issue commands.")
        scopes.forEach {area->AdaTextButton({ctrl.open(area.id)},enabled=!s.busy){Text("Check · "+area.name)}}
        s.notice?.let{Text(it)}
        s.g?.let {g->
            if(!g.online)Text("No active desktop. Check the folder and connection.")
            if(g.grant_id!=null) AdaTextButton({if(safe())ctrl.stop(g)}){Text("Stop sharing")}
            if(g.online)key(g.grant_id){
                var target by remember{mutableStateOf("")}
                OutlinedTextField(target,{target=it.take(220)},singleLine=true,label={Text("Query or relative path")})
                Text("Use forward slashes for a path. Find checks names, search checks approved text.")
                g.actions.forEach{a->
                    val b=g.input(a,target,System.currentTimeMillis())
                    AdaTextButton({if(safe() && b!=null)ctrl.submit(g,b)},enabled=b!=null && !s.busy){
                        Text(a.replaceFirstChar{it.uppercase()})
                    }
                }
            }
        }
        if(s.input!=null)AdaTextButton(ctrl::cancel){Text("Cancel or clear")}
        s.result?.let{r->
            Text("Desktop · "+r.state+if(r.partial)" · partial" else "")
            if(r.state=="unknown")Text("Check the desktop before making a new request.")
            r.lines.forEach{Text(it)}
        }
    }
}
