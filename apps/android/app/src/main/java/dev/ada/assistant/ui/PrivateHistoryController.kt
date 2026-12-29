package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Scope screens keep private replies in memory only, while visible in the verified session. */
abstract class PrivateScreen<S>(
    protected val api:AdaApi, private val tasks:CoroutineScope, private val expired:()->Unit,
    private val initial:()->S,
) {
    private val mutable=MutableStateFlow(initial())
    val state=mutable.asStateFlow()
    protected var s:S
        get()=mutable.value
        set(value){mutable.value=value}
    private var credential:ConnectionCredential?=null
    private var ticket=0L
    private var work:Job?=null
    fun bind(c:ConnectionCredential?,enabled:Boolean) { clear(); credential=c?.takeIf {enabled} }
    open fun clear() { ticket++; work?.cancel(); s=initial() }
    protected abstract fun busy(value:Boolean)
    protected abstract fun failed()
    protected fun request(action:suspend (ConnectionCredential,Long)->Unit) {
        val c=credential ?: return
        if(work?.isActive==true) return
        val n=++ticket
        busy(true)
        work=tasks.launch {
            try { action(c,n) }
            catch(cancel:CancellationException){ throw cancel }
            catch(_:Exception) { if(ticket==n) failed() }
            finally { if(ticket==n) busy(false) }
        }
    }
    protected fun current(n:Long)=ticket==n
    protected fun <T> read(n:Long,r:ApiResult<T>):T {
        if (ticket!=n) throw CancellationException()
        if(r is ApiResult.Success) return r.value
        if((r as ApiResult.Failure).reason==ApiFailure.Unauthorized) { bind(null,false);expired() }
        error("Unconfirmed response")
    }
}

data class PrivateHistoryState(
    val choices:List<LabelChoice> = emptyList(),val crop:Pair<UUID,ObjectCrop>?=null,
    val busy:Boolean=false,val notice:String?=null,val access:SourceAccess?=null,val page:HistoryPage?=null,
    val erase:HistoryErasePlan?=null,val erasing:EraseSelection?=null,val pending:List<HistoryCleanup> = emptyList(),
    val change:NoteChange?=null,val files:List<JournalEntry> = emptyList(),val people:List<HistoryObservation> = emptyList(),
) { override fun toString()="PrivateHistoryState(redacted)" }

class PrivateHistoryController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<PrivateHistoryState>(api,tasks,expired,{PrivateHistoryState()}) {
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=PrivateHistoryState(notice="Access or result unconfirmed. Reopen the source to check.")}
    private suspend fun load(c:ConnectionCredential,n:Long,area:UUID,source:String,body:SourceConsent?=null) {
        val a=read(n,api.sourceAccess(c,area,source,body))
        require(a.scope_id==area && a.source==source && a.version==PRIVATE_HISTORY &&
            (c.dataEpoch==null || c.dataEpoch==a.epoch) && a.sequence>=0 && a.revision>=0)
        require(body==null || body.operation_id==a.last_operation && body.enabled==a.enabled &&
            a.revision==body.expected_revision+1)
        s=PrivateHistoryState(access=a,busy=true)
        if (a.enabled) find(c,n,a,HistoryQuery(source))
    }
    fun open(area:UUID,source:String) {
        clear()
        if(source in recordSources) request { c,n -> load(c,n,area,source) }
    }
    fun consent(on:Boolean,days:Int?) {
        val a=s.access ?: return
        if (s.busy || days!=null && days !in 1..36500) return
        clear()
        request { c,n -> load(c,n,a.scope_id,a.source,SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,on,retention_days=days)) }
    }
    private suspend fun find(c:ConnectionCredential,n:Long,a:SourceAccess,q:HistoryQuery) {
        val found=read(n,api.privateSearch(c,a.scope_id,q))
        require(found.items.size<=64 && found.items.all { it.source==a.source && it.reviewed && it.revision>0 })
        s=s.copy(page=found,choices=emptyList(),crop=null,notice=null)
    }
    fun latest(q:String) {
        val a=s.access?.takeIf {it.enabled && it.source=="objects"} ?: return
        if(s.busy || q.isBlank())return
        s=s.copy(page=null,crop=null,choices=emptyList(),change=null)
        request {c,n->
            val result=read(n,api.findLastSeen(c,a.scope_id,ObjectLookup(q.trim())))
            val item=result.latest
            require(item==null || item.source=="objects" && item.reviewed && item.revision>0 && result.choices.isEmpty())
            s=s.copy(page=HistoryPage(listOfNotNull(item)),choices=result.choices,notice=when{
                item!=null->"Last confirmed report"
                result.choices.isEmpty()->"No matching report."
                else->"Which item? Enter a more specific label, or browse the notes when times match."
            })
        }
    }
    fun showCrop(item:HistoryObservation){
        val a=s.access?.takeIf {it.enabled && it.source=="objects"} ?: return
        if(s.page?.items?.contains(item)!=true || !item.has_crop)return
        request {c,n->
            val crop=read(n,api.privateCrop(c,a.scope_id,item.record_id))
            require(crop.crop_rgb.length==4096)
            s=s.copy(crop=item.record_id to crop)
        }
    }
    fun search(query:String,offset:Int=0) {
        val a=s.access?.takeIf {it.enabled} ?: return
        request { c,n -> find(c,n,a,HistoryQuery(a.source,query,offset)) }
    }
    fun references(files:Boolean) {
        val a=s.access?.takeIf {it.enabled} ?: return
        request { c,n ->
            if(files && a.source=="journal_index") {
                val page=read(n,api.journalSearch(c,a.scope_id,JournalSearch()))
                s=s.copy(files=page.items.filter {it.reviewed})
            } else if(!files && a.source!="people") {
                val found=read(n,api.privateSearch(c,a.scope_id,HistoryQuery("people")))
                s=s.copy(people=found.items.filter {it.reviewed && it.source=="people"})
            }
        }
    }
    fun reviewErase(target:String,id:UUID?=null,include:List<UUID> = emptyList()) {
        val a=s.access ?: return
        if(s.busy) return
        val v=EraseSelection(UUID.randomUUID(),a.source,target,id,a.epoch,a.sequence,include)
        s=s.copy(change=null,erase=null,erasing=null)
        request { c,n ->
            val plan=read(n,api.reviewErasure(c,a.scope_id,v))
            require(plan.operation_id==v.operation_id && plan.affected>0 && plan.preview_hash.matches(Regex("[0-9a-f]{64}")))
            s=s.copy(erase=plan,erasing=v)
        }
    }
    fun confirmErase(plan:HistoryErasePlan) {
        val a=s.access ?: return
        val v=s.erasing ?: return
        if (s.busy || s.erase!=plan || v.operation_id!=plan.operation_id || plan.review_required.isNotEmpty()) return
        s=PrivateHistoryState()
        request { c,n ->
            val result=read(n,api.eraseHistory(c,a.scope_id,EraseReview(v,plan.issued_at,plan.preview_hash)))
            require(result.operation_id==v.operation_id && result.sequence>a.sequence)
            load(c,n,a.scope_id,a.source)
            s=s.copy(notice=if(result.state=="completed") "Reviewed records removed. Retire older copies separately."
                else "Access removed. Check pending file cleanup.")
        }
    }
    fun cleanup(retry:HistoryCleanup?=null) {
        val a=s.access ?: return
        if(retry!=null && retry !in s.pending) return
        request { c,n ->
            if (retry!=null) read(n,api.retryCleanup(c,a.scope_id,retry.operation_id))
            val left=read(n,api.pendingCleanup(c,a.scope_id))
            if(retry!=null) load(c,n,a.scope_id,a.source)
            s=s.copy(pending=left,notice=if(left.isEmpty()) "No pending local file cleanup." else "Changed files need manual review.")
        }
    }
    fun cancel(){ s=s.copy(change=null,erase=null,erasing=null) }
    fun preview(title:String,text:String,aliases:String="",person:HistoryObservation?=null,file:JournalEntry?=null,event:String?=null) {
        val a=s.access?.takeIf {it.enabled} ?: return
        if (s.busy || title.isBlank() || text.isBlank() || person!=null && person !in s.people ||
            file!=null && file !in s.files || (a.source=="journal_index")!=(file!=null)) return
        val v=NoteChange(UUID.randomUUID(),a.epoch,a.sequence,a.revision,UUID.randomUUID(),a.source,
            System.currentTimeMillis(),title,text,aliases.split(',').map {it.trim()}.filter {it.isNotEmpty()},
            if(event=="corrected" || event=="found") (s.page?.items.orEmpty()
                .filter{it.title.equals(title,true)}.flatMap{it.subject_ids}+listOfNotNull(person?.record_id)).distinct()
            else listOfNotNull(person?.record_id),listOfNotNull(file?.entry_id),file?.revision,object_event=event)
        s=s.copy(change=v)
    }
    fun save(value:NoteChange) {
        val a=s.access?.takeIf {it.enabled} ?: return
        if (s.busy || value!=s.change) return
        s=s.copy(change=null)
        request { c,n ->
            val result=read(n,api.privateSave(c,a.scope_id,value))
            require(result.record_id==value.record_id && result.title==value.title && result.text==value.text &&
                result.reviewed && result.source==a.source)
            load(c,n,a.scope_id,a.source)
            s=s.copy(notice="Reviewed note saved.")
        }
    }
}
