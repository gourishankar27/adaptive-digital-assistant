@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val STATION="ada-station-v1"
val stationActions=listOf("find","search","summary","view","workspace","calculator","measure")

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
    val lines:List<String> = emptyList(),val partial:Boolean=false){
    fun valid(b:StationRequest,g:StationGrant,now:Long)=operation_id==b.operation_id && scope_id==g.scope_id &&
        b.grant_id==g.grant_id && b.expected_epoch==g.epoch && now<expires_at && expires_at<=g.expires_at &&
        state in listOf("requested","approved","executing","completed","declined","failed","unknown","preview") &&
        lines.size<=12 && lines.all{it.length<=400 && it.none{v->v.isISOControl()}} && (state=="completed" || lines.isEmpty())
    override fun toString()="StationResult(redacted)"
}
@Serializable data class StopStation(val operation_id:UUID,val grant_id:UUID)
