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
    AdaFeaturePage("Talk through code","Set questions that help you explain a piece of code.",AdaIcon.Code){
        AdaCallout("Local only, for five minutes. No editor access, microphone or execution. Share only reviewed, non-sensitive code.",icon=AdaIcon.Shield)
        if(s.failed)AdaNotice("Session unavailable. Your selection was cleared.",error=true)
        AdaScopePicker(scopes,s.area,s.area==null,explanation="Choosing a scope starts a five-minute session.",preview = listOf(AdaIcon.Code to "Paste up to 120 lines of code.", AdaIcon.Spark to "Go through set questions one at a time, or only listen.", AdaIcon.Shield to "Stop and clear at any time.")){ctrl.start(it)}
        if(s.area!=null)key(s.area,s.start){
            var draft by remember{mutableStateOf("")}
            var code by remember{mutableStateOf<SelectedCode?>(null)}
            var step by remember{mutableIntStateOf(0)}
            var listen by remember{mutableStateOf(false)}
            var problem by remember{mutableStateOf(false)}
            LaunchedEffect(s.until){
                while(!lock.isDeviceLocked && SystemClock.elapsedRealtime()<s.until)delay(150)
                ctrl.clear()
            }
            if(code==null)AdaCard("Paste your code","Up to 120 lines and 4096 characters.",AdaIcon.Code,highlighted=true){
                AdaField(draft,{draft=it;problem=false},label={Text("Review up to 120 lines and 4096 characters")},minLines=5,
                    keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
                if(problem)AdaNotice("Select a smaller, non-sensitive excerpt.",error=true)
                AdaButton({code=selectedCode(draft,s.start);problem=code==null;draft="";step=0},Modifier.fillMaxWidth()){Text("Pin this selection")}
            }
            code?.let{v->
                if(!listen)AdaCard("Question ${step+1}",icon=AdaIcon.Spark,highlighted=true){
                    Text(v.prompt(false,step),style=MaterialTheme.typography.titleMedium)
                    AdaButton({if(v.valid(SystemClock.elapsedRealtime(),!lock.isDeviceLocked))step++ else ctrl.clear()},Modifier.fillMaxWidth()){Text("Next question")}
                }
                AdaCard("Your selection","Fingerprint "+v.hash.take(12),AdaIcon.Code){
                    Text(v.text.lines().mapIndexed{i,l->"${i+1}  $l"}.joinToString("\n"),style=MaterialTheme.typography.bodySmall.copy(fontFamily=androidx.compose.ui.text.font.FontFamily.Monospace))
                    AdaToggle(listen,"Listen only · no prompts or recording",{listen=it},switch=true)
                    AdaTextButton({code=null;step=0}){Text("Clear and select a revision")}
                }
            }
            AdaOutlinedButton({ctrl.clear()},Modifier.fillMaxWidth()){Text("Stop and clear")}
        }
    }
}
