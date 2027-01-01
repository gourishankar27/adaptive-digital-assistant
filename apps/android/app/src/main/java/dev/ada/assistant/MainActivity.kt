package dev.ada.assistant

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.SideEffect
import dev.ada.assistant.data.HttpAdaApi
import dev.ada.assistant.data.AndroidSessionStore
import dev.ada.assistant.ui.ChatViewModel
import dev.ada.assistant.ui.ChatApp
import dev.ada.assistant.ui.HelloAdaAutoArm
import dev.ada.assistant.ui.AdaTheme
import dev.ada.assistant.ui.AdaAppFrame
import dev.ada.assistant.ui.AppearancePreferences
import dev.ada.assistant.ui.AppearanceSettingsDialog
import androidx.activity.SystemBarStyle
import androidx.compose.ui.platform.LocalFocusManager

class MainActivity : ComponentActivity() {
    private var chatModel: ChatViewModel? = null
    /** A reminder notification was tapped. It only chooses the screen; sign-in checks still come first. */
    private val remindersAsked = mutableStateOf(false)
    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        if (intent.action == dev.ada.assistant.ui.ReminderNotices.OPEN) remindersAsked.value = true
    }
    private val screenOff = object : android.content.BroadcastReceiver() {
        override fun onReceive(context:android.content.Context, intent:android.content.Intent) {
            if (intent.action != android.content.Intent.ACTION_SCREEN_OFF) return
            dev.ada.assistant.audio.WakeCalls.clear() // Nothing said before a lock waits for the unlock.
            chatModel?.closeLibrary()
        }
    }
    override fun onResume() {
        super.onResume()
        if (getSystemService(android.app.KeyguardManager::class.java)?.isDeviceLocked != false) chatModel?.closeLibrary()
        chatModel?.libraryVisible?.value=true
        chatModel?.voice?.observeForeground(true)
    }
    override fun onPause() {
        chatModel?.libraryVisible?.value=false
        chatModel?.voice?.observeForeground(false)
        super.onPause()
    }
    override fun onDestroy() {
        unregisterReceiver(screenOff)
        chatModel?.voice?.detachAudio()
        super.onDestroy()
    }
    private var networkObserver: android.net.ConnectivityManager.NetworkCallback? = null

    override fun onStart() {
        super.onStart()
        chatModel?.observeForeground(true)
        val manager = getSystemService(android.net.ConnectivityManager::class.java) ?: return
        val callback = object : android.net.ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: android.net.Network) {
                val active = this
                runOnUiThread { if (networkObserver === active) chatModel?.connectionAvailable() }
            }
        }
        // Transitions only. No network names, addresses, SSIDs or location are collected.
        runCatching { manager.registerDefaultNetworkCallback(callback) }
            .onSuccess { networkObserver = callback }
    }

    override fun onStop() {
        networkObserver?.let { callback ->
            networkObserver = null
            runCatching { getSystemService(android.net.ConnectivityManager::class.java)?.unregisterNetworkCallback(callback) }
        }
        chatModel?.voice?.permissionHostStopped()
        chatModel?.observeForeground(false)
        super.onStop()
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        val initial = AppearancePreferences(applicationContext).load()
        val systemDark = resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK == android.content.res.Configuration.UI_MODE_NIGHT_YES
        setTheme(if (initial.effectiveDark(systemDark)) R.style.Theme_Ada else R.style.Theme_Ada_Light)
        super.onCreate(savedInstanceState)
        androidx.core.content.ContextCompat.registerReceiver(this, screenOff,
            android.content.IntentFilter(android.content.Intent.ACTION_SCREEN_OFF),
            androidx.core.content.ContextCompat.RECEIVER_NOT_EXPORTED)
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        val initialBars = if (initial.effectiveDark(systemDark)) SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
            else SystemBarStyle.light(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = initialBars, navigationBarStyle = initialBars)
        val viewModel = ViewModelProvider(this, object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                ChatViewModel(HttpAdaApi(), AndroidSessionStore(applicationContext), BuildConfig.DEBUG, voiceClock = android.os.SystemClock::elapsedRealtime, edgePlatform = dev.ada.assistant.edge.EdgePlatform(applicationContext))
                    .also { it.restore() } as T
        })[ChatViewModel::class.java]
        chatModel = viewModel
        if (savedInstanceState == null && intent?.action == dev.ada.assistant.ui.ReminderNotices.OPEN) remindersAsked.value = true
        val speech=dev.ada.assistant.audio.PrivateSpeechStack(this)
        viewModel.voice.attachRuntime(speech.runtime)
        dev.ada.assistant.audio.WakePreference(applicationContext).let { saved -> viewModel.voice.rememberLaptop(saved.laptopVoice) { saved.laptopVoice = it } }
        viewModel.voice.attachAudio(speech.capture,speech.playback)
        setContent {
            val preferences = remember { AppearancePreferences(applicationContext) }
            var appearance by remember { mutableStateOf(preferences.load()) }
            var settingsOpen by rememberSaveable { mutableStateOf(false) }
            val focus = LocalFocusManager.current
            val dark = appearance.effectiveDark(androidx.compose.foundation.isSystemInDarkTheme())
            SideEffect {
                val barStyle = if (dark) SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
                    else SystemBarStyle.light(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT)
                enableEdgeToEdge(statusBarStyle = barStyle, navigationBarStyle = barStyle)
            }
            HelloAdaAutoArm(viewModel)
            dev.ada.assistant.ui.HelloAdaConversation(viewModel)
            dev.ada.assistant.ui.SpokenReplies(viewModel)
            dev.ada.assistant.ui.ReminderNoticeUpdates(viewModel, remindersAsked.value) { remindersAsked.value = false }
            AdaTheme(palette = appearance.palette, dark = dark, reduceMotion = appearance.reduceMotion) {
                AdaAppFrame {
                        ChatApp(viewModel) {
                            focus.clearFocus()
                            viewModel.voice.observeForeground(false)
                            settingsOpen = true
                        }
                }
                if (settingsOpen) AppearanceSettingsDialog(appearance, change = {
                    preferences.save(it)
                    appearance = it
                }, close = { settingsOpen = false; viewModel.voice.observeForeground(true) })
            }
        }
    }
}
