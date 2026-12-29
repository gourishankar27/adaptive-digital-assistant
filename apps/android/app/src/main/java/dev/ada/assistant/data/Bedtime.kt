@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val BEDTIME="ada-bedtime-v1"
@Serializable data class BedtimeInput(val expected_epoch:Long,val day:String,val timezone:String,val report:String?,
    val goal_id:UUID?,val use_sleep:Boolean,val wind_down:Boolean,val style:String){
    override fun toString()="BedtimeInput(redacted)"
}
@Serializable data class BedtimeReply(val scope_id:UUID,val day:String,val line:String,val observation:String?=null,
    val missing:List<String>,val wind_down:String?=null,val closing:String){
    override fun toString()="BedtimeReply(redacted)"
}
