@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val STATION="ada-station-v1"
val stationActions=listOf("find","search","summary","view","workspace","calculator","measure","project","project_public")

@Serializable data class StationGrant(val scope_id:UUID,val epoch:Long,val grant_id:UUID?=null,
    val actions:List<String>,val private_display:Boolean,val expires_at:Long,val online:Boolean){
    fun input(action:String,value:String,now:Long):StationRequest?{
        if(grant_id==null || !online || now>=expires_at || action !in actions || action !in stationActions)return null
        val path=value.takeIf{action in listOf("summary","view","measure")}
        val query=value.takeIf{action in listOf("find","search")}
        if(path==null && query==null && value.isNotBlank())return null
        if((path!=null || query!=null) && value.isBlank())return null
        return StationRequest(UUID.randomUUID(),epoch,grant_id,action,path,query)
    }
    override fun toString()="StationGrant(redacted)"
}

@Serializable data class StationRequest(val operation_id:UUID,val expected_epoch:Long,val grant_id:UUID,
    val action:String,val path:String?=null,val query:String?=null){
    override fun toString()="StationRequest(redacted)"
}
@Serializable data class StationResult(val operation_id:UUID,val scope_id:UUID,val state:String,val expires_at:Long,
    val lines:List<String> = emptyList(),val partial:Boolean=false,val preview:StationPreview?=null){
    fun valid(b:StationRequest,g:StationGrant,now:Long)=operation_id==b.operation_id && scope_id==g.scope_id &&
        b.grant_id==g.grant_id && b.expected_epoch==g.epoch && now<expires_at && expires_at<=g.expires_at &&
        state in listOf("requested","approved","executing","completed","declined","failed","unknown","preview") &&
        (if(state=="preview")preview?.matches(b,now)==true else preview==null) &&
        lines.size<=12 && lines.all{it.length<=400 && it.none{v->v.isISOControl()}} && (state=="completed" || lines.isEmpty())
    override fun toString()="StationResult(redacted)"
}
@Serializable data class StopStation(val operation_id:UUID,val grant_id:UUID)

@Serializable data class StationPreview(val operation_id:UUID,val preview_id:UUID,val action:String,val target:String,
    val version:String,val effects:String,val expires_at:Long){
    fun matches(b:StationRequest,now:Long)=operation_id==b.operation_id && b.action==action &&
        action in listOf("workspace","calculator","view") && (b.path==null || target==b.path) &&
        now<expires_at && version.matches(Regex("[a-f0-9]{64}")) && effects.length in 1..512 && target.length in 1..220
    fun decision(b:StationRequest,approve:Boolean)=StationDecision(operation_id,b.grant_id,preview_id,
        if(approve)"approve" else "decline","tap",true,true)
    override fun toString()="StationPreview(redacted)"
}
@Serializable data class StationDecision(val operation_id:UUID,val grant_id:UUID,val preview_id:UUID,val decision:String,
    val method:String,val foreground:Boolean,val unlocked:Boolean)

fun StationResult.projectSample(b:StationRequest,g:StationGrant,a:SourceAccess,now:Long):NoteChange?{
    if(!valid(b,g,now) || state!="completed" || !partial || lines.size<2 || b.action !in listOf("project","project_public") ||
        !a.enabled || a.source!="projects" || a.version!=PRIVATE_HISTORY || a.scope_id!=scope_id || a.epoch!=g.epoch)return null
    val alias=lines[0]
    val sample=lines[1]
    if(!alias.matches(Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,31}")) ||
        !sample.matches(Regex("""[0-9-]{10} UTC / 7 days / Local( \+ GitHub)? / [0-9]{1,3} commits / [0-9]{1,2} pulls / [0-9]{1,2} pushes / partial""")) ||
        b.action=="project" && "GitHub" in sample)return null
    val day=runCatching{java.time.LocalDate.parse(sample.take(10))}.getOrNull()?:return null
    val digest=java.security.MessageDigest.getInstance("SHA-256").digest("ada-project-v1/$scope_id/${alias.lowercase()}/$day".toByteArray())
    val bytes=java.nio.ByteBuffer.wrap(digest)
    return NoteChange(UUID.randomUUID(),a.epoch,a.sequence,a.revision,UUID(bytes.long,bytes.long),"projects",
        day.atStartOfDay(java.time.ZoneOffset.UTC).toInstant().toEpochMilli(),alias,sample)
}
