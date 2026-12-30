package dev.ada.assistant.ui

import androidx.compose.runtime.*
import dev.ada.assistant.data.*
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.serialization.json.*

/** RAM only. One authenticated session owns all transient input and callbacks. */
internal class ConversationLibrary(
    private val vm:ChatViewModel, private val scope:CoroutineScope, private val api:AdaApi,
    private var connection:ConnectionCredential, private val owner:SessionIdentity
) {
    private var job:Job?=null
    private var generation=0
    private var confirming=false
    var verified by mutableStateOf(true)
    fun resume(next:ConnectionCredential,identity:SessionIdentity):Boolean {
        if(owner!=identity || connection.dataEpoch!=next.dataEpoch) return false
        connection=next
        verified=true
        return true
    }
    var page by mutableStateOf<LibraryResult?>(null)
    var review by mutableStateOf<LibraryResult?>(null)
    var direct by mutableStateOf(false)
        private set
    private var targetSpace:String? = null
    private var targetDocument:String? = null
    var busy by mutableStateOf(false)
    var status by mutableStateOf("")
    var query by mutableStateOf("")
    var start by mutableStateOf("")
    var through by mutableStateOf("")
    var folder by mutableStateOf<String?>(null)
    val group get()=page?.groups?.find { it.id==folder }
    var groupName by mutableStateOf("")
    var share by mutableStateOf(false)
    var filter by mutableStateOf(JsonObject(emptyMap()))
    var offset by mutableIntStateOf(0)
    var all by mutableStateOf(false)
    var chosen by mutableStateOf(setOf<String>())
    var keep by mutableStateOf(setOf<String>())
    var affected by mutableStateOf(setOf<String>())
    var retained by mutableStateOf<List<RetainedMemory>?>(null)
    var forget by mutableStateOf<String?>(null)
    fun loadKept()=run {
        val result=api.retained(connection)
        currentCoroutineContext().ensureActive()
        retained=when(result){
            is ApiResult.Success->result.value
            is ApiResult.Failure->failure(result)
        }
    }
    val count get()=if(all) (page?.total ?: 0)-chosen.size else chosen.size
    var mode by mutableStateOf("")
    var active by mutableStateOf<String?>(null)
    var revision by mutableIntStateOf(0)
    var history by mutableStateOf(emptyList<ChatPair>())
    var partial by mutableStateOf("")
    var input by mutableStateOf("")
    private var uncertain:Pair<String,String>?=null
    private fun operation()=UUID.randomUUID().toString()
    private fun JsonObjectBuilder.id()=put("operation_id",operation())
    private class VisibleFailure(val description:String):Exception()
    private fun failure(error: ApiResult.Failure):Nothing = throw VisibleFailure(when(error.code) {
        "private_content_deleted" -> deleted
        "recovery_record_unavailable" -> recovery
        "owner_operation_in_progress" -> "Another request is running. Wait for it to finish, then update the preview."
        "linked_content_remains", "unresolved_dependencies" -> "Other saved items still depend on this selection. Review them first."
        "deletion_disabled" -> "The server has disabled deletion."
        "review_changed", "review_expired" -> "This review is out of date. Update the preview before deleting."
        "select_1_to_500" -> "This space has too many items. Remove a smaller selection first."
        else -> when(error.reason) {
        ApiFailure.TooLarge -> "The conversation is full. Start another to continue."
        ApiFailure.Conflict -> "Something changed. Refresh and review the details again."
        ApiFailure.Unauthorized -> "Sign in again to continue."
        ApiFailure.NotFound -> "No longer available. Refresh the chat library."
        else -> "Request interrupted. Check the result before retrying."
        }
    })
    private suspend fun call(route:LibraryAction,body:JsonObject):LibraryResult {
        val result=api.library(connection,route,body)
        currentCoroutineContext().ensureActive()
        return when(result) {
            is ApiResult.Success -> result.value
            is ApiResult.Failure -> failure(result)
        }
    }
    private fun run(block:suspend ()->Unit) {
        if(busy) return
        busy=true
        status=""
        val ticket=generation
        job=scope.launch {
            try { block() }
            catch(e:CancellationException){throw e}
            catch(e:VisibleFailure){if(ticket==generation) status=e.description}
            catch(_:Exception){ if(ticket==generation) status="Could not verify the result. Refresh before continuing." }
            finally { if(ticket==generation) busy=false }
        }
    }
    private val deleted="This conversation or reply was deleted. Refresh your library."
    private val recovery="The backup record needs verification. Reconnect to check the deletion before trying again."
    fun clear() {
        generation++
        job?.cancel()
        busy=false
        input=""; partial=""; mode=""; active=null; revision=0; history=emptyList(); uncertain=null
        status=""; review=null
    }
    fun end() { clear(); search(offset) }
    fun removed(ids:List<String>) {
        if(!confirming && (active in ids || (mode.isEmpty() && (busy || review!=null || retained!=null)))) {
            clear()
            reset()
            status="Conversations changed on another device. Search again to refresh."
        }
        chosen=chosen-ids.toSet()
        page=page?.let { p ->
            val visible=p.items.filterNot { it.id in ids }
            p.copy(items=visible,total=(p.total-(p.items.size-visible.size)).coerceAtLeast(0))
        }
    }
    fun reset() { all=false; chosen=emptySet(); keep=emptySet(); affected=emptySet(); review=null; forget=null;retained=null }
    fun select(id:String) { chosen=if(id in chosen) chosen-id else chosen+id }
    private suspend fun load(index:Int) {
        val data=call(LibraryAction.search,JsonObject(filter+("offset" to JsonPrimitive(index))))
        check(data.protocol==1)
        page=data
        offset=index
        groupName=group?.name.orEmpty()
        share=group?.shared==true
    }
    fun search(index:Int?=null)=run {
        if(index==null) {
            val zone=ZoneId.systemDefault()
            filter=try { buildJsonObject {
                folder?.let { put("group_id",it) }
                if(query.isNotBlank()) put("query",query.trim())
                if(start.isNotBlank()) put("after",LocalDate.parse(start).atStartOfDay(zone).toInstant().toEpochMilli())
                if(through.isNotBlank()) put("before",LocalDate.parse(through).plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli())
            } } catch(_:java.time.DateTimeException) {status="Use YYYY-MM-DD for dates.";return@run}
            reset()
        }
        load(index ?: 0)
    }
    fun saveGroup(edit:Boolean,remove:Boolean=false)=run {
        val old=if(edit) group ?: return@run else null
        val name=if(remove) old!!.name else groupName.trim()
        if(name.isBlank()){status="Enter a group name.";return@run}
        val result=call(LibraryAction.groups,buildJsonObject {
            id();put("name",name);put("shared",share);put("remove",remove)
            old?.let { put("id",it.id);put("revision",it.revision) }
        })
        folder=result.id.takeUnless { remove }
        filter=buildJsonObject {folder?.let {put("group_id",it)}}
        query="";start="";through=""
        reset();load(0)
    }
    fun move(item:FiledChat,folderId:String?)=run {
        call(LibraryAction.move,buildJsonObject {id();put("id",item.id);put("revision",item.revision);folderId?.let {put("group_id",it)}})
        reset();load(0)
    }
    private suspend fun enter(key:String,kind:String) {
        if(kind=="normal"){
            vm.openConversation(UUID.fromString(key))
            vm.closeLibrary()
            return
        }
        check(kind=="private")
        val data=call(LibraryAction.open,buildJsonObject {put("id",key)})
        check(data.id==key)
        mode="Private";active=key;revision=data.revision;history=data.history
    }
    fun open(item:FiledChat)=run {enter(item.id,item.mode)}
    fun create(kind:String,existing:FiledChat?=null)=run {
        if(kind=="incognito"){mode="Incognito";return@run}
        val result=call(LibraryAction.new,buildJsonObject {
            id();put("mode",kind)
            if(existing!=null) put("scope_id",existing.scope_id)
            else group?.let {put("group_id",it.id);put("group_revision",it.revision)}
        })
        enter(checkNotNull(result.id),kind)
    }
    fun send()=run {
        val text=input.trim()
        if(text.isEmpty()) return@run
        val chat=active
        val ticket=uncertain?.takeIf { it.first==text }?.second ?: operation()
        val body=buildJsonObject {
            put("request_id",ticket);put("content",text)
            if(chat==null) {
                put("stream",true);put("history",adaJson.encodeToJsonElement(history))
            } else {put("id",chat);put("revision",revision)}
        }
        partial=""
        val answer=if(chat!=null) {
            uncertain=text to ticket
            val data=call(LibraryAction.privateTurn,body)
            revision=data.revision
            checkNotNull(data.answer)
        } else {
            var completed:String?=null
            api.temporary(connection,owner.owner,body).collect { result ->
                currentCoroutineContext().ensureActive()
                when(result) {
                    is ApiResult.Failure -> failure(result)
                    is ApiResult.Success -> {
                        partial+=result.value.delta.orEmpty()
                        completed=result.value.answer
                    }
                }
            }
            checkNotNull(completed)
        }
        history=history+ChatPair(text,answer)
        input="";partial="";uncertain=null
    }
    var dirty by mutableStateOf(false)
    fun reviewOne(chat:UUID?,space:UUID?,document:UUID?) {
        require(listOfNotNull(chat,space,document).size==1)
        direct=true
        targetSpace=space?.toString()
        targetDocument=document?.toString()
        if(chat!=null) chosen=setOf(chat.toString())
        preview()
    }
    fun cancelReview() { if (direct) vm.closeLibrary() else reset() }
    fun preview()=run {
        if(direct && page==null) load(0)
        if(targetSpace==null && targetDocument==null && forget==null && count !in 1..500){status="Select 1 to 500 conversations.";return@run}
        val data=call(LibraryAction.preview,buildJsonObject {
            id()
            if(vm.state.value.capabilities?.tool_history_removal==true) put("include_tool_history",true)
            val frozen=review
            if(targetSpace!=null)put("space_id",targetSpace)
            else if(targetDocument!=null)put("document_id",targetDocument)
            else if(forget!=null)put("forget",adaJson.encodeToJsonElement(listOf(forget!!)))
            else if(frozen!=null)put("ids",adaJson.encodeToJsonElement(frozen.ids))
            else if(all){put("filters",filter);put("exclude",adaJson.encodeToJsonElement(chosen))}
            else put("ids",adaJson.encodeToJsonElement(chosen))
            put("keep",adaJson.encodeToJsonElement(keep));put("affected",adaJson.encodeToJsonElement(affected))
        })
        check(data.token!=null && data.operation_id!=null)
        if(targetSpace!=null) check(data.space?.id==targetSpace)
        if(targetDocument!=null) check(data.document_versions.map { it.source_id }.toSet()==setOf(targetDocument))
        if(direct && targetSpace==null && targetDocument==null) check(data.ids.toSet()==chosen)
        review=data
        dirty=false
    }
    fun confirm()=run {
        val info=review ?: return@run
        if(dirty || info.blockers.isNotEmpty() || page?.capabilities?.confirm!=true)return@run
        dirty=true
        val result=api.library(connection,LibraryAction.confirm,buildJsonObject {
            put("operation_id",info.operation_id);put("token",info.token)
        })
        currentCoroutineContext().ensureActive()
        val data=when(result) {
            is ApiResult.Success -> result.value
            is ApiResult.Failure -> {
                if(result.reason !in setOf(ApiFailure.Timeout,ApiFailure.Unreachable)) failure(result)
                call(LibraryAction.status,buildJsonObject {put("operation_id",info.operation_id)})
            }
        }
        check(data.operation_id==info.operation_id && data.ids==info.ids)
        check(data.spaces.toSet()==setOfNotNull(info.space?.id))
        check(data.documents.toSet()==info.document_versions.map { it.source_id }.toSet())
        confirming=true
        try { vm.syncChatRemovals(connection,owner) } finally { confirming=false }
        reset()
        vm.refreshConversations()
        if(direct) {vm.closeLibrary();return@run}
        load(0)
        status="Removed on the server. Other devices must reconnect."
    }
}
