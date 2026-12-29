package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.time.Instant
import java.util.UUID
import kotlinx.coroutines.CoroutineScope

data class LifeState(
    val busy:Boolean=false,val notice:String?=null,val access:SourceAccess?=null,
    val card:MeetingCard?=null,val query:String="",val draft:NoteChange?=null
){ override fun toString()="LifeState(redacted)" }

class LifeController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<LifeState>(api,tasks,expired,{LifeState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=LifeState(notice="Review unavailable. Check source permissions and reopen to verify changes.")}
    fun open(id:UUID,consent:Boolean?=null){
        val a=s.access
        if(s.busy || consent!=null && a?.scope_id!=id)return
        clear()
        request{c,n->
            val change=if(consent!=null && a!=null)SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,consent) else null
            val result=read(n,api.lifeAccess(c,id,change))
            require(result.version==LIFE && result.source=="life" && result.scope_id==id &&
                (c.dataEpoch==null || result.epoch==c.dataEpoch) && (change==null ||
                    result.last_operation==change.operation_id && result.enabled==consent))
            s=LifeState(access=result)
        }
    }
    fun people(q:String,person:UUID?=null){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || q.isBlank() || person!=null && (s.query!=q || s.card?.choices?.none{it.record_id==person}!=false))return
        s=LifeState(access=a,query=q)
        request{c,n->
            val input=MeetingRequest(q,person)
            val card=read(n,api.meeting(c,a.scope_id,input))
            require(card.matches(input))
            s=s.copy(card=card)
        }
    }
    fun preview(event:String,text:String,parent:HistoryObservation?=null){
        val a=s.access?.takeIf{it.enabled}?:return
        val card=s.card?:return
        val person=card.profile?:return
        if(s.busy || text.isBlank() || !card.notes_enabled ||
            (event=="resolved")!=(parent!=null) || parent!=null && parent !in card.commitments)return
        request{c,n->
            val v=read(n,api.sourceAccess(c,a.scope_id,"notes",null))
            require(v.enabled && v.scope_id==a.scope_id && v.epoch==a.epoch && v.sequence==a.sequence)
            s=s.copy(draft=NoteChange(UUID.randomUUID(),a.epoch,a.sequence,v.revision,UUID.randomUUID(),"notes",
                System.currentTimeMillis(),event,text,subject_ids=listOf(person.record_id),
                parent_ids=listOfNotNull(parent?.record_id),meeting_event=event))
        }
    }
    fun cancel(){s=s.copy(draft=null)}
    fun confirm(d:NoteChange){
        val a=s.access?.takeIf{it.enabled}?:return
        val id=s.card?.profile?.record_id?:return
        if(s.busy || d!=s.draft || d.subject_ids!=listOf(id))return
        val q=MeetingRequest(s.query,id)
        s=LifeState(access=a,query=s.query)
        request{c,n->
            val result=read(n,api.privateSave(c,a.scope_id,d))
            require(result.record_id==d.record_id && result.reviewed && result.subject_ids==listOf(id))
            val card=read(n,api.meeting(c,a.scope_id,q))
            require(card.matches(q))
            s=s.copy(card=card,notice="Reviewed note saved.")
        }
    }
}

@Composable private fun NoteEvidence(label:String,item:HistoryObservation){
    Text(label+" · "+Instant.ofEpochMilli(item.observed_at)+" · "+item.record_id.toString().take(8))
    Text(item.text)
}

@Composable private fun MeetingPanel(ctrl:LifeController,s:LifeState){
    var name by remember{mutableStateOf("")}
    AdaSectionHeading("Before meeting someone")
    Text("Add a person and enable reviewed notes in Private history. No Calendar lookup.")
    OutlinedTextField(name,{name=it.take(120)},label={Text("Name or alias")})
    AdaButton({ctrl.people(name)},enabled=name.isNotBlank() && !s.busy){Text("Find people")}
    val card=s.card
    if(card!=null && name==s.query) {
        card.choices.forEach{choice->
            AdaTextButton({ctrl.people(name,choice.record_id)}){Text(choice.title+" · "+
                Instant.ofEpochMilli(choice.observed_at)+" · "+choice.record_id.toString().take(8))}
        }
        val person=card.profile
        if(person==null && card.choices.isEmpty())Text("No matching person.")
        if(person!=null){
            NoteEvidence(person.title,person)
            if(!card.notes_enabled)Text("Reviewed notes are off.")
            else {
                val d=s.draft
                var words by remember(person.record_id){mutableStateOf("")}
                val last=card.conversation
                if(last==null)Text("No confirmed conversation.") else NoteEvidence("Last conversation",last)
                card.commitments.forEach{item->
                    NoteEvidence("Still open",item)
                    if(d==null)AdaTextButton({ctrl.preview("resolved","Resolved · "+item.record_id,item)}){Text("Review marking this resolved")}
                }
                if(d==null){
                    OutlinedTextField(words,{words=it.take(1000)},label={Text("What you discussed or committed to")})
                    AdaTextButton({ctrl.preview("conversation",words)},enabled=words.isNotBlank()){Text("Review conversation note")}
                    AdaTextButton({ctrl.preview("open",words)},enabled=words.isNotBlank()){Text("Review open commitment")}
                }else{
                    Text("Add "+d.title+" for "+person.title+" · "+Instant.ofEpochMilli(d.observed_at))
                    Text(d.text)
                    AdaButton({ctrl.confirm(d);words=""}){Text("Save linked note")}
                    AdaTextButton(ctrl::cancel){Text("Cancel")}
                }
            }
        }
    }
}

@Composable fun LifeScreen(ctrl:LifeController,scopes:List<ScopeDto>){
    val s by ctrl.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        AdaSectionHeading("My history and people")
        scopes.forEach{area->AdaTextButton({ctrl.open(area.id)},enabled=!s.busy){Text(area.name)}}
        s.notice?.let{Text(it)}
        if(s.busy)LinearProgressIndicator()
        s.access?.let{a->
            Text(a.warning)
            AdaTextButton({ctrl.open(a.scope_id,!a.enabled)},enabled=!s.busy){Text(if(a.enabled)"Turn off private reviews" else "Enable private reviews")}
            if(a.enabled)key(a.scope_id,a.revision){
                MeetingPanel(ctrl,s)
            }
        }
    }
}