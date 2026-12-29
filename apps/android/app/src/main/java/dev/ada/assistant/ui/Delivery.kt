package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID

internal const val NOTICE_TEXT="Open ADA when convenient."
internal const val NEUTRAL="Is now a good time?"

/** Nothing returned by the server is ever rendered as system text or speech. */
internal suspend fun tryDelivery(
    m:ModeChoice,channel:String,eligible:suspend ()->Boolean,now:()->Long,
    claim:suspend (DispatchCheck)->DispatchResult,dispatch:suspend (DispatchPermit)->DispatchResult
):Long? {
    val allowed=when(channel){
        "notice"->m.notices
        "speech"->m.speech && m.speech_allowed && m.effective=="home"
        else->false
    }
    if(!allowed || !m.enabled || m.paused || !eligible())return null
    val op=UUID.randomUUID()
    val first=now()
    val grant=claim(DispatchCheck(op,m.epoch,m.revision,channel))
    val item=grant.item_id?:return null
    val lease=grant.lease_id?:return null
    if(grant.state!="claimed" || !eligible() || now() !in first until grant.expires_at)return null
    val last=dispatch(DispatchPermit(op,m.epoch,m.revision,channel,item,lease))
    if(last.state!="authorized" || last.item_id!=item || last.lease_id!=lease || !eligible())return null
    val end=now()
    if(end !in first until minOf(grant.expires_at,last.expires_at,first+5000))return null
    return (last.expires_at-end).coerceAtMost(86400000)
}

internal fun <T> ApiResult<T>.checked():T=(this as? ApiResult.Success)?.value?:error("Outreach unavailable")

internal suspend fun deliverChecked(api:AdaApi,c:ConnectionCredential,m:ModeChoice,channel:String,
                                   eligible:suspend ()->Boolean)=tryDelivery(m,channel,eligible,System::currentTimeMillis,
    {api.claimDelivery(c,m.scope_id,it).checked()},{api.authorizeDelivery(c,m.scope_id,it).checked()})
