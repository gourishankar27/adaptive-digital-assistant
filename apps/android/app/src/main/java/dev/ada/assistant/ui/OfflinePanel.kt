package dev.ada.assistant.ui

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.SystemClock
import android.provider.AlarmClock
import androidx.compose.foundation.layout.*
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import dev.ada.assistant.data.*
import kotlinx.coroutines.delay

private fun request(seconds:Int)=Intent(AlarmClock.ACTION_SET_TIMER)
    .putExtra(AlarmClock.EXTRA_LENGTH,seconds).putExtra(AlarmClock.EXTRA_SKIP_UI,false)

@Suppress("DEPRECATION")
private fun clocks(context:Context,seconds:Int):List<ComponentName> = runCatching {
    context.packageManager.queryIntentActivities(request(seconds),PackageManager.MATCH_DEFAULT_ONLY)
        .mapNotNull { it.activityInfo?.takeIf { activity -> activity.exported && activity.enabled }
            ?.let { activity -> ComponentName(activity.packageName,activity.name) } }.distinct()
}.getOrDefault(emptyList())

@Composable fun OfflineTimer() {
    val ctx=LocalContext.current
    var expanded by remember {mutableStateOf(false)}
    var minutes by remember {mutableStateOf("5")}
    var running by remember {mutableStateOf<ForegroundTimer?>(null)}
    var remaining by remember {mutableIntStateOf(0)}
    var handler by remember(minutes) {mutableStateOf<ComponentName?>(null)}
    var notice by remember {mutableStateOf("")}
    val seconds=timerSeconds(minutes)
    LaunchedEffect(running) {
        val timer=running ?: return@LaunchedEffect
        do {
            remaining=timer.remaining(SystemClock.elapsedRealtime())
            if(remaining==0) {running=null;notice="Countdown finished.";break}
            delay(250)
        }while(true)
    }
    AdaTextButton({expanded=!expanded}){
        Text(if(running!=null) "Countdown · $remaining s" else if(expanded) "Hide timer" else "Offline timer")
    }
    if(expanded) {
        AdaHint("ADA counts only while this view stays open. No background alarm or notification. For a persistent timer, use a clock app.")
        AdaField(minutes,{minutes=it.take(5)},singleLine=true,label={Text("Minutes · 1 to 1440")})
        if(running!=null) AdaButton({running=null;notice="Countdown stopped."},Modifier.fillMaxWidth()) { Text("Stop countdown") }
        else if(seconds!=null) AdaButton({
            notice="";remaining=seconds;running=ForegroundTimer(SystemClock.elapsedRealtime(),seconds)
        },Modifier.fillMaxWidth()) {Text("Count down $minutes min in ADA")}
        if(seconds!=null) {
            val apps=remember(seconds){clocks(ctx,seconds)}
            if(apps.isEmpty()) AdaHint("No clock app offers a timer on this device.")
            apps.forEach { app ->
                AdaTextButton({handler=app}){Text("Use ${app.packageName}")}
            }
            handler?.let { app ->
                Text("Request a $seconds second timer in ${app.packageName}. It may start immediately. Check it in the receiving app.")
                AdaButton({
                    handler=null
                    notice=if(clockRequest(seconds,app in clocks(ctx,seconds),true))
                        runCatching {
                            ctx.startActivity(request(seconds).setComponent(app))
                            "Request handed to the clock. Verify the timer there."
                        }.getOrDefault("Clock unavailable. No timer verified.")
                    else "No clock available. No timer verified."
                }) { Text("Confirm timer request") }
                AdaTextButton({handler=null}) { Text("Cancel") }
            }
        }
        if(notice.isNotEmpty())AdaNotice(notice)
    }
}

@Composable fun OfflineReview(state:ChatState,vm:ChatViewModel,close:()->Unit) {
    val row=state.conversation ?: return
    val draft=state.offlineDraft
    var text by remember(row.id,draft?.request){mutableStateOf(draft?.takeIf{it.target.conversation==row.id}?.text ?: "")}
    var removing by remember(draft?.request){mutableStateOf(false)}
    val free=!state.offlineBusy && state.pending==null && !state.connecting
    AlertDialog(onDismissRequest=close,title={Text("Offline essentials")},text={
        Column(Modifier.verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            if(draft!=null && draft.target.conversation!=row.id) {
                AdaButton({close();vm.openConversation(draft.target.conversation)}) {Text("Open the chat with your saved question")}
            } else {
                AdaHint("Save one question locally for 24 hours. No memory, documents, email, calendar or actions. Only Send submits it to this chat.")
                AdaField(text,{text=it.take(8000)},label={Text("Question for this chat")},enabled=free)
                if(text.isNotEmpty() && !offlineTextAllowed(text)) AdaNotice("Use a plain question of up to 4,000 characters. Commands and approvals are unavailable.")
                if(text!=draft?.text) AdaButton({vm.editOffline(draft,text)},Modifier.fillMaxWidth(),enabled=free && offlineTextAllowed(text)) {
                    Text(if(draft==null)"Save on device" else "Save edit on device")
                }
                if(draft!=null) {
                    AdaHint("Saved on device. Expires ${java.util.Date(draft.expiresAt)}.")
                    if(text==draft.text) AdaButton({vm.sendOffline(draft);close()},Modifier.fillMaxWidth(),enabled=free) {Text("Send saved question")}
                    if(!removing) AdaTextButton({removing=true},enabled=free){ Text("Delete local draft") }
                    else {
                        SafeChatText(draft.text,links=false)
                        AdaTextButton({vm.editOffline(draft,null);close()},enabled=free){Text("Confirm deletion from this device")}
                    }
                }
                state.notice?.let {AdaNotice(it)}
            }
            OfflineTimer()
        }
    },confirmButton={AdaTextButton(close){Text("Close")}})
}
