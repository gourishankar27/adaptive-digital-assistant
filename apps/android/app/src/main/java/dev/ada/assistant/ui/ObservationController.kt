package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.CoroutineScope

data class SensorState(
    val busy:Boolean=false,val access:SensorAccess?=null,val timeline:SensorTimeline?=null,
    val page:SensorPage?=null,val checked:Set<String> = emptySet(),val notice:String?=null,
    val query:SensorQuery?=null
){ override fun toString()="SensorState(redacted)" }

class ObservationController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<SensorState>(api,tasks,expired,{ SensorState() }){
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=SensorState(notice="Result unconfirmed. Reopen the source before repeating. A previously erased record needs explicit backfill.")}
    private suspend fun load(c:ConnectionCredential,n:Long,id:UUID,source:String,body:SensorChoice?=null){
        val a=read(n,api.sensorAccess(c,id,source,body))
        require(a.source==source && a.scope_id==id && a.version==OBSERVATIONS &&
                a.revision>=0 && a.sequence>=0 && a.cursor_revision>=0 &&
                (c.dataEpoch==null || c.dataEpoch==a.epoch) && (!a.enabled || a.origin!=null))
        if(body!=null) require(body.enabled==a.enabled && body.operation_id==a.last_operation && body.origin==a.origin)
        s=SensorState(busy=true,access=a)
        if(a.enabled) {
            val end=System.currentTimeMillis()
            timeline(c,n,a,SensorQuery(end-7*OBS_DAY,end))
        }
    }
    private suspend fun timeline(c:ConnectionCredential,n:Long,a:SensorAccess,q:SensorQuery){
        val t=read(n,api.sensorTimeline(c,a.scope_id,a.source,q))
        require(t.scope_id==a.scope_id && t.source==a.source && t.items.size<=32 &&
            t.items.all {it.source==a.source && it.revision>0 && (q.manage || it.origin==a.origin) &&
                it.item.start!=null && it.item.end!=null && it.item.start>=q.start && it.item.end<=q.end })
        s=s.copy(timeline=t,query=q)
    }
    fun open(id:UUID,source:String){
        clear()
        if(source in sensorSources)request{c,n->load(c,n,id,source)}
    }
    fun consent(on:Boolean,origin:String,automatic:Boolean) {
        val a=s.access ?: return
        if(s.busy || !origin.matches(Regex("[A-Za-z][A-Za-z0-9_.]{1,150}")))return
        clear()
        val body=SensorChoice(UUID.randomUUID(),a.epoch,a.sequence,a.revision,on,origin,automatic && on)
        request { c,n -> load(c,n,a.scope_id,a.source,body) }
    }
    fun search(q:SensorQuery) {
        val a=s.access ?: return
        if(s.busy || !a.enabled && !q.manage) return
        request{c,n->timeline(c,n,a,q)}
    }
    fun stage(access:SensorAccess,page:SensorPage,permitted:()->Boolean) {
        if(s.busy || access!==s.access || !permitted() || !page.matches(access))return
        s=s.copy(page=page,checked=emptySet(),notice=null)
        if(access.automatic && page.rows.none{it.deleted || it.input_kind=="archive"}) dispatch(false,permitted,true)
    }
    fun review(item:SensorReading,selected:Boolean){
        if(!s.busy && s.page?.rows?.contains(item)==true)
            s=s.copy(checked=if(selected)s.checked+item.external_id else s.checked-item.external_id)
    }
    fun skip(item:SensorReading) {
        val page=s.page ?: return
        if(!s.busy && item in page.rows && !item.deleted)
            s=s.copy(page=page.copy(rows=page.rows-item),checked=s.checked-item.external_id)
    }
    fun discard(){if(!s.busy)s=s.copy(page=null,checked=emptySet())}
    fun commit(backfill:Boolean,permitted:()->Boolean)=dispatch(backfill,permitted,false)
    private fun dispatch(backfill:Boolean,permitted:()->Boolean,automatic:Boolean) {
        val a=s.access ?: return
        val p=s.page ?: return
        val keys=p.rows.map{it.external_id}
        if(s.busy || !p.matches(a))return
        if(!permitted()){discard();return}
        if(automatic && (!a.automatic || backfill || p.rows.any{it.deleted || it.input_kind=="archive"}) || !automatic && !s.checked.containsAll(keys))return
        val b=SensorBatch(UUID.randomUUID(),a.epoch,a.sequence,a.revision,p.origin,p.from,p.until,
            a.cursor_revision,p.cursor,p.rows,if(automatic) emptyList() else keys,if(automatic)"automatic" else "reviewed",backfill)
        request {c,n->
            require(permitted())
            val r=read(n,api.sensorSync(c,a.scope_id,a.source,b))
            require(r.scope_id==a.scope_id && r.operation_id==b.operation_id &&
                r.accepted+r.unchanged+r.deleted==keys.size && r.cursor_revision==a.cursor_revision+1)
            load(c,n,a.scope_id,a.source)
            s=s.copy(notice="Saved ${r.accepted} · unchanged ${r.unchanged} · removed ${r.deleted}."+
                if(p.more)" More data available. Read the next page." else "")
        }
    }
    fun change(row:SensorObservation,correction:SensorCorrection?){
        val a=s.access ?: return
        if(s.busy || s.timeline?.items?.contains(row)!=true || correction!=null && !a.enabled)return
        val b=SensorReview(UUID.randomUUID(),a.epoch,a.sequence,a.revision,row.record_id,row.revision,
            if(correction==null)"delete" else "correct",correction)
        request { c,n->
            val r=read(n,api.sensorReview(c,a.scope_id,a.source,b))
            require(r.scope_id==a.scope_id && r.operation_id==b.operation_id)
            load(c,n,a.scope_id,a.source)
            s=s.copy(notice="Local history updated. Nothing changed on the source device.")
        }
    }
}
