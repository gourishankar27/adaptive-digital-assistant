package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import kotlinx.coroutines.CoroutineScope

data class BedtimeState(val area:UUID?=null,val busy:Boolean=false,val goals:List<WorkItemDto> = emptyList(),
    val reply:BedtimeReply?=null,val notice:String?=null,val draft:String?=null,val offset:Int=0,val more:Boolean=false){
    override fun toString()="BedtimeState(redacted)"
}
class BedtimeController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<BedtimeState>(api,tasks,expired,{BedtimeState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=BedtimeState(notice="Reflection unavailable. Check sign-in, time zone and selected sources.")}
    fun open(area:UUID){clear();s=BedtimeState(area)}
    fun goals(){
        val area=s.area ?: return
        if(s.busy || s.reply!=null)return
        request {c,n->
            val rows=read(n,api.workItems(c,area,s.offset))
            require(rows.size<=50 && rows.all{it.scope_id==area && it.version==WORK_PROTOCOL && it.revision>0})
            s=s.copy(goals=rows.filter{it.fields.kind=="goal" && it.fields.status in setOf("planned","done")},
                offset=s.offset+rows.size,more=rows.size==50,notice=if(rows.isEmpty())"No further goals." else null)
        }
    }
    fun start(report:String,style:String,goal:UUID?,sleep:Boolean,exercise:Boolean){
        val area=s.area ?: return
        if(s.busy || s.reply!=null || report.length>1000 || goal!=null && s.goals.none{it.id==goal})return
        request {c,n->
            val zone=ZoneId.systemDefault()
            val reflect=style=="reflect"
            val b=BedtimeInput(requireNotNull(c.dataEpoch),LocalDate.now(zone).toString(),zone.id,
                report.takeIf{style!="quiet" && it.isNotBlank()},goal.takeIf{reflect},reflect && sleep,reflect && exercise,style)
            val out=read(n,api.bedtime(c,area,b))
            require(out.scope_id==area && out.day==b.day && out.missing.all{it=="sleep" && b.use_sleep}
                && (b.wind_down || out.wind_down==null) && (reflect || out.observation==null))
            s=BedtimeState(area,reply=out,draft=b.report)
        }
    }
}

@Composable fun BedtimeScreen(ctrl:BedtimeController,scopes:List<ScopeDto>,journal:Boolean,
    draft:(UUID,String,String)->Unit){
    val s by ctrl.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        FeatureHeading(Feature.Night, "Bedtime")
        Text("Private screen only. One exchange, no chat history or scheduled follow-up.")
        s.notice?.let{Text(it)}
        val id=s.area
        val out=s.reply
        if(id==null)scopes.forEach{scope->AdaTextButton({ctrl.open(scope.id)}){Text(scope.name)}}
        else if(out!=null){
            if(out.line.isNotBlank())Text(out.line)
            out.observation?.let{Text(it)}
            if("sleep" in out.missing) Text("No current sleep interval available.")
            out.wind_down?.let{Text(it)}
            Text(out.closing)
            if(journal)s.draft?.let{words->
                AdaTextButton({draft(id,out.day,words)}){Text("Review my words as a journal draft")}
            }
        } else key(id){
            var report by remember{mutableStateOf("")}
            var style by remember{mutableStateOf("reflect")}
            var sleep by remember{mutableStateOf(false)}
            var exercise by remember{mutableStateOf(false)}
            var goal by remember{mutableStateOf<UUID?>(null)}
            listOf("reflect" to "Reflect","listen" to "Just listen","quiet" to "Good night only").forEach{(value,label)->
                AdaTextButton({style=value},enabled=!s.busy){Text(if(style==value)"Selected · $label" else label)}
            }
            if(style!="quiet")OutlinedTextField(report,{report=it.take(1000)},enabled=!s.busy,label={Text("Today in my words · optional")})
            if(style=="reflect"){
                if(s.offset==0 || s.more)AdaTextButton({goal=null;ctrl.goals()},enabled=!s.busy){Text("Choose a goal · load page")}
                s.goals.forEach{g->AdaToggle(goal==g.id,g.fields.description,{goal=if(it)g.id else null},enabled=!s.busy)}
                if(report.isBlank() && goal==null) AdaToggle(sleep,"Use a permitted sleep interval from today",{sleep=it},enabled=!s.busy)
                AdaToggle(exercise,"Include a brief wind-down",{exercise=it},enabled=!s.busy)
            }
            AdaButton({ctrl.start(report,style,goal,sleep && goal==null && report.isBlank(),exercise)},enabled=!s.busy){Text("I’m going to sleep")}
        }
        if(s.busy)LinearProgressIndicator()
        if(id!=null)AdaTextButton(ctrl::clear){Text("Stop and clear")}
    }
}
