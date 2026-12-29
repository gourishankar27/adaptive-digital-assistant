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
    AdaFeaturePage("Bedtime","A short, set routine to close the day.",AdaIcon.Moon){
        s.notice?.let{AdaNotice(it)}
        val id=s.area
        val out=s.reply
        AdaScopePicker(scopes,id,id==null,explanation="Private screen only. One exchange, no chat history or scheduled follow-up.",preview = listOf(AdaIcon.Moon to "Choose Reflect, Just listen or Good night only.", AdaIcon.Journal to "Add a few words about today if you want to.", AdaIcon.Heart to "Finish with a set closing line.")){ctrl.open(it)}
        if(s.busy)AdaBusy("One moment")
        if(id==null)Unit
        else if(out!=null)AdaCard("Good night",icon=AdaIcon.Moon,highlighted=true){
            if(out.line.isNotBlank())Text(out.line,style=MaterialTheme.typography.titleLarge)
            out.observation?.let{Text(it)}
            if("sleep" in out.missing)AdaHint("No current sleep interval available.")
            out.wind_down?.let{AdaCallout(it,icon=AdaIcon.Heart)}
            Text(out.closing)
            if(journal)s.draft?.let{words->
                AdaOutlinedButton({draft(id,out.day,words)},Modifier.fillMaxWidth()){Text("Review my words as a journal draft")}
            }
        } else key(id){
            var report by remember{mutableStateOf("")}
            var style by remember{mutableStateOf("reflect")}
            var sleep by remember{mutableStateOf(false)}
            var exercise by remember{mutableStateOf(false)}
            var goal by remember{mutableStateOf<UUID?>(null)}
            AdaCard("How would you like to end today?",icon=AdaIcon.Moon){
                AdaOptions(listOf("reflect" to "Reflect","listen" to "Just listen","quiet" to "Good night only"),style,!s.busy){style=it}
                if(style!="quiet")AdaField(report,{report=it.take(1000)},enabled=!s.busy,label={Text("Today in my words · optional")},minLines=3)
                if(style=="reflect"){
                    if(s.offset==0 || s.more)AdaOutlinedButton({goal=null;ctrl.goals()},enabled=!s.busy){Text(if(s.goals.isEmpty())"Choose a goal" else "More goals")}
                    s.goals.forEach{g->AdaToggle(goal==g.id,g.fields.description,{goal=if(it)g.id else null},enabled=!s.busy)}
                    if(report.isBlank() && goal==null) AdaToggle(sleep,"Use a permitted sleep interval from today",{sleep=it},enabled=!s.busy)
                    AdaToggle(exercise,"Include a brief wind-down",{exercise=it},enabled=!s.busy)
                }
                AdaButton({ctrl.start(report,style,goal,sleep && goal==null && report.isBlank(),exercise)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("I’m going to sleep")}
            }
        }
        if(id!=null)AdaTextButton(ctrl::clear){Text("Stop and clear")}
    }
}
