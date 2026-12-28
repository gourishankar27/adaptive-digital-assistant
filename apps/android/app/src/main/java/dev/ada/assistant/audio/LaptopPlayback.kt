package dev.ada.assistant.audio

import android.app.KeyguardManager
import android.content.Context
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.SystemClock
import dev.ada.assistant.data.*
import kotlinx.coroutines.*

class LaptopPlayback(private val context:Context) {
    @Volatile private var player:AudioTrack?=null
    @Volatile private var stopped=false
    fun stop(){
        stopped=true
        runCatching { player?.pause(); player?.flush() }
    }
    suspend fun play(cursor:PlaybackCursor,fetch:suspend (PlayRequest)->PlaybackFrame) = coroutineScope {
        val job=coroutineContext.job
        val lock=context.getSystemService(KeyguardManager::class.java)
        val session=AudioSession(context){stop();job.cancel()}
        check(VoiceAudioCoordinator.acquire(this@LaptopPlayback,VoiceAudioCoordinator.Use.Playback){stop();job.cancel()})
        try {
            check(!stopped && !lock.isDeviceLocked && session.acquire())
            val minimum=AudioTrack.getMinBufferSize(24000,AudioFormat.CHANNEL_OUT_MONO,AudioFormat.ENCODING_PCM_16BIT)
            check(minimum>0)
            val track=AudioTrack.Builder().setAudioAttributes(speechAudioAttributes())
                .setAudioFormat(AudioFormat.Builder().setSampleRate(24000).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(maxOf(9600,minimum)).setTransferMode(AudioTrack.MODE_STREAM).build()
            player=track
            try {
                var frames=0
                track.play()
                while(!cursor.done) {
                    ensureActive()
                    val bytes=cursor.consume(fetch(cursor.next()))
                    try {
                        var at=0
                        val deadline=SystemClock.elapsedRealtime()+2000
                        while(at<bytes.size) {
                            ensureActive()
                            check(!stopped && !lock.isDeviceLocked && SystemClock.elapsedRealtime()<deadline)
                            val n=track.write(bytes,at,minOf(2400,bytes.size-at),AudioTrack.WRITE_NON_BLOCKING)
                            check(n>=0)
                            if(n==0) delay(10) else at+=n
                        }
                        frames+=bytes.size/2
                    } finally { bytes.fill(0) }
                }
                val deadline=SystemClock.elapsedRealtime()+1500
                while(track.playbackHeadPosition<frames && SystemClock.elapsedRealtime()<deadline) delay(10)
                check(track.playbackHeadPosition>=frames)
            } finally {
                stop()
                player=null
                track.release()
            }
        } finally {
            session.release()
            VoiceAudioCoordinator.release(this@LaptopPlayback)
        }
    }
}