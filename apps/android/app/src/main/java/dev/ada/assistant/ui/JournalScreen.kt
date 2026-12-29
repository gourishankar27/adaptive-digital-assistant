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
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
        FeatureHeading(Feature.Journal, "Journal")
        Text("Only on your laptop. Leave this view to clear unsaved text. Choose a scope to open its files.")
        if (scopes.isEmpty()) Text("Open a conversation or create a project to choose a scope.")
        scopes.forEach { scope ->
            AdaTextButton({ controller.open(scope.id) },enabled=!s.busy) {
                Text(if(s.access?.scope_id==scope.id) "Reload ${scope.name}" else scope.name)
            }
        }
        if (s.busy) LinearProgressIndicator()
        s.notice?.let { Text(it) }
        val a=s.access
        if(a!=null) {
            Text(a.warning)
            AdaTextButton({controller.access(!a.enabled)},enabled=!s.busy) {
                Text(if(a.enabled) "Turn off journal access and keep files" else "Allow journal in this scope")
            }
            if (a.enabled) key(a.scope_id,a.revision) {
                AdaTextButton(controller::pending, enabled=!s.busy) { Text("Check for interrupted writes") }
                s.interrupted.forEach { repair ->
                    Text("${repair.action} · ${repair.destination}")
                    Text(repair.description)
                    if (!repair.blocked) AdaButton({ controller.recover(repair) },enabled=!s.busy) { Text("Confirm this recovery") }
                }
                if (s.uncertain!=null) {
                    Text("Result unconfirmed. Check once or reload this scope to inspect files. ADA will never resend a save.")
                    AdaButton(controller::check,enabled=!s.busy) { Text("Check saved result") }
                } else {
                    val active = s.selected
                    AdaSectionHeading(active?.filename ?: "New entry")
                    if (active?.reviewed == false) Text("Unreviewed file. Read it before approving any change.")
                    OutlinedTextField(s.day,{controller.edit(s.text,it)},label={Text("Date · YYYY-MM-DD")},enabled=!s.busy)
                    OutlinedTextField(s.text,{controller.edit(it)},modifier=Modifier.fillMaxWidth().testTag("journal-text"),
                        label={Text("Your entry")},minLines=4,enabled=!s.busy)
                    JournalDictation(controller,s)
                    AdaTextButton(controller::clean,enabled=s.text.isNotBlank() && !s.busy) { Text("Preview cleanup") }
                    s.cleaning?.let { draft ->
                        Text(draft.diff.ifEmpty { "No changes" })
                        Text(draft.text)
                        AdaTextButton({controller.edit(draft.text,label="edited")}) { Text("Use edited text") }
                    }
                    AdaButton({controller.preview(if (active==null) "create" else "edit")},
                        enabled=!s.busy && s.text.isNotBlank()) { Text("Review file") }
                    if (active!=null) AdaTextButton({controller.preview("delete")},enabled=!s.busy) { Text("Review deletion") }
                    AdaTextButton(controller::cancel,enabled=!s.busy) { Text("Clear draft and selection") }
                    s.plan?.let { plan ->
                        val action=s.change?.action.orEmpty()
                        val secure=s.change?.`protected`==true
                        var pass by remember(plan) { mutableStateOf("") }
                        AdaSectionHeading("Review · $action")
                        Text(plan.destination)
                        Text(when {
                            plan.conflict -> "The file changed. Reload the entry and compare before editing."
                            action=="delete" -> "Delete this local file. Exported copies remain."
                            plan.overwrite -> "Replace this version."
                            else -> "Create a new file."
                        })
                        Text(plan.warning)
                        plan.files.forEach { Text("${it.day} · ${it.filename}") }
                        if (plan.diff.isNotBlank()) Text(plan.diff)
                        if (plan.content.isNotEmpty()) Text(plan.content)
                        if(secure) OutlinedTextField(pass,{pass=it.take(256)},
                            label={Text("Transport passphrase · at least 16 characters")},
                            visualTransformation=PasswordVisualTransformation(),
                            keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
                        AdaButton({controller.confirm(plan,pass.takeIf { secure });pass=""},
                            enabled=!s.busy && !plan.conflict && (!secure || pass.length>=16)) {
                            Text(when(action) { "delete"->"Delete file"; "export"->"Write export"; else->"Save file" })
                        }
                        AdaTextButton({controller.edit(s.text)}) { Text("Cancel review") }
                    }
                    AdaSectionHeading("Local entries")
                    var query by remember { mutableStateOf("") }
                    var from by remember { mutableStateOf("") }
                    var to by remember { mutableStateOf("") }
                    OutlinedTextField(query,{query=it.take(160)},label={Text("Find in files")})
                    OutlinedTextField(from,{from=it.take(10)},label={Text("From · YYYY-MM-DD")})
                    OutlinedTextField(to,{to=it.take(10)},label={Text("Through · YYYY-MM-DD")})
                    AdaTextButton({controller.search(JournalSearch(query,from.ifBlank { null },to.ifBlank { null }))},
                        enabled=!s.busy) { Text("Search") }
                    s.page?.let { page ->
                        if (page.invalid>0) Text("${page.invalid} unreadable or duplicate entries. Resolve them on the laptop.")
                        page.items.forEach { row ->
                            AdaTextButton({controller.select(row.entry_id)},enabled=!s.busy) {
                                Text("${row.day} · ${row.filename}" + if(row.reviewed) "" else " · unreviewed")
                            }
                            AdaToggle(row.entry_id in s.export,"Include in export",{controller.toggleExport(row.entry_id)})
                        }
                        if(s.search.offset>0) AdaTextButton({controller.search(s.search.copy(offset=s.search.offset-30))}) { Text("Previous entries") }
                        if(page.more) AdaTextButton({controller.search(s.search.copy(offset=s.search.offset+30))}) { Text("More entries") }
                    }
                    if (s.export.isNotEmpty()) {
                        Text("Review the selected dates and destination above before writing.")
                        AdaTextButton({controller.preview("export")}) { Text("Review readable ZIP") }
                        AdaTextButton({controller.preview("export",true)}) { Text("Review encrypted package") }
                    }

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
    AdaTextButton({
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
    },enabled=!s.busy) { Text(if(recording) "Finish dictation" else "Dictate on this phone") }
    if (recording) AdaTextButton({capture.cancel();recording=false;notice=""}) { Text("Cancel dictation") }
    if(notice.isNotBlank()) Text(notice)
}
