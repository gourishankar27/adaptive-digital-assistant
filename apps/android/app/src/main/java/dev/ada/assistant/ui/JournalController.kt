package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.time.LocalDate
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

data class JournalState(
    val access: SourceAccess? = null, val page: JournalPage? = null, val selected: JournalEntry? = null,
    val text: String = "", val day: String = LocalDate.now().toString(), val label: String = "typed",
    val search: JournalSearch = JournalSearch(), val export: Set<UUID> = emptySet(),
    val change: JournalChange? = null, val plan: JournalPlan? = null, val cleaning: JournalClean? = null,
    val interrupted: List<JournalInterrupted> = emptyList(),
    val uncertain: JournalChange? = null, val notice: String? = null, val busy: Boolean = false,
) { override fun toString() = "JournalState(redacted)" }

/** No saved-state, ordinary chat, keyboard drafts or automatic resubmission. */
class JournalController(private val api: AdaApi, private val scope: CoroutineScope, private val expired: () -> Unit) {
    private val mutable = MutableStateFlow(JournalState())
    val state = mutable.asStateFlow()
    private var server: ConnectionCredential? = null
    private var generation = 0L
    private var job: Job? = null
    private val current get() = state.value

    fun bind(c: ConnectionCredential?, available: Boolean) {
        clear()
        server = c?.takeIf { available }
    }
    fun clear() {
        generation++
        job?.cancel()
        mutable.value = JournalState()
    }
    private fun run(block: suspend (ConnectionCredential,Long) -> Unit) {
        val c = server ?: return
        if (current.busy) return
        val id = ++generation
        mutable.value = current.copy(busy = true, notice = null)
        job = scope.launch {
            try { block(c,id) }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) {
                if (generation == id) mutable.value = current.copy(plan = null, change = null,
                    notice = "Journal unavailable or changed. Check the saved result or reload before reviewing again.")
            } finally { if (generation == id) mutable.value = current.copy(busy = false) }
        }
    }
    private fun <T> result(id: Long, response: ApiResult<T>): T {
        if (id != generation) throw CancellationException()
        if (response is ApiResult.Success) return response.value
        if ((response as ApiResult.Failure).reason == ApiFailure.Unauthorized) {
            bind(null,false)
            expired()
        }
        error("Unconfirmed")
    }
    private suspend fun load(c:ConnectionCredential,id:Long,area:UUID,body:SourceConsent?=null) {
        val a = result(id,api.journalAccess(c,area,body))
        require(a.version == JOURNAL && a.scope_id == area && a.source == "journal" &&
            (c.dataEpoch == null || c.dataEpoch == a.epoch) && a.epoch >= 0 && a.revision >= 0 && a.sequence >= 0)
        require(body == null || (body.operation_id == a.last_operation && a.enabled == body.enabled &&
            a.revision == body.expected_revision + 1))
        mutable.value = JournalState(access = a,busy = true)
        if (a.enabled) page(c,id,a,JournalSearch())
    }
    fun fromBedtime(area:UUID,day:String,text:String) {
        if(text.isBlank() || text.length>1000)return
        clear()
        run { c,id ->
            load(c,id,area)
            if(current.access?.enabled==true)
                mutable.value=current.copy(text=text,day=day,label="typed",notice="Review your words before previewing the file.")
            else mutable.value=current.copy(notice="Journal is off. No draft saved.")
        }
    }
    fun open(area: UUID) {
        clear()
        run { c,id -> load(c,id,area) }
    }
    fun access(enabled:Boolean) {
        val a = current.access ?: return
        val body = SourceConsent(UUID.randomUUID(),a.epoch,a.sequence,a.revision,enabled)
        if (current.busy) return
        clear()
        run { c,id -> load(c,id,a.scope_id,body) }
    }
    private suspend fun page(c:ConnectionCredential,id:Long,a:SourceAccess,search:JournalSearch) {
        val response = result(id,api.journalSearch(c,a.scope_id,search))
        require(response.items.size <= 30 && response.items.map { it.entry_id }.distinct().size == response.items.size)
        mutable.value = current.copy(page = response, search = search)
    }
    fun search(search: JournalSearch) {
        val a = current.access?.takeIf { it.enabled } ?: return
        run { c,id -> page(c,id,a,search) }
    }
    fun select(entry: UUID) {
        val a = current.access?.takeIf { it.enabled } ?: return
        if (current.uncertain != null) return
        run { c,id ->
            val detail = result(id,api.journalEntry(c,a.scope_id,entry))
            require(detail.entry_id == entry && detail.revision.matches(Regex("[a-f0-9]{64}")))
            mutable.value = current.copy(text = requireNotNull(detail.text),day = detail.day,selected = detail,
                plan = null,change = null,cleaning = null,label = "edited")
        }
    }
    fun cancel() {
        val s = current
        if (s.busy) return
        mutable.value = JournalState(access=s.access,page=s.page,search=s.search,uncertain=s.uncertain)
    }
    fun edit(text:String, day:String=current.day, label:String=current.label) {
        if (current.busy || current.access?.enabled != true || current.uncertain != null) return
        mutable.value = current.copy(text=text.take(16000),day=day.take(10),label=label,plan=null,change=null,cleaning=null)
    }
    fun clean() {
        val a = current.access?.takeIf { it.enabled } ?: return
        val draft = JournalDraft(current.day,current.text)
        run { c,id ->
            val response = result(id,api.journalDraft(c,a.scope_id,draft))
            require(response.day == draft.day)
            mutable.value = current.copy(cleaning=response,plan=null,change=null)
        }
    }
    fun toggleExport(entry:UUID) {
        val s = current
        if (s.busy || s.access?.enabled != true) return
        val list = if (entry in s.export) s.export-entry else s.export+entry
        if (list.size <= 64) mutable.value = s.copy(export=list,plan=null,change=null)
    }
    fun preview(action:String, protect:Boolean=false) {
        val s = current
        val a = s.access?.takeIf { it.enabled } ?: return
        if (s.uncertain != null || s.busy) return
        val write = action in listOf("create","edit")
        val target = when (action) {
            "create" -> if (s.selected == null) UUID.randomUUID() else return
            "edit","delete" -> s.selected?.entry_id ?: return
            "export" -> if (s.export.isEmpty()) return else null
            else -> return
        }
        val body = JournalChange(UUID.randomUUID(),a.epoch,a.sequence,a.revision,action,target,
            s.selected?.revision?.takeIf { action != "export" },s.day.takeIf { write },s.text.takeIf { write },
            s.label,if (action == "export") s.export.toList() else emptyList(),protect)
        run { c,id ->
            val p = result(id,api.journalPreview(c,a.scope_id,body))
            require(p.operation_id == body.operation_id && p.preview_hash.matches(Regex("[a-f0-9]{64}")) &&
                p.destination.isNotBlank() && p.overwrite == (action in listOf("edit","delete")) &&
                (action != "export" || p.files.map { it.entry_id } == body.selection) &&
                (!write || p.content.endsWith(s.text)))
            mutable.value = current.copy(plan=p,change=body,cleaning=null)
        }
    }
    fun confirm(plan:JournalPlan,password:String?=null) {
        val s = current
        val a = s.access?.takeIf { it.enabled } ?: return
        val change = s.change ?: return
        if (plan != s.plan || plan.conflict || s.busy || s.uncertain != null ||
            change.`protected` != (password != null) || password != null && password.length !in 16..256) return
        val body = JournalCommit(change,plan.issued_at,plan.preview_hash,passphrase=password)
        mutable.value = s.copy(uncertain=change.copy(text=null),plan=null,change=null)
        run { c,id ->
            val response = result(id,api.journalConfirm(c,a.scope_id,body))
            acknowledge(c,id,a,change,response)
        }
    }
    fun pending() {
        val a=current.access?.takeIf { it.enabled } ?: return
        run { c,id ->
            val repairs=result(id,api.journalPending(c,a.scope_id))
            require(repairs.size<=20)
            mutable.value=current.copy(interrupted=repairs,notice=if(repairs.isEmpty()) "No pending file operations." else null)
        }
    }
    fun recover(plan: JournalInterrupted) {
        val a=current.access?.takeIf { it.enabled } ?: return
        if (current.busy || plan.blocked || plan !in current.interrupted) return
        mutable.value=current.copy(interrupted=emptyList())
        run { c,id ->
            val receipt=result(id,api.journalRecover(c,a.scope_id,JournalRepair(plan.operation_id,plan.issued_at,plan.preview_hash)))
            require(receipt.operation_id==plan.operation_id && receipt.action==plan.action && receipt.state in setOf("completed","cancelled"))
            load(c,id,a.scope_id)
            mutable.value=current.copy(notice="File operation · ${receipt.state}")
        }
    }
    fun check() {
        val a = current.access ?: return
        val v = current.uncertain ?: return
        run { c,id -> acknowledge(c,id,a,v,result(id,api.journalReceipt(c,a.scope_id,v.operation_id))) }
    }
    private suspend fun acknowledge(c:ConnectionCredential,id:Long,a:SourceAccess,v:JournalChange,receipt:JournalReceipt) {
        require(receipt.operation_id==v.operation_id && receipt.action==v.action && receipt.entry_id==v.entry_id &&
            receipt.state=="completed" && (v.action=="delete" || receipt.revision?.matches(Regex("[a-f0-9]{64}"))==true))
        mutable.value = JournalState(busy=true)
        load(c,id,a.scope_id)
        mutable.value = current.copy(notice="Confirmed · ${receipt.action} · ${receipt.filename}")
    }
}
