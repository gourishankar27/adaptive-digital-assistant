package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.*
import java.time.Instant

@Composable
fun PrivateHistoryScreen(controller:PrivateHistoryController,scopes:List<ScopeDto>) {
    val state by controller.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AdaSpacing.medium),
        verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)) {
        FeatureHeading(Feature.History, "Private history")
        Text("Choose a source and a scope. Sharing a note here never sends it to chat.")
        scopes.forEach { scope ->
            Text(scope.name)
            recordSources.forEach { (id,name) ->
                AdaTextButton({controller.open(scope.id,id)},enabled=!state.busy){Text(name)}
            }
        }
        state.notice?.let { Text(it) }
        if(state.busy) LinearProgressIndicator()
        val a=state.access
        if(a!=null) {
            key(a.scope_id,a.source,a.revision) {
                AdaSectionHeading(recordSources.getValue(a.source))
                Text(a.warning)
                var days by remember { mutableStateOf(a.retention_days?.toString().orEmpty()) }
                OutlinedTextField(days,{days=it.filter(Char::isDigit).take(5)},label={Text("Days for new notes · blank until erased")})
                AdaTextButton({controller.consent(true,days.toIntOrNull())},enabled=!state.busy &&
                    (days.isEmpty() || (days.toIntOrNull() ?: 0) in 1..36500)){
                    Text(if(a.enabled) "Apply retention to new notes" else "Enable this source")
                }
                AdaTextButton({controller.cleanup()}, enabled=!state.busy) { Text("Check pending file cleanup") }
                state.pending.forEach { work ->
                    AdaTextButton({ controller.cleanup(work) }, enabled=!state.busy) { Text("Retry verified cleanup · ${work.pending_files} files") }
                }
                AdaTextButton({controller.reviewErase("source")},enabled=!state.busy) {Text("Review removal of this source’s records")}
                AdaTextButton({controller.reviewErase("expired")},enabled=!state.busy) {Text("Review removal of expired records")}
                val plan=state.erase
                val selection=state.erasing
                if(plan!=null && selection!=null) {
                    AdaSectionHeading("Review removal · ${plan.affected} records including receipts")
                    if(plan.aliases.isNotEmpty()) Text(plan.aliases.joinToString())
                    plan.matches.forEach { match -> Text("${match.source} · ${match.title}") }
                    plan.files.forEach { Text("Remove file · $it") }
                    plan.exclusions.forEach { Text("Outside this deletion · $it") }
                    plan.ambiguous.forEach { match ->
                        Text("Possible match only · ${match.title}")
                        AdaTextButton({controller.reviewErase(selection.target,selection.target_id,selection.include+match.id)}) {
                            Text("Include this in a new preview")
                        }
                    }
                    if(plan.review_required.isNotEmpty()) {
                        Text("Mixed-person information. Cancel to edit it first, or explicitly review deleting these records too.")
                        AdaTextButton({controller.reviewErase(selection.target,selection.target_id,selection.include+plan.review_required)}) {
                            Text("Include mixed records and review again")
                        }
                    } else AdaButton({controller.confirmErase(plan)},enabled=!state.busy) { Text("Delete reviewed records and listed files") }
                    AdaTextButton(controller::cancel) { Text("Cancel deletion") }
                } else if(a.enabled) {
                    AdaTextButton({controller.consent(false,a.retention_days)},enabled=!state.busy){Text("Turn off and keep records")}
                    var title by remember { mutableStateOf("") }
                    var note by remember { mutableStateOf("") }
                    var aliases by remember { mutableStateOf("") }
                    var file by remember { mutableStateOf<JournalEntry?>(null) }
                    var person by remember { mutableStateOf<HistoryObservation?>(null) }
                    val objects=a.source=="objects"
                    var event by remember { mutableStateOf("seen") }
                    val term=a.source=="vocabulary"
                    val pending=state.change
                    if(a.source=="projects") Text("Review and save project samples from Windows actions. Seven-day windows overlap. Avoid adding them together.")
                    else if(pending==null) {
                        if(term) Text("Only the latest 32 terms guide laptop recognition. Remove a term to correct it, then add its replacement.")
                        OutlinedTextField(title,{title=it.take(if(term) 48 else 120)},label={Text(if(term) "Term or name" else if(objects) "What did you put away?" else "Name or title")})
                        OutlinedTextField(note,{note=it.take(4000)},label={Text(if(term) "Meaning for your reference only" else if(objects) "Where did you see it?" else "Your note")})
                        if(objects) {
                            Text("Record · $event. Use the same label for the same object. A newer report takes precedence.")
                            AdaTextButton({event="seen"}){Text("New sighting")}
                        }
                        if(a.source=="people") OutlinedTextField(aliases,{aliases=it},label={Text("Aliases separated by commas")})
                        else if(!term) {
                            AdaTextButton({controller.references(false)}) { Text("Choose a person from enabled people memory") }
                            state.people.forEach { item ->
                                AdaToggle(person==item,item.title,{person=if(it) item else null})
                            }
                        }
                        if(a.source=="journal_index") {
                            AdaTextButton({controller.references(true)}) { Text("Choose a reviewed journal file") }
                            state.files.forEach { entry ->
                                AdaToggle(file==entry,entry.filename,{file=if(it) entry else null})
                            }
                        }
                        AdaButton({controller.preview(title,note,aliases,person,file,if(objects)event else null)},enabled=!state.busy && title.isNotBlank() &&
                            note.isNotBlank() && (a.source!="journal_index" || file!=null)) { Text("Review note") }
                    } else {
                        Text("${pending.title} · ${Instant.ofEpochMilli(pending.observed_at)}")
                        pending.object_event?.let{Text("Owner report · $it")}
                        Text(pending.text)
                        if(pending.aliases.isNotEmpty()) Text(pending.aliases.joinToString())
                        person?.let { Text("Linked to ${it.title}") }
                        file?.let { Text(it.filename) }
                        AdaButton({controller.save(pending);event="seen";title="";note="";aliases="";file=null;person=null}) { Text("Save this note") }
                        AdaTextButton(controller::cancel) { Text("Back to edit") }
                    }
                    var query by remember { mutableStateOf("") }
                    OutlinedTextField(query,{query=it.take(160)},label={Text(if(objects) "Find an object" else "Search this source")})
                    AdaTextButton({controller.search(query)}) { Text("Search") }
                    if(objects) {
                        AdaButton({controller.latest(query)},enabled=query.trim().length in 1..120 && !state.busy){Text("Where was it last seen?")}
                        state.choices.forEach { candidate->
                            AdaTextButton({query=candidate.title}){Text(candidate.title+" · "+Instant.ofEpochMilli(candidate.observed_at))}
                        }
                    }
                    state.page?.items?.forEach { item ->
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(AdaSpacing.small)) {
                                Text(item.title,style=MaterialTheme.typography.titleMedium)
                                Text(item.text)
                                Text("Owner note · ${Instant.ofEpochMilli(item.observed_at)}")
                                if(objects) {
                                    Text(item.object_event?:"seen")
                                    if(item.has_crop) {
                                        AdaTextButton({controller.showCrop(item)}){Text("View encrypted crop")}
                                        state.crop?.takeIf{it.first==item.record_id}?.let{SmallCrop(it.second.crop_rgb)}
                                    }
                                    if(pending==null){
                                        AdaTextButton({title=item.title;note=item.text;event="corrected";person=null}){Text("Edit a correction above")}
                                        AdaTextButton({title=item.title;note="Found it";event="found";person=null
                                            controller.preview(title,note,event=event)}){Text("Found it · review")}
                                    }
                                }
                                item.uncertainty?.let { Text(it) }
                                AdaTextButton({controller.reviewErase(if(item.source=="people") "person" else "record",item.record_id)},enabled=!state.busy) {
                                    Text("Review deletion and dependencies")
                                }
                                item.expires_at?.let { Text("Expires ${Instant.ofEpochMilli(it)}") }
                            }
                        }
                    }
                    state.page?.next_offset?.let { offset ->
                        AdaTextButton({controller.search(query,offset)}) { Text("Search older records") }
                    }

                }
            }
        }
    }
}
