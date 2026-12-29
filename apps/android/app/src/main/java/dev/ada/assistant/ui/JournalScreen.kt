package dev.ada.assistant.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.unit.dp
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.audio.AndroidSpeechCapture
import dev.ada.assistant.data.*
import kotlinx.coroutines.delay

@Composable
internal fun JournalScreen(controller:JournalController, scopes:List<ScopeDto>) {
    val s by controller.state.collectAsStateWithLifecycle()
    AdaFeaturePage("Journal", "Files on your laptop only. Leave this view to clear unsaved text.", AdaIcon.Journal) {
        AdaScopePicker(scopes, s.access?.scope_id, !s.busy, explanation = "Choose a scope to open its files. Tap it again to reload.",
            preview = listOf(AdaIcon.Shield to "Turn journal access on or off for that scope.", AdaIcon.Journal to "Write an entry, then review the file before it is saved.", AdaIcon.Search to "Find, edit or delete earlier entries.")) { controller.open(it) }
        if (s.busy) AdaBusy("Opening your journal")
        s.notice?.let { AdaNotice(it) }
        val a=s.access
        if(a!=null) {
            AdaAccessCard("Journal access", a.warning, a.enabled, !s.busy, "Allow journal in this scope", "Turn off journal access and keep files") { controller.access(!a.enabled) }
            if (a.enabled) key(a.scope_id,a.revision) {
                s.interrupted.forEach { repair ->
                    AdaCard("Interrupted ${repair.action}", repair.destination, AdaIcon.Alert, highlighted = true, tone = AdaTone.Caution) {
                        Text(repair.description)
                        if (!repair.blocked) AdaButton({ controller.recover(repair) }, Modifier.fillMaxWidth(), enabled=!s.busy) { Text("Confirm this recovery") }
                    }
                }
                if (s.uncertain!=null) {
                    AdaCard("Result unconfirmed", "Check once or reload this scope to inspect files. ADA will never resend a save.", AdaIcon.Alert, highlighted = true, tone = AdaTone.Caution) {
                        AdaButton(controller::check, Modifier.fillMaxWidth(), enabled=!s.busy) { Text("Check saved result") }
                    }
                } else {
                    val active = s.selected
                    AdaCard(active?.filename ?: "New entry", if (active?.reviewed == false) "Unreviewed file. Read it before approving any change." else null, AdaIcon.Journal,
                        highlighted = true, status = if (active?.reviewed == false) "Unreviewed" else null, tone = if (active?.reviewed == false) AdaTone.Caution else AdaTone.Accent) {
                        AdaField(s.day,{controller.edit(s.text,it)},label={Text("Date · YYYY-MM-DD")},enabled=!s.busy,singleLine=true)
                        AdaField(s.text,{controller.edit(it)},modifier=Modifier.fillMaxWidth().testTag("journal-text"),
                            label={Text("Your entry")},minLines=6,enabled=!s.busy)
                        JournalDictation(controller,s)
                        s.cleaning?.let { draft ->
                            AdaCallout(draft.diff.ifEmpty { "No changes" }, icon = AdaIcon.Review)
                            Text(draft.text)
                            AdaTextButton({controller.edit(draft.text,label="edited")}) { Text("Use edited text") }
                        }
                        AdaButton({controller.preview(if (active==null) "create" else "edit")}, Modifier.fillMaxWidth(),
                            enabled=!s.busy && s.text.isNotBlank()) { Text("Review file") }
                        AdaActions {
                            AdaTextButton(controller::clean,enabled=s.text.isNotBlank() && !s.busy) { Text("Preview cleanup") }
                            if (active!=null) AdaTextButton({controller.preview("delete")},enabled=!s.busy) { Text("Review deletion") }
                            AdaTextButton(controller::cancel,enabled=!s.busy) { Text("Clear draft and selection") }
                        }
                    }
                    s.plan?.let { plan ->
                        val action=s.change?.action.orEmpty()
                        val secure=s.change?.`protected`==true
                        var pass by remember(plan) { mutableStateOf("") }
                        AdaCard("Review · $action", plan.destination, AdaIcon.Review, highlighted = true,
                            tone = if (plan.conflict || action == "delete") AdaTone.Caution else AdaTone.Accent) {
                            Text(when {
                                plan.conflict -> "The file changed. Reload the entry and compare before editing."
                                action=="delete" -> "Delete this local file. Exported copies remain."
                                plan.overwrite -> "Replace this version."
                                else -> "Create a new file."
                            })
                            AdaCallout(plan.warning)
                            plan.files.forEach { AdaHint("${it.day} · ${it.filename}") }
                            if (plan.diff.isNotBlank()) AdaHint(plan.diff)
                            if (plan.content.isNotEmpty()) Text(plan.content)
                            if(secure) AdaField(pass,{pass=it.take(256)},
                                label={Text("Transport passphrase · at least 16 characters")},
                                visualTransformation=PasswordVisualTransformation(),
                                keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
                            AdaButton({controller.confirm(plan,pass.takeIf { secure });pass=""}, Modifier.fillMaxWidth(),
                                enabled=!s.busy && !plan.conflict && (!secure || pass.length>=16)) {
                                Text(when(action) { "delete"->"Delete file"; "export"->"Write export"; else->"Save file" })
                            }
                            AdaTextButton({controller.edit(s.text)}) { Text("Cancel review") }
                        }
                    }
                    var query by remember { mutableStateOf("") }
                    var from by remember { mutableStateOf("") }
                    var to by remember { mutableStateOf("") }
                    AdaCard("Local entries", "Search the files in this scope.", AdaIcon.Search) {
                        AdaField(query,{query=it.take(160)},label={Text("Find in files")},singleLine=true)
                        Row(horizontalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
                            AdaField(from,{from=it.take(10)},Modifier.weight(1f),label={Text("From · YYYY-MM-DD")},singleLine=true)
                            AdaField(to,{to=it.take(10)},Modifier.weight(1f),label={Text("Through · YYYY-MM-DD")},singleLine=true)
                        }
                        AdaOutlinedButton({controller.search(JournalSearch(query,from.ifBlank { null },to.ifBlank { null }))}, Modifier.fillMaxWidth(),
                            enabled=!s.busy) { Text("Search") }
                        s.page?.let { page ->
                            if (page.invalid>0) AdaCallout("${page.invalid} unreadable or duplicate entries. Resolve them on the laptop.", tone = AdaTone.Caution, icon = AdaIcon.Alert)
                            if (page.items.isEmpty()) AdaHint("No entries here yet.")
                        }
                    }
                    s.page?.let { page ->
                        page.items.forEach { row ->
                            AdaCard(row.day, row.filename, AdaIcon.Journal, highlighted = active?.entry_id == row.entry_id, status = if (row.reviewed) null else "Unreviewed", tone = if (row.reviewed) AdaTone.Accent else AdaTone.Caution) {
                                AdaToggle(row.entry_id in s.export,"Include in export",{controller.toggleExport(row.entry_id)})
                                AdaOutlinedButton({controller.select(row.entry_id)},enabled=!s.busy) { Text("Open") }
                            }
                        }
                        AdaActions {
                            if(s.search.offset>0) AdaTextButton({controller.search(s.search.copy(offset=s.search.offset-30))}) { Text("Previous entries") }
                            if(page.more) AdaTextButton({controller.search(s.search.copy(offset=s.search.offset+30))}) { Text("More entries") }
                        }
                    }
                    if (s.export.isNotEmpty()) AdaCard("Export ${s.export.size} selected", "Review the selected dates and destination above before writing.", AdaIcon.Sources) {
                        AdaActions {
                            AdaOutlinedButton({controller.preview("export")}) { Text("Review readable ZIP") }
                            AdaOutlinedButton({controller.preview("export",true)}) { Text("Review encrypted package") }
                        }
                    }
                    AdaTextButton(controller::pending, enabled=!s.busy) { Text("Check for interrupted writes") }
                }
            }
        }
    }
}

@Composable
private fun JournalDictation(controller:JournalController,s:JournalState) {
    val context=LocalContext.current
    val capture=remember(context) { AndroidSpeechCapture(context) }
    var recording by remember { mutableStateOf(false) }
    var notice by remember { mutableStateOf("") }
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        notice=if(granted) "Tap again to dictate." else "Microphone unavailable. Type instead."
    }
    DisposableEffect(capture) { onDispose { capture.close() } }
    LaunchedEffect(recording) { if (recording) { delay(60000); capture.stop() } }
    LaunchedEffect(s.busy,s.text,s.selected) {
        if(recording) { capture.cancel(); recording=false }
    }
    AdaOutlinedButton({
        when {
            recording -> capture.stop()
            ContextCompat.checkSelfPermission(context,Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED ->
                permission.launch(Manifest.permission.RECORD_AUDIO)
            else -> {
                recording=true
                notice="Listening locally. Review your words before saving."
                capture.start("en-US",object:CaptureListener {
                    override fun ready()=Unit
                    override fun ended() { notice="Finishing local dictation…" }
                    override fun failed(code:String) { recording=false; notice="Dictation unavailable. Type instead." }
                    override fun result(text:String) {
                        recording=false
                        controller.edit((s.text+" "+text).trim(),label="reviewed_dictation")
                        notice="Check the transcription. Nothing has been saved."
                    }
                })
            }
        }
    },enabled=!s.busy) { AdaIconGlyph(if(recording) AdaIcon.Stop else AdaIcon.Microphone, Modifier.size(20.dp)); Text(if(recording) "Finish dictation" else "Dictate on this phone", Modifier.padding(start = AdaSpacing.small)) }
    if (recording) AdaTextButton({capture.cancel();recording=false;notice=""}) { Text("Cancel dictation") }
    if(notice.isNotBlank()) AdaHint(notice)
}
