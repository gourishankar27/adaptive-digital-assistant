package dev.ada.assistant.ui

import android.os.SystemClock
import android.app.KeyguardManager
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.lifecycle.*
import androidx.lifecycle.compose.*
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*

data class SelectionState(val area:UUID?=null,val start:Long=0,val until:Long=0,val failed:Boolean=false)
class SelectionController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<SelectionState>(api,tasks,expired,{SelectionState()}) {
    override fun busy(value:Boolean)=Unit
    override fun failed(){s=SelectionState(failed=true)}
    fun start(scope:UUID){
        clear()
        request{c,n->
            val start=SystemClock.elapsedRealtime()
            while(SystemClock.elapsedRealtime()-start<300000){
                val sent=SystemClock.elapsedRealtime()
                val a=read(n,api.selectionAccess(c,scope))
                val end=minOf(sent+15000,start+300000)
                require(a.version==SELECTION && a.ttl_ms==15000L && a.scope_id==scope &&
                    (c.dataEpoch==null || a.epoch==c.dataEpoch) && SystemClock.elapsedRealtime()<end)
                s=SelectionState(scope,start,end)
                delay(8000)
            }
            clear()
        }
    }
}
@Composable internal fun SelectionScreen(ctrl:SelectionController,scopes:List<ScopeDto>){
    val s by ctrl.state.collectAsStateWithLifecycle()
    val lock=LocalContext.current.getSystemService(KeyguardManager::class.java)
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    DisposableEffect(ctrl,lifecycle){
        val watch=LifecycleEventObserver{_,e->if(e==Lifecycle.Event.ON_PAUSE)ctrl.clear()}
        lifecycle.addObserver(watch)
        onDispose{lifecycle.removeObserver(watch);ctrl.clear()}
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        FeatureHeading(Feature.Code, "Talk through code")
        Text("Local only · five minutes. No editor access, microphone or execution. Share only reviewed, non-sensitive code.")
        if(s.failed)Text("Session unavailable. Your selection was cleared.")
        if(s.area==null)scopes.forEach{area->AdaTextButton({ctrl.start(area.id)}){Text("Start · "+area.name)}}
        else key(s.area,s.start){
            var draft by remember{mutableStateOf("")}
            var code by remember{mutableStateOf<SelectedCode?>(null)}
            var step by remember{mutableIntStateOf(0)}
            var listen by remember{mutableStateOf(false)}
            var problem by remember{mutableStateOf(false)}
            LaunchedEffect(s.until){
                while(!lock.isDeviceLocked && SystemClock.elapsedRealtime()<s.until)delay(150)
                ctrl.clear()
            }
            AdaButton({ctrl.clear()}){Text("Stop and clear")}
            if(code==null){
                OutlinedTextField(draft,{draft=it;problem=false},label={Text("Review up to 120 lines and 4096 characters")},
                    keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
                if(problem)Text("Select a smaller, non-sensitive excerpt.")
                AdaButton({code=selectedCode(draft,s.start);problem=code==null;draft="";step=0}){Text("Pin this selection")}
            }
            code?.let{v->
                Text("Selection · "+v.hash.take(12))
                Text(v.text.lines().mapIndexed{i,l->"${i+1}  $l"}.joinToString("\n"))
                AdaToggle(listen,"Listen only · no prompts or recording",{listen=it})
                if(!listen){
                    Text(v.prompt(false,step))
                    AdaTextButton({if(v.valid(SystemClock.elapsedRealtime(),!lock.isDeviceLocked))step++ else ctrl.clear()}){Text("Next question")}
                }
                AdaTextButton({code=null;step=0}){Text("Clear and select a revision")}
            }
        }
    }
}
