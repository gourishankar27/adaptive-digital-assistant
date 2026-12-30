package dev.ada.assistant.data

import kotlinx.serialization.Serializable

const val CHAT_LIBRARY = "ada-conversations-v1"
enum class LibraryAction { search, groups, new, move, open, privateTurn, preview, confirm, status, changes, ack }
@Serializable data class ChatFolder(val id:String, val name:String, val shared:Boolean, val revision:Int, val scope_id:String?)
@Serializable data class FiledChat(val id:String, val title:String, val space:String, val scope_id:String,
    val group_id:String?, val activity:Long, val mode:String, val revision:Int)
@Serializable data class ChatPair(val user:String, val assistant:String) {
    override fun toString() = "ChatPair(redacted)"
}
@Serializable data class ChatFeatures(val confirm:Boolean, @kotlinx.serialization.SerialName("private") val privateMode:Boolean, val incognito:Boolean)
@Serializable data class RetainedMemory(val id:String,val value:String,val at:Long,val label:String)
@Serializable data class ChatQuote(val quote:String, val speaker:String, val at:Long, val whole:Boolean, val overlap:Boolean)
@Serializable data class SavedFact(val id:String, val value:String, val keep:Boolean,val quotes:List<ChatQuote>)
@Serializable data class AffectedTurn(val id:String, val title:String, val at:Long)
@Serializable data class SelectedChat(val id:String,val title:String,val mode:String)
@Serializable data class DetachedWork(val id:String,val description:String,val reminder:Boolean)
@Serializable data class Removal(val ids:List<String>, val requests:List<String>, val sequence:Long,
    val spaces:List<String> = emptyList(), val documents:List<String> = emptyList())
@Serializable data class ReviewedSpace(val id:String, val name:String, val kind:String)
@Serializable data class ReviewedFile(val source_id:String, val filename:String, val version:Int)
@Serializable data class LibraryResult(
    val space:ReviewedSpace? = null, val document_versions:List<ReviewedFile> = emptyList(),
    val spaces:List<String> = emptyList(), val documents:List<String> = emptyList(),
    val protocol:Int?=null, val provider:String="", val groups:List<ChatFolder> = emptyList(), val items:List<FiledChat> = emptyList(),
    val cursor:Int?=null,val total:Int=0,val capabilities:ChatFeatures?=null,
    val id:String?=null,val revision:Int=0,val history:List<ChatPair> = emptyList(),
    val answer:String?=null, val delta:String?=null, val token:String?=null, val operation_id:String?=null,
    val ids:List<String> = emptyList(),val memories:List<SavedFact> = emptyList(),val affected:List<AffectedTurn> = emptyList(),
    val blockers:List<String> = emptyList(),val renamed_spaces:Int=0,val changes:List<Removal> = emptyList(),val owner:String?=null,
    val sequence:Long?=null, val counts:Map<String,Int> = emptyMap(),
    val private_turns:Int=0,val conversations:List<SelectedChat> = emptyList(),val work:List<DetachedWork> = emptyList()
) {
    override fun toString() = "LibraryResult(redacted)"
}
