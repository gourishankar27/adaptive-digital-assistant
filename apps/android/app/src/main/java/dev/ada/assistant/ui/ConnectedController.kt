package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

data class ConnectedState(
    val busy:Boolean=false,val accounts:List<ConnectedAccount> = emptyList(),val grant:ConnectedGrant?=null,
    val card:PrivateCard?=null,val notice:String?=null
){override fun toString()="ConnectedState(redacted)"}

class ConnectedController(api:AdaApi,private val tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<ConnectedState>(api,tasks,expired,{ConnectedState()}) {
    private var cancelRemote:(()->Unit)?=null
    override fun clear(){
        val cancel=cancelRemote
        cancelRemote=null
        super.clear()
        cancel?.invoke()
    }
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=ConnectedState(notice="Result unavailable. Coverage is unknown. Reopen to check access.")}
    fun open(id:UUID){
        clear()
        request{c,n->load(c,n,id)}
    }
    private suspend fun load(c:ConnectionCredential,n:Long,id:UUID,b:ConnectedChoice?=null){
        val accounts=read(n,api.accounts(c,id))
        val a=read(n,api.calendarGrant(c,id,b))
        require(a.version==CONNECTED && a.scope_id==id && a.epoch==c.dataEpoch && a.source=="calendar" &&
            a.days in 1..31 && a.revision>=0 && a.sequence>=0 &&
            (!a.enabled || accounts.any{it.account_id==a.account_id && it.purpose==a.source && it.label==a.label}))
        if(b!=null)require(a.last_operation==b.operation_id && a.enabled==b.enabled && a.revision==b.expected_revision+1)
        s=ConnectedState(busy=true,accounts=accounts,grant=a)
    }
    fun consent(account:UUID,on:Boolean,voice:Boolean,days:Int=7){
        val a=s.grant ?: return
        if(s.busy || days !in 1..31 || on && s.accounts.none{it.purpose=="calendar" && it.account_id==account})return
        val body=ConnectedChoice(UUID.randomUUID(),a.epoch,a.sequence,a.revision,on,account,
            days,voice && on,System.currentTimeMillis()+30*OBS_DAY)
        clear()
        request{c,n->load(c,n,a.scope_id,body)}
    }
    fun readDay(day:String,zone:String,days:Int,filter:String,voice:Boolean){
        val a=s.grant ?: return
        if(s.busy || s.card!=null || !a.enabled || a.expires_at<=System.currentTimeMillis() ||
            days !in 1..a.days || voice && !a.voice || filter.length>96)return
        if(runCatching{LocalDate.parse(day);ZoneId.of(zone)}.isFailure){
            s=s.copy(notice="Use a date such as 2026-06-30 and an IANA time zone.");return
        }
        val b=CalendarRead(UUID.randomUUID(),a.epoch,a.revision,a.account_id ?:return,if(voice)"voice" else "typed",
            day,zone,days,filter.trim().ifBlank { null })
        request{c,n->
            watch(c,a.scope_id,b.operation_id)
            accept(a,b.operation_id,read(n,api.calendarRead(c,a.scope_id,b)))
        }
    }
    private fun watch(c:ConnectionCredential,id:UUID,op:UUID){
        cancelRemote={tasks.launch{runCatching{api.dismissCard(c,id,op)}}}
    }
    private fun accept(a:ConnectedGrant,op:UUID,r:PrivateCard){
        require(r.scope_id==a.scope_id && r.account_id==a.account_id && r.operation_id==op &&
            r.expires_at>System.currentTimeMillis() && r.expires_at-r.observed_at in 1L..120000L &&
            r.state in setOf("approval","read","partial","denied") &&
            (r.challenge!=null)==(r.state=="approval") && r.lines.size<=20 && r.lines.all{it.length<=1024})
        if(r.challenge==null)cancelRemote=null
        s=s.copy(card=r,notice=null)
    }
    fun answer(card:PrivateCard,allow:Boolean,safe:()->Boolean){
        val a=s.grant ?: return
        val prompt=card.challenge ?: return
        if(s.busy || card!==s.card || !safe() || System.currentTimeMillis()>=card.expires_at)return
        request {c,n->
            require(safe())
            val decision=ProviderChoice(prompt.challenge_id,if(allow)"allow_once" else "deny_once",true,true)
            val out=read(n,api.providerAnswer(c,a.scope_id,card.operation_id,decision))
            require(safe())
            accept(a,card.operation_id,out)
        }
    }
}
