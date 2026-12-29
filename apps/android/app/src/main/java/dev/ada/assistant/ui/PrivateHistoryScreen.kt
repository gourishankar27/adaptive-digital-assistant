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
    AdaFeaturePage("Private history","Notes you review and save. Sharing a note here never sends it to chat.",AdaIcon.Lock) {
        AdaSourcePicker(scopes,recordSources.toList(),state.access?.scope_id,state.access?.source,!state.busy,{controller.clear()},"Choose a source",preview = listOf(AdaIcon.Lock to "Turn each source on or off on its own.", AdaIcon.Journal to "Review each note before you save it.", AdaIcon.Search to "Search your notes, or review a deletion first.")){area,source->controller.open(area,source)}
        state.notice?.let { AdaNotice(it) }
        if(state.busy) AdaBusy("Opening private history")
        val a=state.access
        if(a!=null) {
            key(a.scope_id,a.source,a.revision) {
                var days by remember { mutableStateOf(a.retention_days?.toString().orEmpty()) }
                val validDays=days.isEmpty() || (days.toIntOrNull() ?: 0) in 1..36500
                val plan=state.erase
                val selection=state.erasing
                AdaCard(recordSources.getValue(a.source),a.warning,AdaIcon.Shield,status=if(a.enabled)"On" else "Off",tone=if(a.enabled)AdaTone.Success else AdaTone.Quiet) {
                    AdaField(days,{days=it.filter(Char::isDigit).take(5)},label={Text("Days for new notes · blank until erased")},singleLine=true)
                    if(a.enabled) AdaActions {
                        AdaOutlinedButton({controller.consent(true,days.toIntOrNull())},enabled=!state.busy && validDays){Text("Apply retention to new notes")}
                        if(plan==null || selection==null) AdaTextButton({controller.consent(false,a.retention_days)},enabled=!state.busy){Text("Turn off and keep records")}
                    } else AdaButton({controller.consent(true,days.toIntOrNull())},Modifier.fillMaxWidth(),enabled=!state.busy && validDays){Text("Enable this source")}
                }
                if(plan!=null && selection!=null) {
                    AdaCard("Review removal","${plan.affected} records including receipts",AdaIcon.Alert,highlighted=true,tone=AdaTone.Caution) {
                        if(plan.aliases.isNotEmpty()) AdaHint(plan.aliases.joinToString())
                        plan.matches.forEach { match -> Text("${match.source} · ${match.title}") }
                        plan.files.forEach { Text("Remove file · $it") }
                        plan.exclusions.forEach { AdaHint("Outside this deletion · $it") }
                        plan.ambiguous.forEach { match ->
                            Text("Possible match only · ${match.title}")
                            AdaTextButton({controller.reviewErase(selection.target,selection.target_id,selection.include+match.id)}) {
                                Text("Include this in a new preview")
                            }
                        }
                        if(plan.review_required.isNotEmpty()) {
                            AdaCallout("Mixed-person information. Cancel to edit it first, or explicitly review deleting these records too.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
                            AdaOutlinedButton({controller.reviewErase(selection.target,selection.target_id,selection.include+plan.review_required)}) {
                                Text("Include mixed records and review again")
                            }
                        } else AdaButton({controller.confirmErase(plan)},Modifier.fillMaxWidth(),enabled=!state.busy) { Text("Delete reviewed records and listed files") }
                        AdaTextButton(controller::cancel) { Text("Cancel deletion") }
                    }
                } else if(a.enabled) {
                    var title by remember { mutableStateOf("") }
                    var note by remember { mutableStateOf("") }
                    var aliases by remember { mutableStateOf("") }
                    var file by remember { mutableStateOf<JournalEntry?>(null) }
                    var person by remember { mutableStateOf<HistoryObservation?>(null) }
                    val objects=a.source=="objects"
                    var event by remember { mutableStateOf("seen") }
                    val term=a.source=="vocabulary"
                    val pending=state.change
                    if(a.source=="projects") AdaCallout("Review and save project samples from Windows actions. Seven-day windows overlap. Avoid adding them together.",icon=AdaIcon.Monitor)
                    else if(pending==null) AdaCard(if(term)"Add a term" else if(objects)"Where did you leave it?" else "Add a note",icon=AdaIcon.Add) {
                        if(term) AdaHint("Only the latest 32 terms guide laptop recognition. Remove a term to correct it, then add its replacement.")
                        AdaField(title,{title=it.take(if(term) 48 else 120)},label={Text(if(term) "Term or name" else if(objects) "What did you put away?" else "Name or title")},singleLine=true)
                        AdaField(note,{note=it.take(4000)},label={Text(if(term) "Meaning for your reference only" else if(objects) "Where did you see it?" else "Your note")},minLines=if(term || objects)1 else 3)
                        if(objects) {
                            AdaHint("Record · $event. Use the same label for the same object. A newer report takes precedence.")
                            if(event!="seen")AdaTextButton({event="seen"}){Text("New sighting")}
                        }
                        if(a.source=="people") AdaField(aliases,{aliases=it},label={Text("Aliases separated by commas")})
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
                        AdaButton({controller.preview(title,note,aliases,person,file,if(objects)event else null)},Modifier.fillMaxWidth(),enabled=!state.busy && title.isNotBlank() &&
                            note.isNotBlank() && (a.source!="journal_index" || file!=null)) { Text("Review note") }
                    } else AdaCard(pending.title,Instant.ofEpochMilli(pending.observed_at).toString(),AdaIcon.Review,highlighted=true) {
                        pending.object_event?.let{AdaHint("Owner report · $it")}
                        Text(pending.text)
                        if(pending.aliases.isNotEmpty()) AdaHint(pending.aliases.joinToString())
                        person?.let { AdaHint("Linked to ${it.title}") }
                        file?.let { AdaHint(it.filename) }
                        AdaButton({controller.save(pending);event="seen";title="";note="";aliases="";file=null;person=null},Modifier.fillMaxWidth()) { Text("Save this note") }
                        AdaTextButton(controller::cancel) { Text("Back to edit") }
                    }
                    var query by remember { mutableStateOf("") }
                    AdaCard(if(objects)"Find an object" else "Search",icon=AdaIcon.Search) {
                        AdaField(query,{query=it.take(160)},label={Text(if(objects) "Find an object" else "Search this source")},singleLine=true)
                        if(objects) AdaButton({controller.latest(query)},Modifier.fillMaxWidth(),enabled=query.trim().length in 1..120 && !state.busy){Text("Where was it last seen?")}
                        AdaOutlinedButton({controller.search(query)},Modifier.fillMaxWidth()) { Text("Search") }
                        if(objects) state.choices.forEach { candidate->
                            AdaTextButton({query=candidate.title}){Text(candidate.title+" · "+Instant.ofEpochMilli(candidate.observed_at))}
                        }
                    }
                    state.page?.items?.forEach { item ->
                        AdaCard(item.title,"Owner note · ${Instant.ofEpochMilli(item.observed_at)}",if(objects)AdaIcon.Search else if(a.source=="people")AdaIcon.People else AdaIcon.Journal,
                            status=if(objects)item.object_event?:"seen" else null) {
                            Text(item.text)
                            if(objects) {
                                if(item.has_crop) {
                                    AdaTextButton({controller.showCrop(item)}){Text("View encrypted crop")}
                                    state.crop?.takeIf{it.first==item.record_id}?.let{SmallCrop(it.second.crop_rgb)}
                                }
                                if(pending==null) AdaActions {
                                    AdaOutlinedButton({title=item.title;note="Found it";event="found";person=null
                                        controller.preview(title,note,event=event)}){Text("Found it · review")}
                                    AdaTextButton({title=item.title;note=item.text;event="corrected";person=null}){Text("Edit a correction above")}
                                }
                            }
                            item.uncertainty?.let { AdaHint(it) }
                            item.expires_at?.let { AdaHint("Expires ${Instant.ofEpochMilli(it)}") }
                            AdaTextButton({controller.reviewErase(if(item.source=="people") "person" else "record",item.record_id)},enabled=!state.busy) {
                                Text("Review deletion and dependencies")
                            }
                        }
                    }
                    state.page?.next_offset?.let { offset ->
                        AdaOutlinedButton({controller.search(query,offset)},Modifier.fillMaxWidth()) { Text("Search older records") }
                    }
                }
                AdaCard("Clean up","Every removal is previewed first.",AdaIcon.Wrench) {
                    AdaTextButton({controller.reviewErase("expired")},enabled=!state.busy) {Text("Review removal of expired records")}
                    AdaTextButton({controller.reviewErase("source")},enabled=!state.busy) {Text("Review removal of this source’s records")}
                    AdaTextButton({controller.cleanup()}, enabled=!state.busy) { Text("Check pending file cleanup") }
                    state.pending.forEach { work ->
                        AdaTextButton({ controller.cleanup(work) }, enabled=!state.busy) { Text("Retry verified cleanup · ${work.pending_files} files") }
                    }
                }
            }
        }
    }
}
