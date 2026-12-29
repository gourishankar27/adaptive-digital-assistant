package dev.ada.assistant.ui

import android.Manifest
import android.app.KeyguardManager
import android.content.Context
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build
import android.os.SystemClock
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.audio.AndroidSpeechPlayback
import dev.ada.assistant.audio.VoiceAudioCoordinator
import dev.ada.assistant.audio.speechAudioAttributes
import dev.ada.assistant.data.ModeChoice
import kotlinx.coroutines.*

internal fun privateRoute(c:Context):Int?=runCatching {
    if(Build.VERSION.SDK_INT<33 || c.getSystemService(KeyguardManager::class.java)?.isDeviceLocked!=false)return null
    val audio=c.getSystemService(AudioManager::class.java)?:return null
    if(audio.mode!=AudioManager.MODE_NORMAL || audio.ringerMode!=AudioManager.RINGER_MODE_NORMAL ||
        audio.getStreamVolume(AudioManager.STREAM_MUSIC)<=0)return null
    audio.getAudioDevicesForAttributes(speechAudioAttributes()).singleOrNull()?.takeIf{
        it.type in setOf(AudioDeviceInfo.TYPE_WIRED_HEADSET,AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
            AudioDeviceInfo.TYPE_USB_HEADSET,AudioDeviceInfo.TYPE_BLE_HEADSET,AudioDeviceInfo.TYPE_BLUETOOTH_A2DP)
    }?.id
}.getOrNull()

/** An intentional declaration only lasts on this resumed, idle screen. No automatic listening. */
@Composable internal fun Opener(controller:ModeController,m:ModeChoice?,active:Boolean,idle:Boolean){
    val context=LocalContext.current.applicationContext
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val current by rememberUpdatedState(idle)
    LaunchedEffect(controller,m?.scope_id,m?.revision,active,lifecycle){
        if(active && m!=null && m.enabled && m.speech && m.effective=="home" && !m.paused){
            lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED){
                val speaker=AndroidSpeechPlayback(context)
                var playing=false
                var offline:String?=null
                try {
                    speaker.initialize{voices->offline=voices.firstOrNull{it.language.startsWith("en")}?.id}
                    delay(2000)
                    while(isActive && active){
                        val route=privateRoute(context)
                        val voice=offline
                        fun safe()=current && isActive && route!=null && route==privateRoute(context)
                        fun ready()=safe() && !VoiceAudioCoordinator.busy() &&
                            context.getSystemService(AudioManager::class.java)?.isMusicActive==false
                        if(voice!=null && ready()){
                            controller.opportunity(m,::ready) {
                                if(ready()){
                                    playing=true
                                    speaker.play(NEUTRAL,voice,1f){playing=false}
                                }
                            }
                        }
                        repeat(80){
                            delay(100)
                            if(playing && (!safe() || !controller.state.value.canSpeak(SystemClock.elapsedRealtime()))){
                                speaker.stop()
                                playing=false
                            }
                        }
                    }
                } finally {speaker.close()}
            }
        }
    }
}

@Composable internal fun QuietOptions(m:ModeChoice,owner:AccountSummary){
    val context=LocalContext.current.applicationContext
    val tasks=rememberCoroutineScope()
    var on by remember { mutableStateOf(QuietNotices.scheduled(context)) }
    var detail by remember { mutableStateOf("") }
    fun start(){
        tasks.launch {
            on=runCatching{QuietNotices.start(context,owner,m)}.getOrDefault(false)
            detail=if(on)"Generic notices enabled for this scope until reboot." else "Not enabled. Check access and the quiet channel."
        }
    }
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){ granted->
        if(granted)start() else detail="Denied. Check the inbox here."
    }
    AdaTextButton({
        if(on){QuietNotices.stop(context);on=false;detail="Off on this device."}
        else if(Build.VERSION.SDK_INT>=33)permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        else start()
    },enabled=on || m.notices){
        Text(if(on)"Stop notices on this device" else "Enable quiet checks on this device")
    }
    if(detail.isNotEmpty())Text(detail)
}

@Composable internal fun ForegroundNotices(m:ModeChoice?,enabled:Boolean){
    val context=LocalContext.current.applicationContext
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle,enabled,m?.scope_id,m?.revision){
        if(enabled && m!=null && m.enabled && m.notices && !m.paused){
            lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED){
                while(isActive){
                    if(QuietNotices.scheduled(context))runCatching {
                        withContext(Dispatchers.IO){ QuietNotices.poll(context,m.scope_id) }
                    }
                    delay(30000)
                }
            }
        }
    }
}
