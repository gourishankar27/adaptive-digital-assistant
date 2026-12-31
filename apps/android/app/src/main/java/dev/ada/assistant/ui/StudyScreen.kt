package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import dev.ada.assistant.audio.clipDigest
import java.util.*
import kotlinx.coroutines.*

data class StudyState(val a:SourceAccess?=null,val cards:List<StudyCard> = emptyList(),
    val documents:List<DocumentUploadDto> = emptyList(),val chunks:List<DocumentChunkDto> = emptyList(),
    val result:StudyResult?=null,val busy:Boolean=false,val failed:Boolean=false,
    /** The passage the owner asked about, what ADA's model suggested for it, and why it could not. */
    val asked:UUID?=null,val suggestions:List<StudySuggestion> = emptyList(),val notice:String?=null){
    override fun toString()="StudyState(redacted)"
}
class StudyController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<StudyState>(api,tasks,expired,{StudyState()}) {
    var writing=false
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
            s=s.copy(chunks=list,asked=null,suggestions=emptyList(),notice=null)
        }
    }
    /** Sends this one passage to ADA's model after the owner's tap. No card is made. */
    fun suggest(a:SourceAccess,chunk:DocumentChunkDto){
        if(!writing || s.busy || a!=s.a || chunk !in s.chunks)return
        s=s.copy(asked=chunk.id,suggestions=emptyList(),notice=null)
        request{c,n->
            val reply=api.studySuggest(c,a.scope_id,SuggestQuestions(UUID.randomUUID(),a.epoch,a.sequence,a.revision,chunk.id,chunk.quote_hash))
            val fault=(reply as? ApiResult.Failure)?.reason
            val notice=when{
                fault==ApiFailure.Validation->"ADA found no clear question in this excerpt. Try another one or write your own."
                fault==ApiFailure.Conflict && reply.code=="study_nothing_new"->"You already have cards for the questions ADA found here."
                fault!=null && fault!=ApiFailure.Unauthorized && fault!=ApiFailure.Conflict->"ADA could not suggest questions this time. Try again or write your own."
                else->null
            }
            if(current(n) && notice!=null){s=s.copy(notice=notice);return@request}
            val result=read(n,reply)
            require(result.matches(chunk))
            s=s.copy(suggestions=result.items)
        }
    }
    fun add(a:SourceAccess,chunk:DocumentChunkDto,topic:String,days:Int,answer:String,breaks:Boolean,question:String?=null){
        if(a!=s.a || chunk !in s.chunks)return
        request{c,n->
            val card=read(n,api.studyAdd(c,a.scope_id,NewCard(UUID.randomUUID(),a.epoch,a.sequence,a.revision,
                topic,days,TimeZone.getDefault().id,chunk.id,chunk.quote_hash,answer,breaks,question=question?.trim()?.ifEmpty{null})))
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
    AdaFeaturePage("Study and practice","Cards you make from your own documents.",AdaIcon.Study){
        AdaScopePicker(scopes,s.a?.scope_id,!s.busy,preview = listOf(AdaIcon.Shield to "Turn study on or off for that scope.", AdaIcon.Add to "Make a card from a document you uploaded.", AdaIcon.Study to "Practise a card and see when it is due next.")){ctrl.open(it)}
        if(s.failed)AdaNotice("Unconfirmed. Reopen and check for a changed source or access.",error=true)
        if(s.busy)AdaBusy("Opening study")
        s.a?.let{a->
            AdaCard(if(a.enabled)"Study is on here" else "Allow study in this scope",icon=AdaIcon.Shield,status=if(a.enabled)"On" else "Off",tone=if(a.enabled)AdaTone.Success else AdaTone.Quiet){
                Text(a.warning,style=MaterialTheme.typography.bodyMedium)
                val change={ctrl.open(a.scope_id,SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,!a.enabled))}
                if(a.enabled)AdaTextButton(change,enabled=!s.busy){Text("Turn off study")}
                else AdaButton(change,Modifier.fillMaxWidth(),enabled=!s.busy){Text("Allow study in this scope")}
            }
            if(a.enabled && !s.busy){
                s.result?.let{PracticePanel(ctrl,a,it)}
                if(s.cards.isNotEmpty())AdaSectionHeading("Your cards")
                s.cards.forEach{card->
                    AdaCard(if(card.active)card.topic else "Inactive card",
                        if(card.active)"Level ${card.difficulty} · next ${Date(card.due_at)} · ${card.outcome}" else "Expired, isolated or changed source",AdaIcon.Study,tone=if(card.active)AdaTone.Accent else AdaTone.Quiet){
                        AdaActions{
                            if(card.active)AdaButton({ctrl.practice(a,card,"open")}){Text("Practice now")}
                            AdaTextButton({ctrl.practice(a,card,"erase")}){Text("Confirm erasing this card and its ratings")}
                        }
                    }
                }
                AdaCard("Make a card","Pick a document, then the exact words to learn.",AdaIcon.Add){
                    AdaOutlinedButton({ctrl.documents(a)},Modifier.fillMaxWidth()){Text("Choose an uploaded document")}
                    s.documents.forEach{d->
                        AdaChoice(s.chunks.firstOrNull()?.source_version_id==d.source_version_id,d.filename,{ctrl.pages(a,d,0)},detail="Version ${d.version}")
                    }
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
    var question by remember{mutableStateOf("")}
    var selected by remember{mutableStateOf(s.chunks.firstOrNull{it.id==s.asked}?:s.chunks.first())}
    val givesAway=answer.isNotBlank() && question.contains(answer,ignoreCase=true)
    AdaCard("Choose the excerpt","Imported excerpts are untrusted. Select one and check the key.",AdaIcon.Sources,highlighted=true){
        AdaOptions(s.chunks.map{it to "Lines ${it.line_start}–${it.line_end}"},selected){selected=it;answer="";question=""}
        s.documents.firstOrNull{it.source_version_id==selected.source_version_id}?.let{d->
            val last=s.chunks.last().ordinal
            if(last<d.chunk_count)AdaTextButton({ctrl.pages(a,d,last)}){Text("Next excerpts")}
        }
        AdaCallout(selected.quote,icon=AdaIcon.Sources)
        if(ctrl.writing){
            AdaOutlinedButton({ctrl.suggest(a,selected)},Modifier.fillMaxWidth().testTag("study-suggest")){Text("Suggest questions")}
            if(s.asked==selected.id){
                s.notice?.let{AdaNotice(it)}
                s.suggestions.forEach{x->
                    AdaChoice(question==x.question && answer==x.answer,x.question,{topic=x.topic;question=x.question;answer=x.answer},detail="Answer · "+x.answer)
                }
                if(s.suggestions.isNotEmpty())AdaHint("Written by ADA’s model from this excerpt. Pick one, check it, then confirm the card below.")
            }
            AdaField(question,{question=it.take(200)},label={Text("Question · optional")})
            if(givesAway)AdaHint("The question contains its answer.")
        }
        AdaField(topic,{topic=it.take(60)},label={Text("Topic")},singleLine=true)
        AdaField(answer,{answer=it.take(80)},label={Text("Exact missing term · unique in excerpt")},singleLine=true)
        AdaField(days,{days=it.filter(Char::isDigit).take(2)},label={Text("Study days · 1 to 90")},singleLine=true)
        AdaToggle(breaks,"Offer on a typed study break at home",{breaks=it})
        if(breaks)AdaHint("Try “I have five minutes free to study.” in a current chat with memory and outreach on.")
        AdaButton({ctrl.add(a,selected,topic,days.toInt(),answer,breaks,question)},Modifier.fillMaxWidth(),enabled=topic.isNotBlank() &&
            (days.toIntOrNull()?:0) in 1..90 && answer.isNotBlank() && selected.quote.contains(answer) &&
            !givesAway && (question.isBlank() || question.trim().length>=5)){Text("Confirm card")}
    }
}
@Composable private fun PracticePanel(ctrl:StudyController,a:SourceAccess,result:StudyResult){
    result.card?.takeIf{it.active}?.let{card->
        var reply by remember(card.record_id){mutableStateOf("")}
        AdaCard("Practice",card.topic,AdaIcon.Study,highlighted=true){
            Text(card.question.orEmpty(),style=MaterialTheme.typography.titleLarge)
            AdaField(reply,{reply=it.take(1000)},label={Text("Your answer · not retained")})
            AdaButton({ctrl.practice(a,card,"check",reply)},Modifier.fillMaxWidth(),enabled=reply.isNotBlank()){Text("Check against rubric")}
            result.clue?.let{AdaCallout(it,icon=AdaIcon.Spark)}
            result.rubric?.let{AdaCallout("${result.check} · $it",icon=AdaIcon.Review)}
            result.citation?.let{c->
                AdaHint("Imported source ${c.source_id} · version ${c.version} · characters ${c.start}–${c.end}")
                AdaCallout(c.quote,icon=AdaIcon.Sources)
                Text("Key · "+studySpan(c.quote,c.answer_start,c.answer_end),style=MaterialTheme.typography.titleSmall)
            }
            AdaSettingsHeading("Need a hand?")
            AdaActions{listOf("hint" to "Hint","source" to "Show source","retry" to "Try a simpler step").forEach{(op,label)->
                AdaOutlinedButton({ctrl.practice(a,card,op)}){Text(label)}
            }}
            AdaSettingsHeading("How did it go?")
            AdaActions{listOf("correct" to "I got it","helped" to "I used help").forEach{(op,label)->AdaOutlinedButton({ctrl.practice(a,card,op)}){Text(label)}}}
            AdaActions{listOf("skip" to "Skip","today" to "Not today","wrong_key" to "Wrong key · retire").forEach{(op,label)->
                AdaTextButton({ctrl.practice(a,card,op)}){Text(label)}
            }}
        }
    }
}
