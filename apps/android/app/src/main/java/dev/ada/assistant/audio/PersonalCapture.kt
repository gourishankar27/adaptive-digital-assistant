package dev.ada.assistant.audio

import android.content.Context
import android.media.AudioDeviceInfo
import android.media.AudioManager
import kotlinx.coroutines.*
import kotlin.math.*

internal fun pcmSample(data:ByteArray,i:Int)=
    (data[i*2].toInt() and 255) or (data[i*2+1].toInt() shl 8)

internal fun usable(data:ByteArray):Boolean{
    if(data.size !in 32000..96000 || data.size%2!=0)return false
    var voiced=0
    for(i in 0 until data.size/2){
        val v=abs(pcmSample(data,i))
        if(v>=32000)return false
        if(v>350)voiced++
    }
    return voiced>=data.size/16
}

/** Small local comparison baseline. No decision about identity or access. */
internal fun voiceBands(data:ByteArray):List<Int>?{
    if(!usable(data))return null
    val edges=intArrayOf(1,2,3,4,5,6,8,10,13,17,21,26,33,44,57,71,90)
    val bands=DoubleArray(16)
    val window=DoubleArray(320){.5-.5*cos(2*PI*it/319)}
    val coefficient=DoubleArray(90){2*cos(2*PI*it/320)}
    val frame=DoubleArray(320)
    for(start in 0..data.size/2-320 step 320){
        for (j in frame.indices)frame[j]=pcmSample(data,start+j)*window[j]
        for(i in bands.indices)for(k in edges[i] until edges[i+1]){
            var a=0.0;var b=0.0
            for(x in frame){
                val next=x+coefficient[k]*a-b
                b=a;a=next
            }
            bands[i]+=max(0.0,a*a+b*b-coefficient[k]*a*b)
        }
    }
    val total=bands.sum()
    if(total<=0)return null
    return bands.map{ (it/total*1000).roundToInt() }
}

internal suspend fun measureVoice(context:Context,safe:()->Boolean,use:(ByteArray,String)->Unit){
    val manager=context.getSystemService(AudioManager::class.java)
    val data=ByteArray(64000)
    var route:String?=null
    val recorder=LaptopCapture(context){type->
        val current=when(type){
            AudioDeviceInfo.TYPE_BUILTIN_MIC->"builtin"
            AudioDeviceInfo.TYPE_WIRED_HEADSET,AudioDeviceInfo.TYPE_USB_HEADSET->"wired"
            AudioDeviceInfo.TYPE_BLUETOOTH_SCO,AudioDeviceInfo.TYPE_BLE_HEADSET->"bluetooth"
            else->error("Unknown route")
        }
        check(route==null || current==route)
        route=current
    }
    try{
        check(safe() && manager.mode==AudioManager.MODE_NORMAL)
        var pos=0
        withTimeout(5000){
            recorder.send{ frame->
                check(safe() && manager.mode==AudioManager.MODE_NORMAL)
                val count=minOf(frame.size,data.size-pos)
                if(count>0){frame.copyInto(data,pos,0,count);pos+=count}
                if(pos>=data.size)recorder.stop()
            }
        }
        currentCoroutineContext().ensureActive()
        check(pos==data.size && safe() && usable(data))
        use(data,requireNotNull(route))
    }finally{recorder.stop();data.fill(0)}
}

/** Deliberate two-second sample only. Rate is an onset proxy in tenths per second. */
internal fun speechMeasures(data:ByteArray,route:String):dev.ada.assistant.data.VoiceMeasures?{
    if(route !in setOf("builtin","wired","bluetooth") || !usable(data) || data.size!=64000)return null
    val samples=IntArray(640)
    val pitches=mutableListOf<Int>()
    var pause=0;var sum=0.0;var onsets=0
    var active=false
    try{
        repeat(50){frame->
            var power=0.0
            for(j in samples.indices){
                val x=pcmSample(data,frame*640+j)
                samples[j]=x
                power+=x.toDouble()*x
            }
            val rms=sqrt(power/640)
            sum+=power
            if(rms<350){pause++;active=false}
            else {
                if(!active)onsets++
                active=true
                var best=0.65;var period=0
                for(lag in 38..228){
                    var product=0.0; var scale=0.0
                    for(i in lag until samples.size){
                        val x=samples[i].toDouble();val y=samples[i-lag].toDouble()
                        product+=2*x*y;scale+=x*x+y*y
                    }
                    if(scale>0 && product/scale>best+0.002){best=product/scale;period=lag}
                    if(best>0.995)break
                }
                if(period!=0)pitches.add(16000/period)
            }
        }
    }finally{samples.fill(0)}
    val energy=sqrt(sum/32000).roundToInt()
    if(pitches.size<12 || energy !in 350..20000 || pause>37 || onsets !in 1..20)return null
    val pitch=pitches.sorted()[pitches.size/2]
    if(pitch !in 70..420)return null
    return dev.ada.assistant.data.VoiceMeasures(route,onsets*5,pause*2,pitch,energy,
        clean=true,live=true,alone=true,well=true,stable=true,foreground=true,unlocked=true)
}
