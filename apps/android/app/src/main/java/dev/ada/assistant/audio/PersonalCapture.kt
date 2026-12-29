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
