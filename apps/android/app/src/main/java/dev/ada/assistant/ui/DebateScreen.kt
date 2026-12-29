package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.util.*
import kotlinx.coroutines.*

data class DebateState(val busy:Boolean=false,val error:Boolean=false,val lines:List<DatedLine>?=null,
    val result:Argument?=null,val generation:UUID=UUID.randomUUID())
class DebateController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<DebateState>(api,tasks,expired,{DebateState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=DebateState(error=true)}
    fun find(row:ConversationDto,query:String,zone:String){
        request{c,n->
            val items=read(n,api.debateFind(c,row.scope_id,FindEvidence(row.id,zone,query))).items
            require(items.size<=16 && items.all{it.timezone==zone && it.equivalent(it)})
            s=s.copy(lines=items,result=null)
        }
    }
    fun argue(row:ConversationDto,decision:String,zone:String,tradeoff:String,against:DatedLine?,support:DatedLine?){
        val items=s.lines.orEmpty()
        if(listOfNotNull(against,support).any{it !in items})return
        request{c,n->
            val answer=read(n,api.debateArgue(c,row.scope_id,Decision(row.id,zone,decision,tradeoff,against?.span(),support?.span())))
            require(if(against==null)answer.challenge==null else against.equivalent(answer.challenge))
            require(if(support==null)answer.support==null else support.equivalent(answer.support))
            s=s.copy(result=answer)
        }
    }
    fun withdraw(row:ConversationDto,item:DatedLine){
        if(item !in s.lines.orEmpty())return
        request{c,n->
            read(n,api.debateRemove(c,row.scope_id,Withdrawal(row.id,UUID.randomUUID(),item.version_id,requireNotNull(c.dataEpoch))))
            clear()
        }
    }
}

@Composable internal fun DebateScreen(ctrl:DebateController,row:ConversationDto?){
    val s by ctrl.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        FeatureHeading(Feature.Debate, "Challenge one decision")
        if(row==null)Text("Open the conversation you want to use first.")
        else key(row.id,s.generation){
            var decision by remember{mutableStateOf("")}
            var tradeoff by remember{mutableStateOf("time")}
            var query by remember{mutableStateOf("")}
            var against by remember{mutableStateOf<DatedLine?>(null)}
            var support by remember{mutableStateOf<DatedLine?>(null)}
            var passage by remember{mutableStateOf<DatedLine?>(null)}
            val zone=remember{TimeZone.getDefault().id}
            if(s.error)Text("Could not verify the evidence. Start a fresh review.")
            Text("Current conversation · typed owner messages only · $zone")
            if(s.result==null){
                OutlinedTextField(decision,{decision=it.take(400)},label={Text("Proposed decision")})
                Text("Challenge on $tradeoff")
                listOf("time","cost","reversibility").forEach{option->AdaTextButton({tradeoff=option}){Text(option)}}
                OutlinedTextField(query,{query=it.take(80)},label={Text("Optional exact text to find")})
                AdaTextButton({against=null;support=null;ctrl.find(row,query,zone)},enabled=!s.busy){Text("Review my words")}
                s.lines?.let{lines->
                    if(lines.isEmpty())Text("No matching typed evidence.")
                    lines.forEach{line->
                        Text(line.date+" · "+when(line){against->"against";support->"for";else->"unselected"})
                        Text(line.quote)
                        AdaTextButton({against=line;if(support==line)support=null},enabled=!s.busy){Text("Evidence against")}
                        AdaTextButton({support=line;if(against==line)against=null},enabled=!s.busy){Text("Evidence for")}
                        AdaTextButton({ctrl.withdraw(row,line)},enabled=!s.busy){Text("Disputed · exclude this message from future debates")}
                    }
                }
                AdaButton({ctrl.argue(row,decision,zone,tradeoff,against,support)},enabled=!s.busy && decision.isNotBlank()){
                    Text("Challenge this decision")
                }
            }else{
                s.result?.let{result->
                    Text(result.objection)
                    result.challenge?.let{item->AdaTextButton({passage=item;ctrl.argue(row,decision,zone,tradeoff,against,support)},enabled=!s.busy){Text("Open original objection evidence")}}
                    Text(result.counterpoint)
                    result.support?.let{item->AdaTextButton({passage=item;ctrl.argue(row,decision,zone,tradeoff,against,support)},enabled=!s.busy){Text("Open original supporting evidence")}}
                    Text(result.uncertainty)
                    if(!s.busy)passage?.let{line->
                        Text("Typed chat · ${line.date} · ${line.timezone} · characters ${line.start}–${line.end}")
                        Text(line.quote)
                        AdaTextButton({ctrl.withdraw(row,line)}){Text("Disputed · exclude from debates")}
                    }
                }
            }
            AdaTextButton({ctrl.clear()}){Text("End review and clear")}
        }
    }
}
