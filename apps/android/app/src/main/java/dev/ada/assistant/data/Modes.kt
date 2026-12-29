@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val OUTREACH="ada-outreach-v1"
val knownModes=listOf("home","work","public","auto")

@Serializable data class ModeChoice(
    val scope_id:UUID,val selected:String,val effective:String,val reason:String,val epoch:Long,
    val revision:Long,val enabled:Boolean,val paused:Boolean,val speech:Boolean,val notices:Boolean,
    val zone:String,val quiet_start:Int,val quiet_end:Int,val cause:String?=null,val speech_allowed:Boolean,
    val expires_at:Long
) {
    override fun toString()="ModeChoice(redacted)"
    fun valid(area:UUID,was:ModeChoice?)=scope_id==area && selected in knownModes &&
        effective in knownModes && effective!="auto" && (selected=="auto" || effective==selected) &&
        revision>=0 && (was==null || (was.epoch==epoch && revision>=was.revision))
    fun change(selected:String=this.selected,enabled:Boolean=this.enabled,paused:Boolean=this.paused,
               speech:Boolean=this.speech,notices:Boolean=this.notices,zone:String=this.zone,
               start:Int=quiet_start,end:Int=quiet_end)=
        ModeEdit(UUID.randomUUID(),epoch,revision,selected,enabled,paused,speech,notices,zone,start,end)
}

@Serializable data class ModeEdit(
    val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,val selected:String,
    val enabled:Boolean,val paused:Boolean,val speech:Boolean,val notices:Boolean,val zone:String,
    val quiet_start:Int,val quiet_end:Int
){override fun toString()="ModeEdit(redacted)"}

@Serializable data class PresenceCheck(val expected_epoch:Long,val expected_revision:Long,
    val foreground:Boolean,val unlocked:Boolean,val safe_route:Boolean,val private_space:Boolean,
    val guests:Boolean,val shared:Boolean,val call:Boolean,val focus:Boolean)
