package dev.ada.assistant.audio

import android.Manifest
import android.app.*
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.*
import android.os.*
import androidx.core.app.NotificationCompat
import dev.ada.assistant.MainActivity
import dev.ada.assistant.R
import dev.ada.assistant.BuildConfig
import dev.ada.assistant.data.AndroidSessionStore
import dev.ada.assistant.data.HttpAdaApi
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Explicit visible-start foreground mic. A wake emits only a nonprivate cue/open notification.
 *
 * "Armed" (this service running with a live [WakeAuthority] grant) is separate from "mic open".
 * ADA's own recording or playback pauses the wake through [VoiceAudioCoordinator]; releasing
 * the audio resumes it. Route changes, silencing and read errors retry with a backoff
 * ([WakeRetryPolicy]) and give up visibly after five failures in a row.
 */
class HelloAdaService : Service() {
    companion object {
        const val STOP="dev.ada.assistant.STOP_HELLO_ADA"
        private const val CHANNEL="ada-hello-ada-v1"
        private const val NOTIFICATION=3201
        private const val RESUME_SETTLE_MS=600L
        const val ARMED="Armed · listening locally for Hello Ada"
        const val PAUSED="Paused while ADA uses the microphone"
        const val GAVE_UP="Hello Ada stopped: microphone unavailable. Open ADA to turn it back on."
        private val mutable=MutableStateFlow("Not armed")
        val status=mutable.asStateFlow()
        // Aggregate diagnostics only in the separate public validation package.
        @Volatile internal var publicFrames=0L
            private set
        @Volatile internal var publicPeak=0f
            private set
    }

    private enum class MicEnd { Stopped, Paused, Failed }

    private val handler=Handler(Looper.getMainLooper())
    private val running=AtomicBoolean()
    private val lock=Object()
    private var paused=false            // guarded by lock
    private var record: AudioRecord?=null // guarded by lock
    private var cpu: PowerManager.WakeLock?=null
    private var nextCue=0L
    @Volatile private var generation=0L
    @Volatile private var lease: UUID?=null
    private var lastStartId=0
    private val auth=CoroutineScope(SupervisorJob()+Dispatchers.IO)
    private var authJob:Job?=null

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        lastStartId=startId
        if(intent?.action==STOP) { stopListening("Not armed"); return START_NOT_STICKY }
        val authority=WakeAuthority.current()
        if(intent==null || authority==null || checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED ||
            (Build.VERSION.SDK_INT>=33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)) {
            if(!running.get()) stopSelf(startId)
            return START_NOT_STICKY
        }
        if(running.get()) {
            if(lease==authority.leaseId) return START_NOT_STICKY
            // A re-arm (for example after a conversation switch) replaces the old lease in place,
            // so a stop queued for the old lease cannot end the new one.
            stopListening("Re-arming Hello Ada…",revokeGrant=false,stopService=false)
        }
        val runtime=LocalSpeechFactory.create(this)
        if(!runtime.installed) { stopSelf(startId); return START_NOT_STICKY }
        val key=++generation
        try {
            getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel(CHANNEL,"Hello Ada microphone",NotificationManager.IMPORTANCE_LOW))
            if(Build.VERSION.SDK_INT>=29) startForeground(NOTIFICATION,notification("Starting local wake microphone…"),ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
            else startForeground(NOTIFICATION,notification("Starting local wake microphone…"))
            running.set(true); lease=authority.leaseId; mutable.value="Starting local wake microphone…"
            if(BuildConfig.DEBUG && packageName.startsWith("dev.ada.validation.")) {publicFrames=0; publicPeak=0f}
            val free=VoiceAudioCoordinator.registerWake(this,{ pauseMic(key) },{ resumeMic(key) })
            synchronized(lock) { paused=!free }
            // Whoever revoked already cleared the grant; never revoke a newer lease from here.
            WakeAuthority.stopped={ handler.post { stopListening("Not armed",key,revokeGrant=false) } }
            cpu=getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADA:HelloAda").apply { setReferenceCounted(false); acquire((authority.expiresAt-System.currentTimeMillis()).coerceIn(1,900_000)) }
            Thread({ listen(runtime,authority,key) },"ada-local-wake").start()
            if(authority.persistent) authJob=auth.launch {
                val sessions=WakeSessionMaintainer(HttpAdaApi(),AndroidSessionStore(applicationContext),BuildConfig.DEBUG)
                while(isActive && running.get() && WakeAuthority.sameLease(authority)) {
                    val current=WakeAuthority.current() ?: break
                    val renewed=try { sessions.verify(current) } catch (_:Exception) { null }
                    if(renewed==null || !WakeAuthority.extend(current,renewed)) {
                        handler.post { stopListening("Not armed · sign in and re-arm",key) }; break
                    }
                    handler.post { if(key==generation && running.get()) cpu?.acquire(900000) }
                    delay(30000)
                }
            }
        } catch (_: Exception) { stopListening("Wake unavailable; open ADA to retry") }
        return START_NOT_STICKY
    }

    private fun notification(message: String): Notification {
        val open=PendingIntent.getActivity(this,3201,Intent(this,MainActivity::class.java),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val stop=PendingIntent.getService(this,3202,Intent(this,HelloAdaService::class.java).setAction(STOP),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this,CHANNEL).setSmallIcon(R.drawable.ic_ada_notification).setContentTitle("Hello Ada")
            .setContentText(message).setContentIntent(open).setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setOngoing(true).setSilent(true).addAction(0,"Stop listening",stop).build()
    }

    private fun show(key: Long, message: String, notificationText: String=message) {
        handler.post {
            if(key!=generation || !running.get()) return@post
            mutable.value=message
            getSystemService(NotificationManager::class.java).notify(NOTIFICATION,notification(notificationText))
        }
    }

    /** Coordinator callback: runs before ADA's recorder/player opens audio. */
    private fun pauseMic(key: Long) {
        synchronized(lock) {
            if(key!=generation) return
            paused=true
            try { record?.stop() } catch (_: Exception) { }
            lock.notifyAll()
        }
        show(key,PAUSED)
    }

    private fun resumeMic(key: Long) {
        synchronized(lock) {
            if(key!=generation) return
            paused=false
            lock.notifyAll()
        }
    }

    private fun armed(key: Long, grant: WakeAuthority.Grant) = key==generation && running.get() && WakeAuthority.sameLease(grant)

    /** Waits on the lock until [condition] is false, the lease ends or [timeoutMs] elapses. */
    private fun waitWhile(key: Long, grant: WakeAuthority.Grant, timeoutMs: Long?, condition: () -> Boolean) {
        val until=timeoutMs?.let { SystemClock.elapsedRealtime()+it }
        synchronized(lock) {
            while(armed(key,grant) && condition()) {
                val left=until?.let { it-SystemClock.elapsedRealtime() } ?: 1000L
                if(left<=0) return
                lock.wait(left.coerceAtMost(1000))
            }
        }
    }

    private fun listen(runtime: LocalSpeechRuntime, grant: WakeAuthority.Grant, key: Long) {
        var ending="Not armed · reopen ADA to re-arm"
        try {
            runtime.wakeDetector().use { detector ->
                val minimum=AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT)
                require(minimum>0)
                val retry=WakeRetryPolicy()
                while(armed(key,grant)) {
                    var wasPaused=false
                    waitWhile(key,grant,null) { paused.also { if(it) wasPaused=true } }
                    if(!armed(key,grant)) break
                    if(wasPaused) {
                        // Let ADA's recorder/player finish handing the device back.
                        waitWhile(key,grant,RESUME_SETTLE_MS) { !paused }
                        continue
                    }
                    when(listenOnce(detector,minimum,grant,key,retry)) {
                        MicEnd.Stopped -> break
                        MicEnd.Paused -> retry.closed(SystemClock.elapsedRealtime())
                        MicEnd.Failed -> {
                            val delay=retry.failed(SystemClock.elapsedRealtime())
                            if(delay==null) { ending=GAVE_UP; break }
                            show(key,"Microphone interrupted · retrying (${retry.failures}/5)")
                            waitWhile(key,grant,delay) { true }
                        }
                    }
                }
            }
        } catch (_: SecurityException) { ending="Not armed · microphone permission removed" }
        catch (_: Exception) { /* No audio, recognizer output or private error text logged. */ }
        finally {
            handler.post { stopListening(ending,key) }
        }
    }

    private fun listenOnce(detector: WakeWordDecoder, minimum: Int, grant: WakeAuthority.Grant, key: Long, retry: WakeRetryPolicy): MicEnd {
        var microphone: AudioRecord?=null
        try {
            return readMic(detector,minimum,grant,key,retry) { microphone=it }
        } catch (permission: SecurityException) { throw permission }
        catch (_: Exception) { return MicEnd.Failed }
        finally { releaseMic(microphone) }
    }

    private fun readMic(detector: WakeWordDecoder, minimum: Int, grant: WakeAuthority.Grant, key: Long, retry: WakeRetryPolicy, opened: (AudioRecord) -> Unit): MicEnd {
        // Permission can be revoked between retries; removal ends this lease rather than retrying.
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED) throw SecurityException("Microphone permission removed")
        val microphone=AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
            .setAudioFormat(AudioFormat.Builder().setSampleRate(16000).setChannelMask(AudioFormat.CHANNEL_IN_MONO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
            .setBufferSizeInBytes(maxOf(6400,minimum)).build()
        opened(microphone)
        if(microphone.state!=AudioRecord.STATE_INITIALIZED) return MicEnd.Failed
        synchronized(lock) {
            if(!armed(key,grant)) return MicEnd.Stopped
            if(!paused && !VoiceAudioCoordinator.wakeMayListen(this)) paused=true
            if(paused) return MicEnd.Paused
            record=microphone; microphone.startRecording()
        }
        if(microphone.recordingState!=AudioRecord.RECORDSTATE_RECORDING) return MicEnd.Failed
        retry.opened(SystemClock.elapsedRealtime())
        show(key,ARMED,"Listening locally for Hello Ada")
        val pcm=ShortArray(320)
        val audio=getSystemService(AudioManager::class.java)
        var route:Int?=null
        while(true) {
            if(!armed(key,grant)) return MicEnd.Stopped
            if(synchronized(lock) { paused }) return MicEnd.Paused
            if(audio.isMicrophoneMute) return MicEnd.Failed
            if(Build.VERSION.SDK_INT>=29 && microphone.activeRecordingConfiguration?.isClientSilenced==true) return MicEnd.Failed
            val id=microphone.routedDevice?.id
            if(id!=null) { if(route!=null && route!=id) return MicEnd.Failed; route=id }
            val count=microphone.read(pcm,0,pcm.size,AudioRecord.READ_BLOCKING)
            if(!armed(key,grant)) return MicEnd.Stopped
            if(synchronized(lock) { paused }) return MicEnd.Paused
            if(count<=0) return MicEnd.Failed
            val samples=FloatArray(count) { pcm[it]/32768f }; pcm.fill(0)
            if(BuildConfig.DEBUG && packageName.startsWith("dev.ada.validation.")) {publicFrames+=count; publicPeak=maxOf(publicPeak,samples.maxOf {kotlin.math.abs(it)})}
            val wake=try { detector.accept(samples) } finally { samples.fill(0f) }
            if(wake) handler.post { cue(key) }
        }
    }

    private fun releaseMic(microphone: AudioRecord?) {
        synchronized(lock) { if(record===microphone) record=null }
        try { microphone?.stop() } catch (_: Exception) { }
        microphone?.release()
    }

    private fun cue(key: Long) {
        if(key!=generation) return
        if(!running.get() || WakeAuthority.current()==null || SystemClock.elapsedRealtime()<nextCue) return
        nextCue=SystemClock.elapsedRealtime()+5000
        mutable.value="Hello Ada detected · unlock and open ADA to record"
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION,notification("Hello Ada heard · open ADA to continue"))
        @Suppress("DEPRECATION") val vibrator=getSystemService(VIBRATOR_SERVICE) as? Vibrator
        vibrator?.vibrate(VibrationEffect.createOneShot(80,VibrationEffect.DEFAULT_AMPLITUDE))
    }

    private fun stopListening(message: String, key: Long?=null, revokeGrant: Boolean=true, stopService: Boolean=true) {
        if(key!=null && key!=generation) return
        generation++; running.set(false); lease=null; mutable.value=message
        if(revokeGrant) WakeAuthority.revoke()
        authJob?.cancel(); authJob=null
        synchronized(lock) { paused=false; try { record?.stop() } catch (_: Exception) { }; lock.notifyAll() }
        cpu?.let { if(it.isHeld) it.release() }; cpu=null
        VoiceAudioCoordinator.unregisterWake(this)
        if(stopService) {
            if(message==GAVE_UP) getSystemService(NotificationManager::class.java).notify(NOTIFICATION+1,
                NotificationCompat.Builder(this,CHANNEL).setSmallIcon(R.drawable.ic_ada_notification).setContentTitle("Hello Ada")
                    .setContentText(GAVE_UP).setVisibility(NotificationCompat.VISIBILITY_PUBLIC).setAutoCancel(true)
                    .setContentIntent(PendingIntent.getActivity(this,3203,Intent(this,MainActivity::class.java),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)).build())
            stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(lastStartId)
        }
    }

    override fun onDestroy() { WakeAuthority.stopped=null; stopListening("Not armed"); auth.cancel(); super.onDestroy() }
}
