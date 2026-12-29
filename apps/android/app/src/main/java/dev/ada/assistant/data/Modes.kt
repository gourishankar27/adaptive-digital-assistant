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
    val expires_at:Long,val promise_offer:Boolean=false,val place_inbox:Boolean=false,val focus_until:Long=0,val focus_due:Boolean=false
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

@Serializable data class FocusWindow(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,val minutes:Int,val allow_due:Boolean)
@Serializable data class ModeEdit(
    val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,val selected:String,
    val enabled:Boolean,val paused:Boolean,val speech:Boolean,val notices:Boolean,val zone:String,
    val quiet_start:Int,val quiet_end:Int
){override fun toString()="ModeEdit(redacted)"}

@Serializable data class PresenceCheck(val expected_epoch:Long,val expected_revision:Long,
    val foreground:Boolean,val unlocked:Boolean,val safe_route:Boolean,val private_space:Boolean,
    val guests:Boolean,val shared:Boolean,val call:Boolean,val focus:Boolean)

val topics=listOf("reminder","work","goal","promise","bedtime","people","quiz","music","place","recap","future")
@Serializable data class QuietCard(val id:UUID,val topic:String,val reason:String,val state:String,val priority:Int,val expires_at:Long){
    override fun toString()="QuietCard(redacted)"
}
@Serializable data class QuietInbox(val scope_id:UUID,val epoch:Long,val revision:Long,val items:List<QuietCard>,val holds:Map<String,Long>){
    fun valid(m:ModeChoice)=scope_id==m.scope_id && epoch==m.epoch && revision==m.revision &&
        items.size<=100 && items.all { it.topic in topics && it.reason in listOf("changed","requested_time") &&
            it.state in listOf("waiting","delivered") } && holds.keys.all { it in topics }
    override fun toString()="QuietInbox(redacted)"
}
@Serializable data class TopicEdit(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,
    val topic:String,val action:String)
@Serializable data class DispatchCheck(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,val channel:String)
@Serializable data class DispatchPermit(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,val channel:String,val item_id:UUID,val lease_id:UUID)
@Serializable data class DispatchResult(val state:String,val lease_id:UUID?=null,val item_id:UUID?=null,val expires_at:Long)
