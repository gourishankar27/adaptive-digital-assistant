package dev.ada.assistant.audio

import android.Manifest
import android.app.KeyguardManager
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.SystemClock
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel

internal class SpeechFrames {
    val queue=Channel<ByteArray>(4,onUndeliveredElement={it.fill(0)})
    fun offer(data:ByteArray) {
        if(queue.trySend(data).isFailure) {
            data.fill(0)
            error("Transfer stalled")
        }
    }
    fun cancel()=queue.cancel()
}

/** The microphone is leased only during an explicit foreground capture. */
internal class LaptopCapture(private val context:Context, private val onRoute:((Int?)->Unit)?=null) {
    private val finish=AtomicBoolean(false)
    fun stop(){ finish.set(true) }
    suspend fun send(upload:suspend (ByteArray)->Unit) = coroutineScope {
        val owner=coroutineContext.job
        val audio=AudioSession(context){owner.cancel()}
        val frames=SpeechFrames()
        val keyguard=context.getSystemService(KeyguardManager::class.java)
        val manager=context.getSystemService(AudioManager::class.java)
        check(VoiceAudioCoordinator.acquire(this@LaptopCapture,VoiceAudioCoordinator.Use.Capture){owner.cancel()})
        try {
            check(audio.acquire())
            val producer=launch(Dispatchers.IO) {
                val minimum=AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT)
                check(minimum>0 && !keyguard.isDeviceLocked)
                check(context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED)
                val mic=AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
                    .setAudioFormat(AudioFormat.Builder().setSampleRate(16000).setChannelMask(AudioFormat.CHANNEL_IN_MONO)
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build()).setBufferSizeInBytes(maxOf(minimum,16000)).build()
                val data=ByteArray(8000)
                try {
                    mic.startRecording()
                    val start=SystemClock.elapsedRealtime()
                    var used=0
                    var count=0
                    while(isActive && !finish.get() && count<1200 && SystemClock.elapsedRealtime()-start<300000) {
                        check(!keyguard.isDeviceLocked && !manager.isMicrophoneMute)
                        if(Build.VERSION.SDK_INT>=29) check(mic.activeRecordingConfiguration?.isClientSilenced!=true)
                        val n=mic.read(data,used,minOf(640,data.size-used),AudioRecord.READ_BLOCKING)
                        check(n>0)
                        onRoute?.invoke(mic.routedDevice?.type)
                        used+=n
                        if(used==data.size){ frames.offer(data.copyOf());data.fill(0);count++;used=0 }
                    }
                    ensureActive()
                    if(used>=32) frames.offer(data.copyOf(used-used%32))
                } finally {
                    data.fill(0)
                    runCatching { mic.stop() }
                    mic.release()
                    frames.queue.close()
                }
            }
            try {
                for(frame in frames.queue) try {
                    ensureActive()
                    check(!keyguard.isDeviceLocked)
                    upload(frame)
                } finally { frame.fill(0) }
                producer.join()
            } finally { producer.cancel(); frames.cancel() }
        } finally {
            audio.release()
            VoiceAudioCoordinator.release(this@LaptopCapture)
        }
    }
}