package dev.ada.assistant.data

import java.time.Instant
import java.time.ZoneId
import java.util.UUID
import kotlinx.serialization.json.*
import kotlin.math.abs

const val LOCAL_PLAYER="dev.ada.localplayer"
data class LocalTrack(val id:String,val title:String,val artist:String) {
    init {
        require(id.matches(Regex("[a-zA-Z0-9_.:-]{1,120}")))
        require(listOf(title,artist).all { it.isNotBlank() && it.length<=120 && it.none(Char::isISOControl) })
    }
    override fun toString()="LocalTrack(redacted)"
}
private fun localOffset(t:Long)=ZoneId.systemDefault().rules.getOffset(Instant.ofEpochMilli(t)).totalSeconds/60
private fun List<SensorReading>.page()=takeIf {it.isNotEmpty()}?.let{
    SensorPage(minOf{it.start!!},maxOf{it.end!!},toList(),null,"listening",LOCAL_PLAYER)
}

/** Only consecutive active samples of our own foreground player count. No duration or position estimates. */
class ListeningMeter {
    private var track:LocalTrack?=null
    private var first=0L
    private var last=0L
    private var wall=0L
    private val rows=mutableListOf<SensorReading>()
    val full get()=rows.size>=32
    private fun close(){
        val t=track ?: return
        track=null
        val amount=last-first
        if(amount<=0 || full)return
        val end=wall+amount
        rows+=SensorReading(UUID.randomUUID().toString(),end,start=wall,end=end,offset=localOffset(wall),
            end_offset=localOffset(end),quality="observed",title=t.title,artist=t.artist,
            track_id=t.id,played_ms=amount,input_kind="session")
    }
    fun tick(elapsed:Long,now:Long,valid:Boolean,playing:Boolean,interrupted:Boolean=false,metadata:()->LocalTrack?){
        val next=if(valid && playing && !interrupted && !full)metadata() else null
        if(next!=track || elapsed<=last || elapsed-last>2000 || elapsed-first>=OBS_DAY ||
            abs((now-wall)-(elapsed-first))>500)close()
        if(next==null || full)return
        if(track==null){track=next;first=elapsed;wall=now}
        last=elapsed
    }
    fun finish():SensorPage? {close();return rows.page().also{clear()}}
    fun clear(){track=null;rows.clear()}
}

fun localArchive(fixture:String,now:Long):SensorPage?=runCatching{
    require(fixture.length<=32768)
    val obj=adaJson.parseToJsonElement(fixture).jsonObject
    require(obj["format"]?.jsonPrimitive?.content=="ada-local-fixture-v1")
    val rows=obj.getValue("rows").jsonArray
    require(rows.size in 1..32)
    rows.map { entry->
        val row=entry.jsonObject
        fun field(key:String)=row.getValue(key).jsonPrimitive.also{require(it.isString)}.content
        val t=LocalTrack(field("track_id"),field("title"),field("artist"))
        val end=row.getValue("end_ms").jsonPrimitive.long
        val amount=row.getValue("played_ms").jsonPrimitive.long
        require(end in 1..now && amount in 1..minOf(end,OBS_DAY))
        val key=UUID.nameUUIDFromBytes("archive/${t.id}/$end/$amount".toByteArray())
        SensorReading(key.toString(),end,start=end-amount,end=end,offset=0,end_offset=0,
            title=t.title,artist=t.artist,track_id=t.id,played_ms=amount,input_kind="archive")
    }.page()?.also{require(it.until-it.from<=30*OBS_DAY && it.rows.distinctBy {r->r.external_id}.size==it.rows.size)}
}.getOrNull()
