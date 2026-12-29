package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

data class ConnectedState(
    val busy:Boolean=false,val accounts:List<ConnectedAccount> = emptyList(),val grant:ConnectedGrant?=null,
    val change:ConnectedGrant?=null,val edit:CalendarReview?=null,val hold:CalendarHold?=null,
    val creation:ConnectedGrant?=null,val preview:EventPreview?=null,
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
    override fun failed(){s=ConnectedState(notice=if(s.creation!=null || s.change!=null)"Change unconfirmed. Check Calendar before starting another request." else "Result unavailable. Coverage is unknown. Reopen to check access.")}
    fun open(id:UUID,mail:Boolean=false){
        clear()
        request{c,n->load(c,n,id,mail=mail)}
    }
    private suspend fun load(c:ConnectionCredential,n:Long,id:UUID,b:ConnectedChoice?=null,mail:Boolean=false){
        val accounts=read(n,api.accounts(c,id))
        val a=read(n,if(mail)api.mailGrant(c,id,b) else api.calendarGrant(c,id,b))
        require(a.version==CONNECTED && a.scope_id==id && a.epoch==c.dataEpoch && a.source==(if(mail)"gmail" else "calendar") &&
            a.days in 1..31 && a.revision>=0 && a.sequence>=0 &&
            (!a.enabled || accounts.any{it.account_id==a.account_id && it.purpose==a.source && it.label==a.label}))
        if(b!=null)require(a.last_operation==b.operation_id && a.enabled==b.enabled && a.revision==b.expected_revision+1)
        s=ConnectedState(busy=true,accounts=accounts,grant=a)
    }
    fun consent(account:UUID,on:Boolean,voice:Boolean,days:Int=7){
        val a=s.grant ?: return
        if(s.busy || days !in 1..31 || on && s.accounts.none{it.purpose==a.source && it.account_id==account})return
        val body=ConnectedChoice(UUID.randomUUID(),a.epoch,a.sequence,a.revision,on,account,
            days,voice && on,System.currentTimeMillis()+30*OBS_DAY)
        clear()
        request{c,n->load(c,n,a.scope_id,body,a.source=="gmail")}
    }
    fun changes(choice:ConnectedChoice?=null,deletion:Boolean=false){
        val a=s.grant ?: return
        if(s.busy || s.card!=null)return
        request{c,n->
            val g=read(n,if(deletion)api.deleteAccess(c,a.scope_id,choice) else api.changeAccess(c,a.scope_id,choice))
            require(g.version==CONNECTED && g.scope_id==a.scope_id && g.epoch==a.epoch && g.source==(if(deletion)"calendar_delete" else "calendar_change") &&
                (!g.enabled || !g.voice && s.accounts.any{it.account_id==g.account_id && it.purpose=="calendar_change" && it.label==g.label}) &&
                (choice==null || g.last_operation==choice.operation_id && g.enabled==choice.enabled))
            val hold=read(n,api.calendarHold(c,a.scope_id))
            require(if(hold.state=="clear")hold.operation_id==null else hold.state=="check_calendar" && hold.operation_id!=null)
            s=s.copy(change=g,edit=null,hold=hold)
        }
    }
    fun reconcile(safe:()->Boolean){
        val a=s.change?:return
        val op=s.hold?.operation_id?:return
        if(s.busy || !safe())return
        request{c,n->
            require(safe())
            val hold=read(n,api.calendarChecked(c,a.scope_id,CalendarChecked(op)))
            require(hold.state=="clear" && hold.operation_id==null)
            s=s.copy(hold=hold,notice="Check recorded. No automatic retry.")
        }
    }
    fun previewChange(title:String,start:String,zone:String,minutes:Int,newStart:String?,action:String="move"){
        val a=s.change?:return
        if((a.source=="calendar_delete")!=(action=="delete") || !a.enabled || s.busy || s.hold?.state!="clear" || s.edit!=null || minutes !in 1..720)return
        val b=CalendarEdit(UUID.randomUUID(),a.epoch,a.revision,a.account_id?:return,title,start,zone,minutes,action,newStart)
        request{c,n->
            watch(c,a.scope_id,b.operation_id)
            val v=read(n,api.changePreview(c,a.scope_id,b))
            require(v.matches(b,a.scope_id,System.currentTimeMillis()) && v.label==a.label)
            s=s.copy(edit=v)
        }
    }
    fun confirmChange(v:CalendarReview,safe:()->Boolean){
        val a=s.change?:return
        if(!a.enabled || s.busy || v!==s.edit || !safe())return
        val decision=v.tap(safe(),System.currentTimeMillis())?:return
        request{c,n->
            require(safe() && v.expires_at>System.currentTimeMillis())
            val r=read(n,api.changeConfirm(c,a.scope_id,decision))
            require(safe() && r.scope_id==a.scope_id && r.account_id==a.account_id && r.operation_id==v.operation_id &&
                r.state in setOf(if(v.action=="delete")"deleted" else "moved","unknown","stale") && r.expires_at>System.currentTimeMillis() && r.challenge==null)
            cancelRemote=null
            s=s.copy(edit=null,card=r)
        }
    }
    fun creation(choice:ConnectedChoice?=null){
        val a=s.grant ?: return
        if(a.source!="calendar" || !a.checked || s.busy || s.card!=null)return
        request{c,n->
            val g=read(n,api.creationGrant(c,a.scope_id,choice))
            require(g.version==CONNECTED && g.scope_id==a.scope_id && g.epoch==a.epoch && g.source=="calendar_create" &&
                (!g.enabled || s.accounts.any{it.account_id==g.account_id && it.purpose==g.source && it.label==g.label}) &&
                (choice==null || g.last_operation==choice.operation_id && g.enabled==choice.enabled))
            s=s.copy(creation=g,preview=null)
        }
    }
    fun previewEvent(title:String,start:String,zone:String,minutes:Int){
        val a=s.creation ?: return
        if(!a.enabled || s.busy || s.preview!=null || s.card!=null || minutes !in 1..720)return
        val b=EventDraft(UUID.randomUUID(),a.epoch,a.revision,a.account_id ?: return,title,start,zone,minutes)
        request{c,n->
            watch(c,a.scope_id,b.operation_id)
            val preview=read(n,api.creationPreview(c,a.scope_id,b))
            require(preview.matches(b,a.scope_id,System.currentTimeMillis()) && preview.label==a.label)
            s=s.copy(preview=preview)
        }
    }
    fun confirmEvent(v:EventPreview,safe:()->Boolean,words:String?=null){
        val a=s.creation ?: return
        if(s.busy || s.preview!==v || !a.enabled || !safe())return
        val decision=(if(words==null)v.tap(safe(),System.currentTimeMillis()) else v.spoken(words,safe(),a.voice,System.currentTimeMillis())) ?: return
        request{c,n->
            require(safe() && v.expires_at>System.currentTimeMillis())
            val out=read(n,api.creationConfirm(c,a.scope_id,decision))
            require(safe())
            accept(a,v.operation_id,out)
        }
    }
    fun readDay(day:String,zone:String,days:Int,filter:String,voice:Boolean){
        val a=s.grant ?: return
        if(s.busy || s.card!=null || !a.enabled || a.expires_at<=System.currentTimeMillis() ||
            days !in 1..a.days || voice && !a.voice || filter.length>96 || a.source=="gmail" && filter.isBlank())return
        if(runCatching{LocalDate.parse(day);ZoneId.of(zone)}.isFailure){
            s=s.copy(notice="Use a date such as 2026-06-30 and an IANA time zone.");return
        }
        val b=CalendarRead(UUID.randomUUID(),a.epoch,a.revision,a.account_id ?:return,if(voice)"voice" else "typed",
            day,zone,days,filter.trim().ifBlank { null })
        request{c,n->
            watch(c,a.scope_id,b.operation_id)
            accept(a,b.operation_id,read(n,if(a.source=="gmail")api.mailRead(c,a.scope_id,b) else api.calendarRead(c,a.scope_id,b)))
        }
    }
    private fun watch(c:ConnectionCredential,id:UUID,op:UUID){
        cancelRemote={tasks.launch{runCatching{api.dismissCard(c,id,op)}}}
    }
    private fun accept(a:ConnectedGrant,op:UUID,r:PrivateCard){
        require(r.scope_id==a.scope_id && r.account_id==a.account_id && r.operation_id==op &&
            r.expires_at>System.currentTimeMillis() && r.expires_at-r.observed_at in 1L..120000L &&
            r.state in (if(a.source=="calendar_create")setOf("approval","created","unknown","denied") else setOf("approval","read","partial","denied")) &&
            (r.challenge!=null)==(r.state=="approval") && r.lines.size<=20 && r.lines.all{it.length<=1024})
        if(r.challenge==null)cancelRemote=null
        s=s.copy(card=r,notice=null)
    }
    fun answer(card:PrivateCard,allow:Boolean,safe:()->Boolean){
        val a=s.creation ?: s.grant ?: return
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
