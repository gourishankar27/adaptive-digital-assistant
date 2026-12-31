package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.time.Instant
import java.util.UUID
import kotlinx.coroutines.CoroutineScope

data class LifeState(
    val busy:Boolean=false,val notice:String?=null,val access:SourceAccess?=null,
    val compared:DayComparison?=null,val comparing:DayPattern?=null,val trials:List<RoutineItem> = emptyList(),
    val reviewing:RoutineWrite?=null,
    val report:Recap?=null,val selection:RecapSelection?=null,val keys:List<UUID> = emptyList(),
    val output:Pair<RecapExport,ExportReview>?=null,val remove:Pair<EraseSelection,HistoryErasePlan>?=null,
    val results:LifePage?=null,val criteria:LifeQuery?=null,
    val card:MeetingCard?=null,val query:String="",val draft:NoteChange?=null,
    /** A saved recap the server refuses to open because a record inside its dates changed since. */
    val outdated:UUID?=null,
    /** Written by ADA's model for the open draft. It is never saved. */
    val written:WrittenRecap?=null,
){ override fun toString()="LifeState(redacted)" }

class LifeController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<LifeState>(api,tasks,expired,{LifeState()}) {
    var writing=false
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
    fun compare(b:DayPattern){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy)return
        s=LifeState(access=a,comparing=b)
        request{c,n->
            val result=read(n,api.dayPattern(c,a.scope_id,b))
            require(result.pairs.size+result.unmatched.size==result.eligible &&
                result.above+result.below==result.pairs.size && result.pairs.all{it.day in b.start..b.end})
            s=s.copy(compared=result)
        }
    }
    fun trials(){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy)return
        s=LifeState(access=a)
        request{c,n->
            val log=read(n,api.routineLog(c,a.scope_id))
            s=s.copy(trials=log.items,notice=if(log.items.isEmpty())"No trials saved." else null)
        }
    }
    fun prepareTrial(plan:Routine?=null,item:RoutineItem?=null,day:String?=null,outcome:String?=null){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || (plan==null)==(item==null) || item!=null && (item !in s.trials || item.stopped))return
        val command=if(plan!=null)"accept" else if(day!=null)"record" else "stop"
        s=s.copy(reviewing=RoutineWrite(UUID.randomUUID(),a.epoch,a.sequence,a.revision,command,item?.revision?:0,
            item?.record_id?:UUID.randomUUID(),plan,day,outcome),remove=null)
    }
    fun saveTrial(b:RoutineWrite){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || b!=s.reviewing)return
        s=LifeState(access=a)
        request{c,n->
            val result=read(n,api.routineChange(c,a.scope_id,b))
            require(result.matches(b))
            s=s.copy(trials=listOf(result),notice="Trial updated. Your goals and schedules are unchanged.")
        }
    }
    fun draftReport(q:RecapSelection){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || q.sources.isEmpty())return
        s=LifeState(access=a,selection=q)
        request{c,n->
            val report=read(n,api.recap(c,a.scope_id,q))
            require(report.record_id==null && report.items.all{it.source in q.sources && it.record_id !in q.omit})
            s=s.copy(report=report)
        }
    }
    /** Sends the records of this open draft to ADA's model once, after the owner's tap. */
    fun writeReport(sensitive:Boolean){
        val a=s.access?.takeIf{it.enabled}?:return
        val q=s.selection?:return
        val r=s.report?:return
        if(!writing || s.busy || r.items.isEmpty() || r.record_id!=null)return
        s=s.copy(written=null,notice=null)
        request{c,n->
            val reply=api.writeRecap(c,a.scope_id,RecapWrite(UUID.randomUUID(),a.epoch,a.sequence,a.revision,q,r.snapshot,sensitive))
            val fault=(reply as? ApiResult.Failure)?.reason
            val notice=when{
                fault==ApiFailure.Validation->"ADA could not write a recap that its records support. The list below is unchanged."
                fault==ApiFailure.Conflict && reply.code=="recap_empty"->"Everything here is about health, feelings or other private topics. Include private topics to write a recap."
                fault!=null && fault!=ApiFailure.Unauthorized && fault!=ApiFailure.Conflict->"ADA could not write a recap this time. The list below is unchanged."
                else->null
            }
            if(current(n) && notice!=null){s=s.copy(notice=notice);return@request}
            val result=read(n,reply)
            require(result.matches(r))
            s=s.copy(written=result)
        }
    }
    fun storeReport(){
        val a=s.access?:return
        val q=s.selection?:return
        val r=s.report?:return
        if(s.busy || r.items.isEmpty() || r.record_id!=null)return
        val b=RecapSave(UUID.randomUUID(),a.epoch,a.sequence,a.revision,UUID.randomUUID(),q,r.snapshot)
        request{c,n->
            val result=read(n,api.saveRecap(c,a.scope_id,b))
            require(result.record_id==b.record_id && result.snapshot==r.snapshot && result.text==r.text)
            s=LifeState(access=a,report=result,notice="Saved encrypted recap. Open again to recheck sources.")
        }
    }
    fun saved(id:UUID?=null){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || id!=null && id !in s.keys)return
        s=LifeState(access=a)
        request{c,n->
            if(id==null){
                val result=read(n,api.reportList(c,a.scope_id))
                s=s.copy(keys=result.ids,notice=if(result.ids.isEmpty())"No saved reports." else "Opening a report checks current sources.")
            }else{
                val opened=api.reportOpen(c,a.scope_id,id)
                if(current(n) && opened is ApiResult.Failure && opened.reason==ApiFailure.Conflict && opened.code=="life_changed"){
                    s=s.copy(keys=listOf(id),outdated=id)
                    return@request
                }
                val report=read(n,opened)
                require(report.record_id==id)
                s=s.copy(report=report)
            }
        }
    }
    fun eraseReport(id:UUID,confirm:Boolean=false,source:String="reports"){
        val a=s.access?:return
        val prior=s.remove
        if(s.busy || !(source=="reports" && id in s.keys || source=="trials" && s.trials.any{it.record_id==id}))return
        request{c,n->
            if(!confirm){
                val b=EraseSelection(UUID.randomUUID(),source,"record",id,a.epoch,a.sequence)
                val result=read(n,api.reviewErasure(c,a.scope_id,b))
                require(result.operation_id==b.operation_id && result.review_required.isEmpty() && result.matches.any{it.id==id})
                s=s.copy(remove=b to result)
            }else if(prior!=null && prior.first.target_id==id && prior.first.source==source){
                val result=read(n,api.eraseHistory(c,a.scope_id,EraseReview(prior.first,prior.second.issued_at,prior.second.preview_hash)))
                require(result.operation_id==prior.first.operation_id && result.state=="completed")
                s=LifeState(notice="Removed record. Reopen scope to continue.")
            }
        }
    }
    fun export(confirm:Boolean=false){
        val a=s.access?:return
        val q=s.selection?:return
        val r=s.report?:return
        if(s.busy || r.items.isEmpty())return
        val ready=s.output
        request{c,n->
            if(!confirm){
                val b=RecapExport(UUID.randomUUID(),a.epoch,a.sequence,a.revision,q,r.snapshot)
                val v=read(n,api.previewReport(c,a.scope_id,b))
                require(v.matches(r,b.operation_id))
                s=s.copy(output=b to v)
            }else if(ready!=null && ready.first.selection==q && ready.first.snapshot==r.snapshot){
                val (b,v)=ready
                val result=read(n,api.exportReport(c,a.scope_id,ExportTap(b,v.issued_at,v.preview_hash)))
                require(result==v)
                s=LifeState(access=a,notice="Exported readable report to "+v.destination)
            }
        }
    }
    fun search(q:LifeQuery){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || q.sources.isEmpty() || q.offset!=0 && (q.expected_snapshot!=s.results?.snapshot || q.offset!=s.results?.next_offset))return
        s=LifeState(access=a,criteria=q)
        request{c,n->
            val page=read(n,api.lifeSearch(c,a.scope_id,q))
            require(page.matches(q))
            s=s.copy(results=page)
        }
    }
    fun rating(level:Int,words:String){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || level !in 1..5 || words.isBlank())return
        s=LifeState(access=a)
        request{c,n->
            val v=read(n,api.sourceAccess(c,a.scope_id,"notes",null))
            require(v.enabled && v.scope_id==a.scope_id && v.epoch==a.epoch && v.sequence==a.sequence)
            s=s.copy(draft=NoteChange(UUID.randomUUID(),a.epoch,a.sequence,v.revision,UUID.randomUUID(),"notes",
                System.currentTimeMillis(),"Feeling report",words,feeling=level))
        }
    }
    fun saveRating(b:NoteChange){
        val a=s.access?.takeIf{it.enabled}?:return
        if(s.busy || s.draft!=b || b.feeling==null)return
        s=LifeState(access=a)
        request{c,n->
            val saved=read(n,api.privateSave(c,a.scope_id,b))
            require(saved.reviewed && saved.record_id==b.record_id && saved.feeling==b.feeling)
            s=s.copy(notice="Saved to reviewed notes.")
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
    AdaHint(label+" · "+Instant.ofEpochMilli(item.observed_at)+" · "+item.record_id.toString().take(8))
    Text(item.text)
}

@Composable private fun MeetingPanel(ctrl:LifeController,s:LifeState){
    var name by remember{mutableStateOf("")}
    AdaCard("Before meeting someone","Add a person and enable reviewed notes in Private history. No Calendar lookup.",AdaIcon.People){
        AdaField(name,{name=it.take(120)},label={Text("Name or alias")},singleLine=true)
        AdaButton({ctrl.people(name)},Modifier.fillMaxWidth(),enabled=name.isNotBlank() && !s.busy){Text("Find people")}
        val card=s.card
        if(card!=null && name==s.query) {
            card.choices.forEach{choice->
                AdaOutlinedButton({ctrl.people(name,choice.record_id)},Modifier.fillMaxWidth()){Text(choice.title+" · "+
                    Instant.ofEpochMilli(choice.observed_at)+" · "+choice.record_id.toString().take(8))}
            }
            val person=card.profile
            if(person==null && card.choices.isEmpty())AdaHint("No matching person.")
            if(person!=null){
                AdaSettingsHeading(person.title)
                NoteEvidence(person.title,person)
                if(!card.notes_enabled)AdaCallout("Reviewed notes are off.")
                else {
                    val d=s.draft
                    var words by remember(person.record_id){mutableStateOf("")}
                    val last=card.conversation
                    if(last==null)AdaHint("No confirmed conversation.") else NoteEvidence("Last conversation",last)
                    card.commitments.forEach{item->
                        NoteEvidence("Still open",item)
                        if(d==null)AdaTextButton({ctrl.preview("resolved","Resolved · "+item.record_id,item)}){Text("Review marking this resolved")}
                    }
                    if(d==null){
                        AdaField(words,{words=it.take(1000)},label={Text("What you discussed or committed to")},minLines=2)
                        AdaActions{
                            AdaOutlinedButton({ctrl.preview("conversation",words)},enabled=words.isNotBlank()){Text("Review conversation note")}
                            AdaOutlinedButton({ctrl.preview("open",words)},enabled=words.isNotBlank()){Text("Review open commitment")}
                        }
                    }else{
                        AdaCallout("Add "+d.title+" for "+person.title+" · "+Instant.ofEpochMilli(d.observed_at)+"\n"+d.text,icon=AdaIcon.Review)
                        AdaButton({ctrl.confirm(d);words=""},Modifier.fillMaxWidth()){Text("Save linked note")}
                        AdaTextButton(ctrl::cancel){Text("Cancel")}
                    }
                }
            }
        }
    }
}

@Composable fun LifeScreen(ctrl:LifeController,scopes:List<ScopeDto>){
    val s by ctrl.state.collectAsStateWithLifecycle()
    AdaFeaturePage("My history and people","Look back at records you already reviewed. A recap lists those records. ADA’s model writes one only when you ask.",AdaIcon.Timeline){
        AdaScopePicker(scopes,s.access?.scope_id,!s.busy,preview = listOf(AdaIcon.Shield to "Turn private reviews on or off for that scope.", AdaIcon.Timeline to "Look back over the days you choose, or draft a recap.", AdaIcon.People to "Prepare before meeting someone.")){ctrl.open(it)}
        s.notice?.let{AdaNotice(it)}
        if(s.busy)AdaBusy("Looking through your records")
        s.access?.let{a->
            AdaAccessCard("Private reviews",a.warning,a.enabled,!s.busy,"Enable private reviews","Turn off private reviews"){ctrl.open(a.scope_id,!a.enabled)}
            if(a.enabled)key(a.scope_id,a.revision){
                HistoryPanel(ctrl,s)
                MeetingPanel(ctrl,s)
            }
        }
    }
}

@Composable internal fun FactPanel(f:LifeFact){
    AdaCard(f.label,f.day+" · "+f.source+" · "+f.evidence,AdaIcon.Timeline,status=f.rating?.let{"$it/5"}){
        Text(f.text+if(f.fragment)"…" else "")
        f.rating?.let{AdaHint("My feeling · $it/5")}
        AdaHint(listOfNotNull(Instant.ofEpochMilli(f.at).toString(),f.original_zone?.let{"Source zone · $it"},
            f.original_offset?.let{"Source UTC offset in minutes · $it"},f.record_id.toString()+" · revision "+f.revision).joinToString("\n"))
    }
}
@Composable private fun HistoryPanel(ctrl:LifeController,s:LifeState){
    var feeling by remember{mutableStateOf("")}
    var words by remember{mutableStateOf("")}
    val note=s.draft
    if(note?.feeling!=null)AdaCard("Save this report?",note.feeling.toString()+"/5 · "+Instant.ofEpochMilli(note.observed_at),AdaIcon.Heart,highlighted=true){
        Text(note.text)
        AdaButton({ctrl.saveRating(note);words="";feeling=""},Modifier.fillMaxWidth()){Text("Save my report")}
        AdaTextButton(ctrl::cancel){Text("Cancel")}
    }else AdaCard("Report how I feel","1 is low and 5 is high. Use your own scale consistently. Enable Reviewed notes first.",AdaIcon.Heart){
        AdaOptions(('1'..'5').map{it.toString() to it.toString()},feeling,label="Rating"){feeling=it}
        AdaField(words,{words=it.take(1000)},label={Text("My words")},minLines=2)
        AdaOutlinedButton({ctrl.rating(feeling.toIntOrNull()?:0,words)},Modifier.fillMaxWidth(),enabled=words.isNotBlank() && feeling.isNotEmpty()){
            Text("Review report")
        }
    }
    val today=remember{java.time.LocalDate.now()}
    var start by remember{mutableStateOf(today.minusDays(6).toString())}
    var end by remember{mutableStateOf(today.toString())}
    var zone by remember{mutableStateOf(java.time.ZoneId.systemDefault().id)}
    var selected by remember{mutableStateOf(listOf("notes"))}
    var term by remember{mutableStateOf("")}
    var score by remember{mutableStateOf("")}
    var compare by remember{mutableStateOf(false)}
    val request=LifeQuery(start,end,zone,selected,term,compare,if(compare)score.toIntOrNull() else null)
    AdaCard("Look back","Choose the dates and the sources to search.",AdaIcon.Search){
        Row(horizontalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
            AdaField(start,{start=it.take(10)},Modifier.weight(1f),label={Text("Start YYYY-MM-DD")},singleLine=true)
            AdaField(end,{end=it.take(10)},Modifier.weight(1f),label={Text("End YYYY-MM-DD")},singleLine=true)
        }
        AdaField(zone,{zone=it.take(80)},label={Text("Time zone")},singleLine=true)
        AdaSettingsHeading("Sources")
        AdaActions{lifeSources.forEach{v->AdaChoiceChip(v in selected,v.replace('_',' ').replaceFirstChar{it.uppercase()},{selected=if(v !in selected)selected+v else selected-v})}}
        AdaField(term,{term=it.take(120)},label={Text("Find words on the same day")},singleLine=true)
        AdaToggle(compare,"Compare days by how I felt",{compare=it})
        if(compare)AdaOptions(('1'..'5').map{it.toString() to it.toString()},score,label="My rating to match"){score=it}
        AdaButton({ctrl.search(request)},Modifier.fillMaxWidth(),enabled=!s.busy && selected.isNotEmpty()){Text("Find days")}
    }
    val page=s.results
    if(page!=null && s.criteria?.copy(expected_snapshot=null,offset=0)==request){
        AdaCard("Matching days · "+page.matched.size,"Shared dates do not establish a cause.",AdaIcon.Timeline,highlighted=true){
            page.clarifier?.let{AdaCallout(it)}
            if(page.excluded.isNotEmpty())AdaHint("Unavailable · "+page.excluded.joinToString())
            if(page.conflicts.isNotEmpty())AdaCallout("Conflicting ratings · "+page.conflicts.joinToString(),tone=AdaTone.Caution,icon=AdaIcon.Alert)
            page.coverage.forEach{(k,v)->AdaFact(k.replace('_',' ').replaceFirstChar{it.uppercase()},"${v.records} records, ${v.days} days, ${v.missing} days without records")}
        }
        page.items.forEach{FactPanel(it)}
        page.next_offset?.let{offset->AdaOutlinedButton({ctrl.search(request.copy(offset=offset,expected_snapshot=page.snapshot))},Modifier.fillMaxWidth()){Text("More evidence")}}
    }
    RecapPanel(ctrl,s,request)
    TrialPanel(ctrl,s,request)
}

@Composable private fun WrittenPanel(ctrl:LifeController,s:LifeState,r:Recap){
    var sensitive by remember(r.snapshot){mutableStateOf(false)}
    AdaCard("Written recap","ADA’s model can write a few sentences from the records below. Each one shows where it comes from.",AdaIcon.Spark,Modifier.testTag("written-recap")){
        s.written?.let{w->
            w.statements.forEach{line->
                Column{
                    Text(line.text)
                    AdaHint(line.sources.joinToString(" · "){it.day+" "+it.label})
                }
            }
            AdaHint("Written from ${w.used} of ${w.records} records. Check it against them. It is not saved."+
                if(w.left_out>0)" ${w.left_out} ${if(w.left_out==1)"sentence" else "sentences"} without support ${if(w.left_out==1)"was" else "were"} left out." else "")
            if(w.withheld>0)AdaHint("${w.withheld} about private topics ${if(w.withheld==1)"was" else "were"} left out.")
        }
        AdaToggle(sensitive,"Include health, feelings and other private topics",{sensitive=it},Modifier.testTag("written-recap-sensitive"))
        AdaButton({ctrl.writeReport(sensitive)},Modifier.testTag("written-recap-write"),enabled=!s.busy){Text(if(s.written==null)"Write a recap" else "Write it again")}
    }
}

@Composable private fun RecapPanel(ctrl:LifeController,s:LifeState,q:LifeQuery){
    AdaCard("Private recap","Uses the dates, time zone and checked sources above. Choose seven days or a complete calendar month or year.",AdaIcon.Journal){
        if(s.outdated!=null)AdaCallout("A record inside this recap’s dates changed after you saved it, so ADA will not open the old version. Set the same dates above and draft a new one.",
            Modifier.testTag("recap-outdated"),tone=AdaTone.Caution,icon=AdaIcon.Alert)
        AdaActions{listOf("week","month","year").forEach{kind->
            AdaOutlinedButton({ctrl.draftReport(RecapSelection(q.start,q.end,q.timezone,q.sources,kind))},enabled=!s.busy && q.sources.isNotEmpty()){
                Text(if(s.outdated!=null)"Draft a new $kind" else "Draft $kind")
            }
        }}
        AdaHint("Search words and rating filters apply only to Find days.")
        AdaTextButton({ctrl.saved()}){Text("Saved reports")}
    }
    s.keys.forEach{id->
        AdaCard("Saved recap",id.toString(),AdaIcon.Journal,status=if(s.outdated==id)"Out of date" else null,tone=if(s.outdated==id)AdaTone.Caution else AdaTone.Accent){
            AdaActions{
                if(s.outdated!=id)AdaOutlinedButton({ctrl.saved(id)}){Text("Open if current")}
                AdaTextButton({ctrl.eraseReport(id)}){Text("Review deletion")}
            }
            s.remove?.takeIf{it.first.target_id==id}?.second?.let{plan->
                plan.matches.forEach{Text(it.title+" · "+it.id)}
                plan.exclusions.forEach{AdaHint(it)}
                AdaButton({ctrl.eraseReport(id,true)},Modifier.fillMaxWidth()){Text("Delete this recap and its receipt")}
                AdaTextButton({ctrl.saved()}){Text("Cancel")}
            }
        }
    }
    val draft=s.selection
    val r=s.report
    if(r!=null && (draft==null || draft.sources==q.sources && draft.start==q.start && draft.end==q.end && draft.timezone==q.timezone)){
        if(draft!=null && ctrl.writing && r.items.isNotEmpty())WrittenPanel(ctrl,s,r)
        AdaCard(if(draft!=null)"Your draft recap" else "Your recap",icon=AdaIcon.Journal,highlighted=true){
            Text(r.text)
            if(draft!=null){
                draft.omit.forEach{id->
                    AdaTextButton({ctrl.draftReport(draft.copy(omit=draft.omit-id))}){Text("Restore omitted "+id.toString().take(8))}
                }
                if(r.items.isNotEmpty()){
                    val file=s.output?.second
                    if(file!=null){
                        AdaCallout(file.warning,tone=AdaTone.Caution,icon=AdaIcon.Alert)
                        AdaHint(file.destination)
                        Text(file.text)
                        AdaButton({ctrl.export(true)},Modifier.fillMaxWidth()){Text("Create this readable file")}
                        AdaTextButton({ctrl.draftReport(draft)}){Text("Cancel export")}
                    }else{
                        AdaButton(ctrl::storeReport,Modifier.fillMaxWidth()){Text("Save encrypted recap")}
                        AdaTextButton({ctrl.export()}){Text("Preview file in journal exports")}
                    }
                }
            }
        }
        r.items.forEach{f->
            FactPanel(f)
            if(draft!=null && draft.omit.size<64)AdaTextButton({ctrl.draftReport(draft.copy(omit=draft.omit+f.record_id))}){
                Text("Exclude and regenerate")
            }
        }
    }
}
