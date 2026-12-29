@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlin.math.*
import kotlinx.serialization.Serializable

val placeKinds=listOf("home","work","shop","study","travel","sensitive","gym","other")

@Serializable data class NamedPlace(val id:String,val label:String,val kind:String,
    val lat:Double?=null,val lon:Double?=null,val radius:Int=125,
    val items:List<String> = emptyList(),val neutral:Boolean=false) {
    init{
        require(id.isNotBlank() && id.length<=40 && label.isNotBlank() && label.length<=48 && label.none{it.isISOControl()})
        require((items.isEmpty() || kind in listOf("shop","travel")) && items.size<=8 &&
            items.all{it.isNotBlank() && it.length<=96 && it.none(Char::isISOControl)} && items.distinct().size==items.size)
        require(!neutral || kind=="sensitive")
        require(kind in placeKinds && radius in 100..150 && (lat==null)==(lon==null))
        require(lat==null || lat in -90.0..90.0 && lon!! in -180.0..180.0)
    }
    fun prompt(allowed:Boolean,workout:Boolean):String?=if(!allowed)null else when(kind){
        "shop","travel"->items.firstOrNull()
        "study"->"Would you like a focus window?"
        "sensitive"->"You asked for a quiet check-in here.".takeIf{neutral}
        "gym"->"Would you like to choose workout music?".takeIf{workout}
        else->null
    }
    fun complete()=copy(items=items.drop(1))
    val mode get()=if(kind in listOf("home","work"))kind else "public"
    override fun toString()="NamedPlace(redacted)"
}

data class LocalFix(val lat:Double,val lon:Double,val accuracy:Double,val at:Long){
    override fun toString()="LocalFix(redacted)"
}
@Serializable data class Visit(val id:String,val at:Long){
    override fun toString()="Visit(redacted)"
}
@Serializable data class PlaceBook(val enabled:Boolean=false,val history:Boolean=false,
    val places:List<NamedPlace> = emptyList(),val visits:List<Visit> = emptyList()){
    init {
        require(places.size<=20 && places.distinctBy{it.id}.size==places.size && places.distinctBy{it.label.lowercase()}.size==places.size)
        require(visits.size<=20 && (history || visits.isEmpty()) && visits.all{v-> v.at>=0 && places.any{it.id==v.id}})
    }
    fun visit(id:String,now:Long)=if(enabled && history)copy(visits=(visits+Visit(id,now)).takeLast(20)) else this
    fun remove(id:String)=copy(places=places.filter{it.id!=id},visits=visits.filter{it.id!=id})
    fun within(f:LocalFix,now:Long):String? {
        if(!enabled || now-f.at !in 0L..30000 || f.accuracy !in 0.0..50.0 || f.lat !in -90.0..90.0 || f.lon !in -180.0..180.0)return null
        val possible=places.mapNotNull { p->
            val a=p.lat?:return@mapNotNull null
            val b=p.lon?:return@mapNotNull null
            val rad=Math.PI/180
            val d=sin((f.lat-a)*rad/2).pow(2)+cos(a*rad)*cos(f.lat*rad)*sin((f.lon-b)*rad/2).pow(2)
            val distance=12742000*asin(sqrt(d.coerceIn(0.0,1.0)))
            if(distance-f.accuracy<=p.radius) p to distance else null
        }.singleOrNull()?:return null
        return possible.first.id.takeIf{possible.second+f.accuracy<possible.first.radius}
    }
    override fun toString()="PlaceBook(redacted)"
}

data class Clue(val family:String,val mode:String,val at:Long)
data class PlaceDecision(val mode:String,val count:Int,val dwell:Long,val interrupted:Boolean)
class PlaceInference{
    private var start=0L
    private var last=0L
    private var previous=emptyMap<String,String>()
    fun sample(input:List<Clue>,now:Long,interrupted:Boolean):PlaceDecision{
        val clues=input.filter{it.family in listOf("place","network","proximity") && now-it.at in 0L..20000L}
        val vote=clues.map{it.mode}.distinct().singleOrNull()
        val byFamily=clues.associate{it.family to it.mode}
        val blocked=interrupted || vote==null && clues.isNotEmpty()
        if(blocked || byFamily.size<2 || vote !in listOf("home","work")){
            previous=emptyMap()
            return PlaceDecision("public",byFamily.size,0,blocked)
        }
        if(byFamily!=previous || now-last !in 0L..20000L)start=now
        previous=byFamily
        last=now
        val dwell=(now-start).coerceIn(0,600000)
        return PlaceDecision(if(dwell>=60000)requireNotNull(vote) else "public",byFamily.size,dwell,false)
    }
}

@Serializable data class ContextHint(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Long,
    val observed_at:Long,val mode:String,val evidence_count:Int,val sustained_ms:Long,val interrupted:Boolean){
    override fun toString()="ContextHint(redacted)"
}
