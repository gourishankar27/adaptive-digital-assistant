package dev.ada.assistant.audio

import android.content.Context
import android.media.*
import android.os.SystemClock
import kotlinx.coroutines.*
import java.security.MessageDigest

internal fun clipDigest(input:ByteArray)=MessageDigest.getInstance("SHA-256")
    .digest(input).joinToString(""){(it.toInt() and 255).toString(16).padStart(2,'0')}

/** The private route is established using silence before the first sample. */
internal suspend fun playPrivate(context:Context,data:ByteArray,outputId:Int,safe:()->Boolean)=coroutineScope{
    val job=coroutineContext.job
    val token=Any()
    var active:AudioTrack?=null
    fun stop(){runCatching{active?.pause();active?.flush()};job.cancel()}
    val focus=AudioSession(context){stop()}
    check(VoiceAudioCoordinator.acquire(token,VoiceAudioCoordinator.Use.Playback){stop()})
    try{
        check(data.size==64000 && safe() && focus.acquire())
        val audio=context.getSystemService(AudioManager::class.java)
        val route=audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS).single{it.id==outputId}
        val min=AudioTrack.getMinBufferSize(16000,AudioFormat.CHANNEL_OUT_MONO,AudioFormat.ENCODING_PCM_16BIT)
        check(min>0)
        val track=AudioTrack.Builder().setAudioAttributes(speechAudioAttributes())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(16000).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build()).setBufferSizeInBytes(maxOf(min,3200)).build()
        active=track
        try{
            check(track.setPreferredDevice(route))
            val mute=ByteArray(maxOf(min,3200))
            val written=track.write(mute,0,mute.size,AudioTrack.WRITE_NON_BLOCKING)
            check(written>0)
            track.play()
            delay(50)
            var at=0
            val end=SystemClock.elapsedRealtime()+4000
            while(at<data.size || track.playbackHeadPosition<(written+data.size)/2){
                ensureActive()
                check(safe() && track.routedDevice?.id==outputId && SystemClock.elapsedRealtime()<end)
                if(at<data.size){
                    val n=track.write(data,at,minOf(640,data.size-at),AudioTrack.WRITE_NON_BLOCKING)
                    check(n>=0);at+=n
                }
                delay(8)
            }
        }finally{
            active=null
            runCatching{track.pause();track.flush()}
            track.release()
        }
    }finally{focus.release();VoiceAudioCoordinator.release(token)}
}