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
    AdaFeaturePage("Challenge my decision","Set objections, tested against words you typed yourself.",AdaIcon.Debate){
        if(row==null)AdaCard("Open a chat first","This uses the messages you typed in one conversation. Open that chat, then come back.",AdaIcon.Chat,highlighted=true)
        else key(row.id,s.generation){
            var decision by remember{mutableStateOf("")}
            var tradeoff by remember{mutableStateOf("time")}
            var query by remember{mutableStateOf("")}
            var against by remember{mutableStateOf<DatedLine?>(null)}
            var support by remember{mutableStateOf<DatedLine?>(null)}
            var passage by remember{mutableStateOf<DatedLine?>(null)}
            val zone=remember{TimeZone.getDefault().id}
            if(s.error)AdaNotice("Could not verify the evidence. Start a fresh review.",error=true)
            AdaHint("Using ${row.title}. Typed owner messages only. $zone")
            if(s.busy)AdaBusy("Checking your words")
            if(s.result==null){
                AdaCard("Your decision",icon=AdaIcon.Debate){
                    AdaField(decision,{decision=it.take(400)},label={Text("Proposed decision")},minLines=2)
                    AdaOptions(listOf("time","cost","reversibility").map{it to it.replaceFirstChar{c->c.uppercase()}},tradeoff,label="Challenge it on"){tradeoff=it}
                }
                AdaCard("Evidence from your chat","Optional. Pick at most one line for and one against.",AdaIcon.Search){
                    AdaField(query,{query=it.take(80)},label={Text("Optional exact text to find")},singleLine=true)
                    AdaOutlinedButton({against=null;support=null;ctrl.find(row,query,zone)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Review my words")}
                    if(s.lines?.isEmpty()==true)AdaHint("No matching typed evidence.")
                }
                s.lines?.forEach{line->
                    val side=when(line){against->"against";support->"for";else->null}
                    AdaCard(line.date,highlighted=side!=null,status=side?.let{"Evidence $it"},tone=if(side=="against")AdaTone.Caution else AdaTone.Success){
                        Text(line.quote)
                        AdaActions{
                            AdaChoiceChip(side=="for","Evidence for",{support=line;if(against==line)against=null},enabled=!s.busy)
                            AdaChoiceChip(side=="against","Evidence against",{against=line;if(support==line)support=null},enabled=!s.busy)
                        }
                        AdaTextButton({ctrl.withdraw(row,line)},enabled=!s.busy){Text("Disputed · exclude this message from future debates")}
                    }
                }
                AdaButton({ctrl.argue(row,decision,zone,tradeoff,against,support)},Modifier.fillMaxWidth(),enabled=!s.busy && decision.isNotBlank()){
                    Text("Challenge this decision")
                }
            }else{
                s.result?.let{result->
                    AdaCard("The objection",icon=AdaIcon.Alert,tone=AdaTone.Caution){
                        Text(result.objection)
                        result.challenge?.let{item->AdaTextButton({passage=item;ctrl.argue(row,decision,zone,tradeoff,against,support)},enabled=!s.busy){Text("Open original objection evidence")}}
                    }
                    AdaCard("The other side",icon=AdaIcon.Check,tone=AdaTone.Success){
                        Text(result.counterpoint)
                        result.support?.let{item->AdaTextButton({passage=item;ctrl.argue(row,decision,zone,tradeoff,against,support)},enabled=!s.busy){Text("Open original supporting evidence")}}
                    }
                    AdaCallout(result.uncertainty)
                    if(!s.busy)passage?.let{line->
                        AdaCard("Original words","Typed chat · ${line.date} · ${line.timezone} · characters ${line.start}–${line.end}",AdaIcon.Sources,highlighted=true){
                            Text(line.quote)
                            AdaTextButton({ctrl.withdraw(row,line)}){Text("Disputed · exclude from debates")}
                        }
                    }
                }
            }
            AdaTextButton({ctrl.clear()}){Text("End review and clear")}
        }
    }
}
