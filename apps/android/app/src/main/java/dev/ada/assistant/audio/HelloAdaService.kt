package dev.ada.assistant.audio

import android.Manifest
import android.app.*
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.*
import android.os.*
import androidx.core.app.NotificationCompat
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
 * Explicit visible-start foreground mic. A wake vibrates and, on an unlocked phone, opens ADA
 * ([WakeLaunchPolicy]). It never signs in, records, sends or shows anything private by itself.
 *
 * "Armed" (this service running with a live [WakeAuthority] grant) is separate from "mic open".
 * ADA's own recording or playback pauses the wake through [VoiceAudioCoordinator]; releasing
 * the audio resumes it. When another app records, the wake closes its microphone and waits
 * for as long as that app needs ([WakeSharing]). With the owner's usage data access it also
 * lets go as soon as an app that refuses to share is opened ([MicFirst]). Route changes, mute and read errors retry
 * with a backoff ([WakeRetryPolicy]) and give up visibly after five failures in a row.
 */
class HelloAdaService : Service() {
    companion object {
        const val STOP="dev.ada.assistant.STOP_HELLO_ADA"
        private const val CHANNEL="ada-hello-ada-v1"
        private const val NOTIFICATION=3201
        private const val RESUME_SETTLE_MS=600L
        private const val HEARD_CHANNEL="ada-hello-ada-heard-v1"
        private const val HEARD=3206
        private const val OPEN_CHECK_MS=2000L
        const val ARMED="Armed · listening locally for Hello Ada"
        const val LOCAL_ONLY="ADA is listening locally · Server offline"
        const val PAUSED="Paused while ADA uses the microphone"
        const val YIELDED="Paused so another app can use the microphone"
        const val GAVE_UP="Hello Ada stopped: microphone unavailable. Open ADA to turn it back on."
        const val UNREACHABLE="Hello Ada stopped: ADA's server could not be reached. Open ADA to turn it back on."
        const val NOT_VERIFIED="Hello Ada stopped: ADA could not confirm your sign-in. Open ADA to turn it back on."
        private val UNEXPECTED=setOf(GAVE_UP,UNREACHABLE,NOT_VERIFIED)
        private val mutable=MutableStateFlow("Not armed")
        val status=mutable.asStateFlow()
        private val detected=kotlinx.coroutines.flow.MutableSharedFlow<UUID>(extraBufferCapacity=1)
        val foregroundCues:kotlinx.coroutines.flow.SharedFlow<UUID> = detected
        // Aggregate diagnostics only in the separate public validation package.
        @Volatile internal var publicFrames=0L
            private set
        @Volatile internal var publicPeak=0f
            private set
        // Lets that package rehearse what follows a detection. Never set in the ordinary app.
        @Volatile internal var publicCue:(() -> Unit)?=null
            private set
    }

    private enum class MicEnd { Stopped, Paused, Call, Taken, Failed }

    private val handler=Handler(Looper.getMainLooper())
    private val running=AtomicBoolean()
    private val lock=Object()
    private var paused=false            // guarded by lock
    private var record: AudioRecord?=null // guarded by lock
    @Volatile private var micFirst=false
    private var cpu: PowerManager.WakeLock?=null
    private var nextCue=0L
    @Volatile private var generation=0L
    @Volatile private var lease: UUID?=null
    private var lastStartId=0
    private val auth=CoroutineScope(SupervisorJob()+Dispatchers.IO)
    private var authJob:Job?=null
    private var guardJob: Job? = null
    private var network: android.net.ConnectivityManager.NetworkCallback? = null
    private val reconnect = kotlinx.coroutines.channels.Channel<Unit>(kotlinx.coroutines.channels.Channel.CONFLATED)

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        lastStartId=startId
        if (intent?.action == STOP) {
            if (lease?.toString() == intent.getStringExtra("lease")) {
                WakePreference(this).set(false)
                stopListening("Not armed")
            } else if (!running.get()) stopSelf(startId)
            return START_NOT_STICKY
        }
        if(intent==null && !running.get()) {
            // Android restarted the service after ending the process. The microphone and the grant
            // both need the visible app again, so say that listening ended instead of failing silently.
            if(WakePreference(this).enabled.value) HelloAdaOffNotice.post(this)
            stopSelf(startId)
            return START_NOT_STICKY
        }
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
            if(BuildConfig.DEBUG && packageName.startsWith("dev.ada.validation.")) {publicFrames=0; publicPeak=0f; publicCue={ handler.post { cue(key) } }}
            val free=VoiceAudioCoordinator.registerWake(this,{ pauseMic(key) },{ resumeMic(key) })
            synchronized(lock) { paused=!free }
            // Whoever revoked already cleared the grant; never revoke a newer lease from here.
            WakeAuthority.stopped={ handler.post { stopListening("Not armed",key,revokeGrant=false) } }
            cpu = getSystemService(PowerManager::class.java)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ADA:HelloAda")
                .apply { setReferenceCounted(false); acquire(WakeNetworkDelay.CPU_MS) }
            guardJob = auth.launch(Dispatchers.Main) { guardListener(key, authority) }
            if (MicFirst.installed(this)) auth.launch { watchScreen(key) }
            Thread({ listen(runtime,authority,key) },"ada-local-wake").start()
            if (authority.persistent) {
                watchConnection(key)
                authJob = auth.launch { maintain(key,authority) }
            }
        } catch (_: Exception) { stopListening("Wake unavailable; open ADA to retry"); return START_NOT_STICKY }
        return START_STICKY
    }

    private fun watchConnection(key: Long) {
        val callback = object : android.net.ConnectivityManager.NetworkCallback() {
            override fun onLost(value: android.net.Network) {
                if (key != generation || !running.get()) return
                WakeAuthority.listener()?.takeIf { it.leaseId == lease && it.offlineAllowed }
                    ?.let { WakeAuthority.offline(it) }
            }
            override fun onAvailable(value: android.net.Network) {
                if (key == generation && running.get()) reconnect.trySend(Unit)
            }
        }
        runCatching { getSystemService(android.net.ConnectivityManager::class.java)
            .registerDefaultNetworkCallback(callback) }.onSuccess { network = callback }
    }

    private suspend fun maintain(key: Long, initial: WakeAuthority.Grant) {
        val sessions = WakeSessionMaintainer(HttpAdaApi(),AndroidSessionStore(applicationContext),BuildConfig.DEBUG)
        val backoff = WakeNetworkDelay()
        while (currentCoroutineContext().isActive && armed(key,initial)) {
            val expected = WakeAuthority.listener() ?: return
            if (expected.leaseId != initial.leaseId) return
            val result = try { sessions.verify(expected) }
                catch (e: CancellationException) { throw e }
                catch (_: Exception) { WakeCheck.Revoked }
            if (!armed(key,initial)) return
            if (WakeAuthority.listener() === expected) {
                when (result) {
                    WakeCheck.Revoked -> {
                        handler.post { stopListening(NOT_VERIFIED,key) }
                        return
                    }
                    WakeCheck.Offline -> WakeAuthority.unreachable(expected)
                    WakeCheck.UiRotating -> if (WakeAuthority.current() == null)
                        WakeAuthority.offline(expected)
                    is WakeCheck.Verified -> WakeAuthority.verified(expected,result.grant)
                }
            }
            if (!armed(key,initial)) return
            val offline = result == WakeCheck.Offline || WakeAuthority.current() == null
            // An ordinary grant lasts minutes, so keep checking often enough to renew it once the
            // server returns. Only the offline trial needs the long backoff.
            val wait = backoff.next(offline).let { if (offline && !expected.offlineAllowed) it.coerceAtMost(60_000) else it }
            if (offline) {
                // Never let a flapping connection trigger a rapid refresh loop.
                delay(5000)
                withTimeoutOrNull(wait - 5000) { reconnect.receive() }
            } else delay(wait)
        }
    }

    private suspend fun watchScreen(key: Long) {
        val watch = MicFirstWatch(this)
        try {
            while (currentCoroutineContext().isActive && key == generation && running.get()) {
                // Losing the access or a failed query must not leave the wake paused.
                micFirst = runCatching { watch.onScreen() }.getOrDefault(false)
                delay(MicFirstWatch.CHECK_MS)
            }
        } finally { if (key == generation) micFirst = false }
    }

    private suspend fun guardListener(key: Long, initial: WakeAuthority.Grant) {
        var renewAt = SystemClock.elapsedRealtime() + WakeNetworkDelay.RENEW_MS
        var online = true
        while (currentCoroutineContext().isActive && key == generation && running.get()) {
            delay(1000)
            if (key != generation || !running.get()) return
            if (!WakeAuthority.sameLease(initial) ||
                checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED ||
                !getSystemService(NotificationManager::class.java).areNotificationsEnabled() ||
                (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)) {
                stopListening("Not armed",key)
                return
            }
            val now = SystemClock.elapsedRealtime()
            if (now >= renewAt) {
                cpu?.acquire(WakeNetworkDelay.CPU_MS)
                renewAt = now + WakeNetworkDelay.RENEW_MS
            }
            val verified = WakeAuthority.current() != null
            if (online != verified) {
                online = verified
                if (!synchronized(lock) { paused }) show(key, ARMED)
            }
        }
    }

    private fun notification(message: String): Notification {
        val open=PendingIntent.getActivity(this,3201,OpenAda.intent(this),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val id = lease ?: WakeAuthority.listener()?.leaseId
        val stopIntent = Intent(this,HelloAdaService::class.java).setAction(STOP).putExtra("lease", id?.toString())
        val stop = PendingIntent.getService(this,id?.hashCode() ?: 3202,stopIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this,CHANNEL).setSmallIcon(R.drawable.ic_ada_notification).setContentTitle("Hello Ada")
            .setContentText(message).setContentIntent(open).setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setOngoing(true).setSilent(true).addAction(0,"Stop listening",stop).build()
    }

    private fun show(key: Long, message: String, notificationText: String=message) {
        handler.post {
            if(key!=generation || !running.get()) return@post
            val offline = message == ARMED && WakeAuthority.current() == null
            mutable.value = if (offline) LOCAL_ONLY else message
            getSystemService(NotificationManager::class.java).notify(NOTIFICATION,
                notification(if (offline) LOCAL_ONLY else notificationText))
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
                    if (pauseForCall(getSystemService(AudioManager::class.java).mode)) {
                        waitForCallEnd(key, grant)
                        continue
                    }
                    // Opening now would take the audio from an app that records in the background.
                    if (othersRecording(null)) {
                        waitForOthers(key, grant)
                        continue
                    }
                    when(listenOnce(detector,minimum,grant,key,retry)) {
                        MicEnd.Taken -> {
                            retry.closed(SystemClock.elapsedRealtime())
                            waitForOthers(key,grant)
                        }
                        MicEnd.Call -> {
                            retry.closed(SystemClock.elapsedRealtime())
                            waitForCallEnd(key,grant)
                        }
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

    private fun waitForCallEnd(key: Long, grant: WakeAuthority.Grant) {
        val audio = getSystemService(AudioManager::class.java)
        show(key, "Paused during call")
        waitWhile(key,grant,null) { pauseForCall(audio.mode) }
    }

    /** Android hides which app records, but not that one does. */
    private fun othersRecording(mine: Int?, hotwords: Boolean = true) = micFirst || WakeSharing.others(
        getSystemService(AudioManager::class.java).activeRecordingConfigurations
            // Screen mirroring records what the phone plays, not the microphone.
            .filter { it.clientAudioSource != MediaRecorder.AudioSource.REMOTE_SUBMIX }
            .filter { hotwords || it.clientAudioSource != WakeSharing.HOTWORD_SOURCE }
            .map { it.clientAudioSessionId }, mine)

    /** Has no time limit: a long recording elsewhere must not turn Hello Ada off. */
    private fun waitForOthers(key: Long, grant: WakeAuthority.Grant) {
        show(key, YIELDED)
        do {
            waitWhile(key,grant,null) { othersRecording(null) }
            waitWhile(key,grant,WakeSharing.QUIET_MS) { !othersRecording(null) }
        } while (armed(key,grant) && othersRecording(null))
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
        var frames=0
        while(true) {
            if(!armed(key,grant)) return MicEnd.Stopped
            if(synchronized(lock) { paused }) return MicEnd.Paused
            if (pauseForCall(audio.mode)) return MicEnd.Call
            if(micFirst) return MicEnd.Taken
            if(audio.isMicrophoneMute) return MicEnd.Failed
            if(Build.VERSION.SDK_INT>=29 && microphone.activeRecordingConfiguration?.isClientSilenced==true)
                return if(othersRecording(microphone.audioSessionId)) MicEnd.Taken else MicEnd.Failed
            // With ADA in front, Android silences the keyboard's microphone instead of this one.
            if(WakeSharing.checkNow(frames++,OpenAda.visible()) && othersRecording(microphone.audioSessionId,hotwords=false)) return MicEnd.Taken
            val id=microphone.routedDevice?.id
            if(id!=null) { if(route!=null && route!=id) return MicEnd.Failed; route=id }
            val count=microphone.read(pcm,0,pcm.size,AudioRecord.READ_BLOCKING)
            if(!armed(key,grant)) return MicEnd.Stopped
            if(synchronized(lock) { paused }) return MicEnd.Paused
            if (pauseForCall(audio.mode)) { pcm.fill(0); return MicEnd.Call }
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
        if (!running.get() || pauseForCall(getSystemService(AudioManager::class.java).mode) ||
            WakeAuthority.listener()?.leaseId != lease || synchronized(lock) { paused } ||
            SystemClock.elapsedRealtime() < nextCue) return
        nextCue=SystemClock.elapsedRealtime()+5000
        val localOnly = WakeAuthority.current() == null
        val locked = getSystemService(KeyguardManager::class.java).isKeyguardLocked
        val interactive = getSystemService(PowerManager::class.java).isInteractive
        if (!localOnly && interactive && !locked && OpenAda.visible()) lease?.let { detected.tryEmit(it) }
        vibrate()
        if (localOnly) { report(LOCAL_ONLY); return }
        // The time and outcome separate "not heard" from "heard, but Android did not open ADA".
        val heard = "Hello Ada detected at ${java.text.DateFormat.getTimeInstance(java.text.DateFormat.SHORT).format(java.util.Date())}"
        val action = WakeLaunchPolicy.decide(interactive, locked,
            verified = true, visible = OpenAda.visible(), mayOpen = OpenAda.allowed(this))
        // A locked phone only vibrates, so nothing waits for the unlock.
        if (action != WakeAction.Cue) WakeAuthority.current()?.takeIf { it.leaseId == lease }
            ?.let { WakeCalls.heard(WakeCall(it, SystemClock.elapsedRealtime())) }
        when (action) {
            WakeAction.Cue -> report("$heard · unlock and open ADA to continue")
            WakeAction.AlreadyOpen -> report("$heard · ADA was open")
            WakeAction.OfferTap -> { report("$heard · tap to open ADA"); offerTap() }
            WakeAction.Open -> {
                report("$heard · opening ADA")
                val started = runCatching { startActivity(OpenAda.intent(this)) }.isSuccess
                // Android drops a blocked background launch without an exception, so look at the result.
                handler.postDelayed({
                    if (key != generation || !running.get()) return@postDelayed
                    if (OpenAda.visible()) report("$heard · ADA opened")
                    else { report("$heard · Android did not open ADA"); offerTap() }
                }, if (started) OPEN_CHECK_MS else 0)
            }
        }
    }

    private fun report(message: String) {
        mutable.value = message
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification(message))
    }

    private fun vibrate() {
        @Suppress("DEPRECATION") val vibrator=getSystemService(VIBRATOR_SERVICE) as? Vibrator ?: return
        val effect=VibrationEffect.createWaveform(longArrayOf(0,120,90,120),-1)
        // Without a usage Android treats this as touch feedback and can drop it with the screen off.
        if(Build.VERSION.SDK_INT>=33) vibrator.vibrate(effect,VibrationAttributes.createForUsage(VibrationAttributes.USAGE_NOTIFICATION))
        else vibrator.vibrate(effect)
    }

    /** A short pop-up on an unlocked phone when Android does not let ADA open itself. */
    private fun offerTap() {
        val manager=getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(HEARD_CHANNEL,"Hello Ada heard",NotificationManager.IMPORTANCE_HIGH)
            .apply { setSound(null,null); enableVibration(false) })
        manager.notify(HEARD,NotificationCompat.Builder(this,HEARD_CHANNEL).setSmallIcon(R.drawable.ic_ada_notification)
            .setContentTitle("Hello Ada").setContentText("I heard you. Tap to open ADA.").setPriority(NotificationCompat.PRIORITY_HIGH)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC).setAutoCancel(true).setTimeoutAfter(15_000)
            .setContentIntent(PendingIntent.getActivity(this,HEARD,OpenAda.intent(this),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)).build())
    }

    private fun stopListening(reason: String, key: Long?=null, revokeGrant: Boolean=true, stopService: Boolean=true) {
        if(key!=null && key!=generation) return
        val previousLease = lease
        val message = if(running.get() && reason.startsWith("Not armed") && previousLease?.let { WakeAuthority.expired(it) }==true)
            UNREACHABLE else reason
        generation++; running.set(false); lease=null; micFirst=false; publicCue=null; mutable.value=message
        if (revokeGrant && previousLease != null) WakeAuthority.revokeLease(previousLease)
        guardJob?.cancel(); guardJob = null
        network?.let { callback ->
            runCatching { getSystemService(android.net.ConnectivityManager::class.java)
                .unregisterNetworkCallback(callback) }
            network = null
        }
        authJob?.cancel(); authJob=null
        synchronized(lock) { paused=false; try { record?.stop() } catch (_: Exception) { }; lock.notifyAll() }
        cpu?.let { if(it.isHeld) it.release() }; cpu=null
        VoiceAudioCoordinator.unregisterWake(this)
        if(stopService) {
            if(message in UNEXPECTED) HelloAdaOffNotice.post(this,message)
            stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(lastStartId)
        }
    }

    override fun onDestroy() {
        WakeAuthority.stopped=null
        // Already stopped: keep the reason on screen instead of replacing it with "Not armed".
        if(running.get()) stopListening("Not armed")
        auth.cancel(); super.onDestroy()
    }
}
