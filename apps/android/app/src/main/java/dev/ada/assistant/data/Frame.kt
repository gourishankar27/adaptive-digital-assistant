@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val FRAME="ada-frame-v1"
internal fun frameProcessor(protocol:String?):String? = when(protocol){
    FRAME -> "pixels"
    "ada-frame-asu-v1" -> "asu"
    else -> null
}
@Serializable data class FrameOpening(val device_id:UUID,val expected_epoch:Long,val source:String,
    val width:Int,val height:Int,val sha256:String,val foreground:Boolean,val unlocked:Boolean,val reviewed:Boolean,
    val media_type:String="application/vnd.ada.rgb8",val processor:String?=null){override fun toString()="FrameOpening(redacted)"}
@Serializable data class FrameTicket(val device_id:UUID,val capture_id:UUID,val ttl_ms:Long)
@Serializable data class FrameBinding(val device_id:UUID,val capture_id:UUID)
@Serializable data class FrameUpload(val device_id:UUID,val capture_id:UUID,val question:String,val rgb:String,
    val foreground:Boolean,val unlocked:Boolean){override fun toString()="FrameUpload(redacted)"}
@Serializable data class FrameAnswer(val capture_id:UUID,val basis:String,val answer:String,val uncertain:Boolean){
    override fun toString()="FrameAnswer(redacted)"
}
internal class Shutter{
    private var ready=true
    fun fire(permission:Boolean,live:Boolean):Boolean{
        if(!permission || !live || !ready)return false
        ready=false
        return true
    }
    fun close(){ready=false}
}
internal class PreviewRGB(val width:Int,val height:Int,val rgb:ByteArray){
    init{require(width in 16..320 && height in 16..320 && width*height<=55296 && rgb.size==3*width*height)}
    fun clear()=rgb.fill(0)
    fun mask(x:Int,y:Int,r:Int,b:Int){
        require(x in 0 until r && y in 0 until b && r<=width && b<=height)
        for(j in y until b)rgb.fill(0,3*(j*width+x),3*(j*width+r))
    }
    fun crop(x:Int,y:Int,r:Int,b:Int):PreviewRGB{
        require(x>=0 && y>=0 && r<=width && b<=height && r-x>=16 && b-y>=16)
        val next=ByteArray(3*(r-x)*(b-y))
        for(j in y until b)rgb.copyInto(next,3*(j-y)*(r-x),3*(j*width+x),3*(j*width+r))
        clear()
        return PreviewRGB(r-x,b-y,next)
    }
}
