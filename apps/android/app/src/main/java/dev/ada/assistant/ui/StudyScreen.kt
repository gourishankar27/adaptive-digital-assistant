package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import dev.ada.assistant.audio.clipDigest
import java.util.*
import kotlinx.coroutines.*

data class StudyState(val a:SourceAccess?=null,val cards:List<StudyCard> = emptyList(),
    val documents:List<DocumentUploadDto> = emptyList(),val chunks:List<DocumentChunkDto> = emptyList(),
    val result:StudyResult?=null,val busy:Boolean=false,val failed:Boolean=false){
    override fun toString()="StudyState(redacted)"
}
class StudyController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<StudyState>(api,tasks,expired,{StudyState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=StudyState(failed=true)}
    fun open(id:UUID,body:SourceConsent?=null,offer:StudyCard?=null){
        clear()
        request{c,n->load(c,n,id,body,offer)}
    }
    private suspend fun load(c:ConnectionCredential,n:Long,id:UUID,body:SourceConsent?=null,offer:StudyCard?=null){
        val a=read(n,api.studyAccess(c,id,body))
        require(a.version==STUDY && a.scope_id==id && a.source=="study" &&
            (c.dataEpoch==null || c.dataEpoch==a.epoch) && (body==null || a.last_operation==body.operation_id && a.enabled==body.enabled))
        s=StudyState(a,busy=true)
        if(a.enabled){
            val cards=read(n,api.studyCards(c,id)).items
            require(cards.size<=32 && cards.all{it.difficulty in 1..3 && it.revision>0})
            s=s.copy(cards=cards,result=cards.firstOrNull{offer==it && it.active}?.let{StudyResult(it)})
        }
    }
    fun documents(a:SourceAccess){
        request{c,n->
            val now=System.currentTimeMillis()
            s=s.copy(documents=read(n,api.documentUploads(c,a.scope_id)).filter{
                it.state=="ready" && it.scope_id==a.scope_id && it.available_from<=now &&
                    (it.available_to==null || now<it.available_to) && it.trust_class=="imported_untrusted"
            },result=null,chunks=emptyList())
        }
    }
    fun pages(a:SourceAccess,d:DocumentUploadDto,offset:Int){
        if(d !in s.documents || offset !in 0..511)return
        request{c,n->
            val list=read(n,api.documentChunks(c,d.source_version_id,8,offset))
            require(list.all{it.scope_id==a.scope_id && it.source_version_id==d.source_version_id &&
                it.quote_hash==clipDigest(it.quote.toByteArray())})
            s=s.copy(chunks=list)
        }
    }
    fun add(a:SourceAccess,chunk:DocumentChunkDto,topic:String,days:Int,answer:String,breaks:Boolean){
        if(a!=s.a || chunk !in s.chunks)return
        request{c,n->
            val card=read(n,api.studyAdd(c,a.scope_id,NewCard(UUID.randomUUID(),a.epoch,a.sequence,a.revision,
                topic,days,TimeZone.getDefault().id,chunk.id,chunk.quote_hash,answer,breaks)))
            load(c,n,a.scope_id,offer=card)
        }
    }
    fun practice(a:SourceAccess,card:StudyCard,action:String,response:String?=null){
        if(a!=s.a || card !in s.cards)return
        request{c,n->
            val result=read(n,api.studyPractice(c,a.scope_id,Practice(UUID.randomUUID(),a.epoch,a.sequence,a.revision,
                card.record_id,card.revision,action,response)))
            if(action=="erase")load(c,n,a.scope_id)
            else{
                val next=requireNotNull(result.card)
                require(next.record_id==card.record_id && next.revision>=card.revision)
                result.citation?.let{require(clipDigest(it.quote.toByteArray())==it.quote_hash &&
                    studySpan(it.quote,it.answer_start,it.answer_end)!=null)}
                s=s.copy(result=result,cards=s.cards.map{if(it==card)next else it},documents=emptyList(),chunks=emptyList())
            }
        }
    }
}
@Composable internal fun StudyScreen(ctrl:StudyController,scopes:List<ScopeDto>){
    val s by ctrl.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        FeatureHeading(Feature.Study, "Study and practice")
        scopes.forEach{area->AdaTextButton({ctrl.open(area.id)},enabled=!s.busy){Text(area.name)}}
        if(s.failed)Text("Unconfirmed. Reopen and check for a changed source or access.")
        s.a?.let{a->
            Text(a.warning)
            AdaTextButton({ctrl.open(a.scope_id,SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,!a.enabled))},enabled=!s.busy){
                Text(if(a.enabled)"Turn off study" else "Allow study in this scope")
            }
            if(a.enabled && !s.busy){
                s.result?.let{PracticePanel(ctrl,a,it)}
                s.cards.forEach{card->
                    Text(if(card.active)"${card.topic} · level ${card.difficulty} · next ${Date(card.due_at)} · ${card.outcome}" else "Inactive · expired, isolated or changed source")
                    if(card.active)AdaTextButton({ctrl.practice(a,card,"open")}){Text("Practice now")}
                    AdaTextButton({ctrl.practice(a,card,"erase")}){Text("Confirm erasing this card and its ratings")}
                }
                AdaButton({ctrl.documents(a)}){Text("Choose an uploaded document")}
                s.documents.forEach{d->
                    AdaTextButton({ctrl.pages(a,d,0)}){Text("${d.filename} · version ${d.version}")}
                }
                if(s.chunks.isNotEmpty())key(s.chunks.first().id){ExcerptForm(ctrl,a,s)}
            }
        }
        AdaTextButton({ctrl.clear()}){Text("Close and clear")}
    }
}
@Composable private fun ExcerptForm(ctrl:StudyController,a:SourceAccess,s:StudyState){
    var topic by remember{mutableStateOf("")}
    var days by remember{mutableStateOf("14")}
    var answer by remember{mutableStateOf("")}
    var breaks by remember{mutableStateOf(false)}
    var selected by remember{mutableStateOf(s.chunks.first())}
    Text("Imported excerpts are untrusted. Select one and check the key.")
    s.chunks.forEach{chunk->
        AdaTextButton({selected=chunk;answer=""}){Text("Lines ${chunk.line_start}–${chunk.line_end}")}
    }
    s.documents.firstOrNull{it.source_version_id==selected.source_version_id}?.let{d->
        val last=s.chunks.last().ordinal
        if(last<d.chunk_count)AdaTextButton({ctrl.pages(a,d,last)}){Text("Next excerpts")}
    }
    Text("Lines ${selected.line_start}–${selected.line_end}")
    Text(selected.quote)
    OutlinedTextField(topic,{topic=it.take(60)},label={Text("Topic")})
    OutlinedTextField(days,{days=it.filter(Char::isDigit).take(2)},label={Text("Study days · 1 to 90")})
    OutlinedTextField(answer,{answer=it.take(80)},label={Text("Exact missing term · unique in excerpt")})
    AdaToggle(breaks,"Offer on a typed study break at home",{breaks=it})
    if(breaks)Text("Try “I have five minutes free to study.” in a current chat with memory and outreach on.")
    AdaButton({ctrl.add(a,selected,topic,days.toInt(),answer,breaks)},enabled=topic.isNotBlank() &&
        (days.toIntOrNull()?:0) in 1..90 && answer.isNotBlank() && selected.quote.contains(answer)){Text("Confirm card")}
}
@Composable private fun PracticePanel(ctrl:StudyController,a:SourceAccess,result:StudyResult){
    result.card?.takeIf{it.active}?.let{card->
        var reply by remember(card.record_id){mutableStateOf("")}
        Text(card.question.orEmpty())
        OutlinedTextField(reply,{reply=it.take(1000)},label={Text("Your answer · not retained")})
        AdaButton({ctrl.practice(a,card,"check",reply)},enabled=reply.isNotBlank()){Text("Check against rubric")}
        result.clue?.let{Text(it)}
        result.rubric?.let{Text("${result.check} · $it")}
        result.citation?.let{c->
            Text("Imported source ${c.source_id} · version ${c.version} · characters ${c.start}–${c.end}")
            Text(c.quote)
            Text("Key · "+studySpan(c.quote,c.answer_start,c.answer_end))
        }
        listOf("hint" to "Hint","source" to "Show source","correct" to "I got it","helped" to "I used help",
            "retry" to "Try a simpler step","skip" to "Skip","today" to "Not today","wrong_key" to "Wrong key · retire").forEach{(op,label)->
            AdaTextButton({ctrl.practice(a,card,op)}){Text(label)}
        }
    }
}
