package dev.ada.assistant.ui

import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneOffset
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

private fun whenLocal(time:Long?,minutes:Int?=null)=time?.let {
    Instant.ofEpochMilli(it).atOffset(ZoneOffset.ofTotalSeconds((minutes ?: 0)*60)).toString()
} ?: "unknown"

private fun describeReading(source:String,r:SensorReading):String {
    if(r.deleted)return "Source removed ${r.external_id}. Confirm removing ADA’s copy."
    val times="${whenLocal(r.start,r.offset)} to ${whenLocal(r.end,r.end_offset)}"
    return when(source){
        "sleep"->"Sleep interval · $times · ${((r.end ?: 0)-(r.start ?: 0))/60000} min"
        "steps"->"${r.value} steps · $times"
        "heart"->"Mean ${r.value} bpm · ${r.sample_count} samples · $times"
        "listening"->"${r.title} by ${r.artist} · ${r.input_kind} · ${r.played_ms} ms · $times"
        else->"Unknown"
    }+" · ${r.quality}"
}

@Composable fun ObservationScreen(ctrl:ObservationController,scopes:List<ScopeDto>,allowAuto:Boolean) {
    val s by ctrl.state.collectAsStateWithLifecycle()
    AdaFeaturePage("Health and listening","Optional sources, each reviewed by you. This view stays out of chat.",AdaIcon.Pulse) {
        AdaSourcePicker(scopes,sensorSources.toList(),s.access?.scope_id,s.access?.source,!s.busy,{ctrl.clear()},"Choose a source",preview = listOf(AdaIcon.Pulse to "Pick sleep, steps, heart rate or local listening.", AdaIcon.Shield to "Allow each source on its own.", AdaIcon.Review to "See, correct or delete what ADA keeps.")){area,source->ctrl.open(area,source)}
        s.notice?.let{AdaNotice(it)}
        if(s.busy)AdaBusy("Checking this source")
        val a=s.access
        if(a!=null)key(a.scope_id,a.source,a.revision){
            SensorOptions(ctrl,s,a,allowAuto)
            s.timeline?.let{ timeline->
                AdaCard("What ADA has",if(timeline.stale)"Missing or stale data. No conclusion about progress." else null,AdaIcon.Timeline,
                    status=if(timeline.stale)"Stale" else null,tone=if(timeline.stale)AdaTone.Caution else AdaTone.Accent){
                    AdaFact("Days with data",timeline.coverage.toString())
                    AdaFact("Missing",timeline.missing_days.toString())
                    AdaFact("Overlaps",timeline.overlaps.toString())
                    if(a.source=="sleep"){
                        AdaFact("Recorded sleep","${timeline.sleep_ms/60000} minutes")
                        AdaHint("Sleep end may differ from waking or leaving bed.")
                    }
                    if(a.source=="steps"){
                        AdaFact("Steps",timeline.steps.toString())
                        AdaHint("Overlapping intervals count once using the largest count.")
                    }
                    if(a.source=="listening"){
                        AdaFact("Observed minimum","${timeline.played_ms} ms")
                        AdaFact("Exact matches",timeline.matched.toString())
                        AdaFact("Uncertain overlaps",timeline.uncertain.toString())
                        AdaFact("Last observed on this page",whenLocal(timeline.items.firstOrNull()?.item?.end))
                        AdaHint("Only the longest play in an overlap group counts.")
                    }
                }
                timeline.items.forEach{ row->
                    key(row.record_id,row.revision){ReadingCard(row,ctrl,s.busy,a.enabled)}
                }
                timeline.next_offset?.let { offset->
                    AdaOutlinedButton({s.query?.let {ctrl.search(it.copy(offset=offset))}},Modifier.fillMaxWidth()){Text("More records")}
                }
            }
            AdaTextButton({
                val end=System.currentTimeMillis()
                ctrl.search(SensorQuery(end-365*OBS_DAY,end,manage=true))
            },enabled=!s.busy){Text("Manage retained copies from all origins · past year")}
            s.query?.takeIf{it.manage && it.start>0}?.let{ q->
                AdaHint("From ${whenLocal(q.start)} to ${whenLocal(q.end)}")
                AdaTextButton({ctrl.search(SensorQuery(maxOf(0L,q.start-362*OBS_DAY),q.start+2*OBS_DAY,manage=true))},enabled=!s.busy){Text("Earlier records · includes two-day boundary")}
            }
        }
    }
}

@Composable private fun SensorOptions(ctrl:ObservationController,s:SensorState,a:SensorAccess,allowAuto:Boolean){
    var origin by remember {mutableStateOf(if(a.source=="listening")LOCAL_PLAYER else a.origin.orEmpty())}
    var automatic by remember {mutableStateOf(false)}
    val name=sensorSources.getValue(a.source)
    if(!a.enabled)AdaCard(name,a.warning,AdaIcon.Shield,status="Off",tone=AdaTone.Quiet){
        if(a.source=="listening") AdaHint("Allow only ADA’s local test player and invented archive.") else {
            AdaField(origin,{origin=it.take(151)},label={Text("Approved source app package")},singleLine=true)
            AdaHint("Use the exact source package shown by your provider. Access covers this type only.")
        }
        if(allowAuto)AdaToggle(automatic,"Store foreground imports without individual review",{automatic=it})
        AdaButton({ctrl.consent(true,origin,automatic)},Modifier.fillMaxWidth(),enabled=!s.busy && origin.isNotBlank()){Text("Allow this source")}
    } else {
        AdaCard(name,a.warning,AdaIcon.Shield,status="On",tone=AdaTone.Success){
            AdaFact("Source",a.origin.orEmpty())
            AdaFact("Last page saved",whenLocal(a.last_sync))
            AdaHint(if(a.automatic)"Automatic foreground intake on" else "Review every item")
            AdaTextButton({ctrl.consent(false,a.origin.orEmpty(),false)},enabled=!s.busy){Text("Turn off and forget cursor")}
        }
        if(a.source=="listening")LocalPlayerPanel(ctrl,a,s) else HealthPanel(ctrl,a,s)
    }
}

@Composable private fun HealthPanel(ctrl:ObservationController,a:SensorAccess,s:SensorState){
    val ctx=LocalContext.current
    val scope=rememberCoroutineScope()
    var notice by remember {mutableStateOf("")}
    var loading by remember {mutableStateOf(false)}
    val ask=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        notice=if(it)"Permission granted. Reopen the source and choose Read." else "Permission denied. Nothing collected."
    }
    fun permitted()=canReadHealth(ctx,a.source)
    fun read(restart:Boolean) {
        if(loading || !permitted() || Build.VERSION.SDK_INT<34)return
        loading=true;notice=""
        scope.launch {
            try {
                if(Build.VERSION.SDK_INT>=34){
                    val page=DeviceHealth(ctx).read(a,restart)
                    if(permitted())ctrl.stage(a,page,::permitted)
                }
            }catch(e:CancellationException){throw e}
            catch(_:Exception){notice="Health Connect unavailable or cursor expired. Check permissions, then restart the seven-day read. Check retained copies for missed removals."}
            finally {loading=false}
        }
    }
    if(Build.VERSION.SDK_INT<34) AdaHint("Requires Android 14 or later with Health Connect.")
    else if(!permitted()) AdaButton({ask.launch(sensorPermission(a.source))},Modifier.fillMaxWidth()){Text("Request Health Connect access")}
    else if(s.page==null){
        AdaButton({read(false)},Modifier.fillMaxWidth(),enabled=!loading && !s.busy){Text("Read next page · last seven days")}
        if(a.next_cursor!=null) AdaTextButton({read(true)},enabled=!loading && !s.busy){Text("Restart seven-day read")}
    }
    if(loading)AdaBusy("Reading Health Connect")
    if(notice.isNotBlank()) AdaNotice(notice)
    ReviewSensorPage(ctrl,s,a,::permitted)
}

@Composable internal fun ReviewSensorPage(ctrl:ObservationController,s:SensorState,a:SensorAccess,permitted:()->Boolean){
    s.page?.let { page ->
        var backfill by remember(page) {mutableStateOf(false)}
        AdaCard("Review this page","Review each item before committing the page to your laptop. Skipping a page leaves the cursor unchanged.",AdaIcon.Review,
            highlighted=true,status="${s.checked.size} of ${page.rows.size}"){
            page.rows.forEach {r->
                AdaToggle(r.external_id in s.checked,describeReading(a.source,r),{ctrl.review(r,it)},enabled=!s.busy)
                if(!r.deleted) AdaTextButton({ctrl.skip(r)},enabled=!s.busy){Text("Skip this item without saving")}
            }
            if(page.rows.isEmpty())AdaHint("No matching entries. Save the cursor to continue.")
            AdaToggle(backfill,"Also allow restoring these exact items after a previous deletion",{backfill=it},enabled=!s.busy)
            AdaButton({ctrl.commit(backfill,permitted)},Modifier.fillMaxWidth(),enabled=!s.busy && s.checked.size==page.rows.size){Text("Confirm selected page")}
            AdaTextButton(ctrl::discard,enabled=!s.busy){Text("Discard page")}
        }
    }
}

@Composable private fun ReadingCard(row:SensorObservation,ctrl:ObservationController,busy:Boolean,on:Boolean) {
    var deleting by remember {mutableStateOf(false)}
    var reported by remember {mutableStateOf("")}
    AdaCard(describeReading(row.source,row.item),"${row.origin} · received ${whenLocal(row.received_at)} · "+if(row.automatic)"automatic" else "reviewed",
        if(row.source=="listening")AdaIcon.Music else if(row.source=="sleep")AdaIcon.Moon else AdaIcon.Pulse){
        if(row.source=="sleep" && on){
            row.correction?.let {
                AdaFact("Reported wake",whenLocal(it.wake))
                AdaFact("Left bed",whenLocal(it.out_of_bed))
                AdaFact("Alarm",whenLocal(it.alarm))
            }
            AdaField(reported,{reported=it.take(40)},singleLine=true,label={Text("Reported time · ISO with UTC offset")})
            val t=runCatching{OffsetDateTime.parse(reported).toInstant().toEpochMilli()}.getOrNull()
            if(t!=null){
                AdaHint("Replace this record’s report with ${whenLocal(t)} for the selected event.")
                AdaActions{
                    AdaOutlinedButton({ctrl.change(row,SensorCorrection(wake=t))},enabled=!busy){Text("Confirm wake time")}
                    AdaOutlinedButton({ctrl.change(row,SensorCorrection(out_of_bed=t))},enabled=!busy){Text("Confirm left bed")}
                    AdaOutlinedButton({ctrl.change(row,SensorCorrection(alarm=t))},enabled=!busy){Text("Confirm alarm response")}
                }
            }
        }
        if(row.source=="listening"){
            val correction=row.correction
            if(correction!=null)AdaHint("Reported · ${correction.title} by ${correction.artist}")
            if(on){
                var title by remember{mutableStateOf((correction?.title ?: row.item.title).orEmpty())}
                var artist by remember{mutableStateOf((correction?.artist ?: row.item.artist).orEmpty())}
                AdaField(title,{title=it.take(120)},singleLine=true,label={Text("Corrected title")})
                AdaField(artist,{artist=it.take(120)},singleLine=true,label={Text("Corrected artist")})
                AdaTextButton({ctrl.change(row,SensorCorrection(title=title,artist=artist))},
                    enabled=!busy && title.isNotBlank() && artist.isNotBlank()){Text("Confirm corrected labels")}
            }
        }
        if(!deleting)AdaTextButton({deleting=true},enabled=!busy){Text("Delete from ADA")}
        else {
            AdaCallout("Remove this record and any correction from ADA? The original provider is unchanged.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
            AdaActions{
                AdaButton({ctrl.change(row,null)},enabled=!busy){Text("Confirm deletion")}
                AdaTextButton({deleting=false}){Text("Keep")}
            }
        }
    }
}
