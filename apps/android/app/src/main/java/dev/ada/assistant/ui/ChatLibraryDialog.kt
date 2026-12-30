package dev.ada.assistant.ui

import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import dev.ada.assistant.data.*
import java.text.DateFormat
import java.util.Date

private fun localTime(value:Long)=DateFormat.getDateTimeInstance(DateFormat.MEDIUM,DateFormat.SHORT).format(Date(value))

@Composable internal fun ChatLibraryDialog(vm:ChatViewModel,lib:ConversationLibrary) {
    val visible=vm.libraryVisible.value
    Dialog(onDismissRequest={if(lib.mode.isEmpty()) vm.closeLibrary()},
        properties=DialogProperties(usePlatformDefaultWidth=false,securePolicy=SecureFlagPolicy.SecureOn,dismissOnClickOutside=false)) {
        Surface(Modifier.fillMaxSize().testTag("chat-library"),color=MaterialTheme.colorScheme.background) {
            if(visible && !lib.verified) Column(Modifier.safeDrawingPadding().padding(20.dp)) {
                Text("Verifying this session. Incognito stays hidden while offline.")
                AdaTextButton(onClick={vm.restore()}){Text("Reconnect")}
                AdaTextButton(onClick=vm::closeLibrary){Text("End chat")}
            }
            if(visible && lib.verified) Column(Modifier.safeDrawingPadding().imePadding().padding(horizontal=18.dp,vertical=10.dp),
                verticalArrangement=Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment=Alignment.CenterVertically) {
                    Text(when {lib.mode.isNotEmpty()->lib.mode+" · "+lib.page?.provider.orEmpty().uppercase()
                        lib.review!=null || lib.direct->"Review deletion"
                        else->"Chat library"},Modifier.weight(1f).semantics { heading() },style=MaterialTheme.typography.headlineSmall)
                    AdaTextButton(onClick={if(lib.mode.isNotEmpty())lib.end() else vm.closeLibrary()}) {
                        Text(if(lib.mode.isEmpty()) "Close" else "End chat")
                    }
                }
                if(lib.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                if(lib.status.isNotEmpty()) Text(lib.status,color=MaterialTheme.colorScheme.primary)
                when {
                    lib.mode.isNotEmpty()->ProtectedChat(lib)
                    lib.review!=null->ReviewChats(lib,lib.review!!)
                    lib.direct->if(!lib.busy) AdaButton(lib::preview) {Text("Retry review")}
                    else->BrowseChats(lib)
                }
            }
        }
    }
}

@Composable private fun ColumnScope.ProtectedChat(lib:ConversationLibrary) {
    val list=rememberLazyListState()
    LazyColumn(Modifier.weight(1f).fillMaxWidth(),state=list,verticalArrangement=Arrangement.spacedBy(12.dp)) {
        item {
            Text((if(lib.active==null) "No saved memories. Stays here until you end it or turn the screen off."
                else "Saved and encrypted on your ADA host. Can use approved memories in this space. No learning.")+
                " Your provider receives the conversation. ADA cannot retract it. Text only. Your keyboard may keep input.",
                style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
        items(lib.history) { turn ->
            Column(verticalArrangement=Arrangement.spacedBy(12.dp)) {
                Surface(shape=MaterialTheme.shapes.large,color=MaterialTheme.colorScheme.primaryContainer,
                    modifier=Modifier.align(Alignment.End).fillMaxWidth(.9f)) {
                    Text(turn.user,Modifier.padding(14.dp))
                }
                Text(turn.assistant,Modifier.padding(horizontal=6.dp))
            }
        }
        if(lib.partial.isNotEmpty()) item {Text(lib.partial)}
    }
    LaunchedEffect(lib.history.size,lib.partial.length) {
        if(lib.history.isNotEmpty() || lib.partial.isNotEmpty())
            list.scrollToItem(if(lib.partial.isEmpty()) lib.history.size else lib.history.size + 1)
    }
    OutlinedTextField(value=lib.input,onValueChange={if(it.length<=4000)lib.input=it},
        modifier=Modifier.fillMaxWidth(),maxLines=5,enabled=!lib.busy,
        keyboardOptions=KeyboardOptions(autoCorrectEnabled=false),
        label={ Text("Message · "+lib.mode) })
    AdaButton(onClick=lib::send,modifier=Modifier.fillMaxWidth(),enabled=!lib.busy && lib.input.isNotBlank()) {Text("Send")}
}

@Composable private fun ColumnScope.BrowseChats(lib:ConversationLibrary) {
    val data=lib.page
    var showGroup by remember {mutableStateOf(false)}
    var showMove by remember {mutableStateOf<FiledChat?>(null)}
    var edit by remember {mutableStateOf(false)}
    var remove by remember {mutableStateOf(false)}
    var dates by remember {mutableStateOf(false)}
    val ready=!lib.busy && data!=null
    val folder=lib.group
    if(remove) AlertDialog(onDismissRequest={remove=false},title={Text("Remove group?")},
        text={Text("Chats will become ungrouped. All memory spaces stay unchanged.")},
        confirmButton={AdaButton(onClick={remove=false;lib.saveGroup(true,true)}){Text("Remove")}},
        dismissButton={AdaTextButton(onClick={remove=false}){Text("Cancel")}})
    if(showMove!=null) AlertDialog(onDismissRequest={showMove=null},title={Text("Move chat · keep memory space")},
        text={Column(Modifier.verticalScroll(rememberScrollState())) {
            AdaTextButton(onClick={lib.create("private",showMove!!);showMove=null}){Text("New Private chat in this memory space")}
            AdaTextButton(onClick={lib.move(showMove!!,null);showMove=null}){Text("Ungrouped")}
            data?.groups?.forEach { g -> AdaTextButton(onClick={lib.move(showMove!!,g.id);showMove=null}){Text(g.name)} }
        }},confirmButton={AdaTextButton(onClick={showMove=null}){Text("Close")}})
    LazyColumn(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(10.dp)) {
        item {
            AdaActions {
                AdaOutlinedButton({lib.create("normal")},enabled=ready){Text("Normal")}
                AdaOutlinedButton({lib.create("private")},enabled=ready && data?.capabilities?.privateMode==true){Text("Private")}
                AdaButton({lib.create("incognito")},enabled=ready && data?.capabilities?.incognito==true){Text("Incognito")}
            }
            AdaActions {
                Box {
                    AdaTextButton(onClick={showGroup=true},enabled=ready) {
                        Text(folder?.name ?: if(lib.folder=="ungrouped") "Ungrouped" else "All groups")
                    }
                    DropdownMenu(expanded=showGroup,onDismissRequest={showGroup=false}) {
                        fun choose(id:String?){lib.folder=id;showGroup=false;lib.search()}
                        DropdownMenuItem(text={Text("All groups")},onClick={choose(null)})
                        DropdownMenuItem(text={Text("Ungrouped")},onClick={choose("ungrouped")})
                        data?.groups?.forEach {g->DropdownMenuItem(text={Text(g.name)},onClick={choose(g.id)})}
                    }
                }
                AdaTextButton(onClick={edit=!edit},enabled=ready){Text("Manage groups")}
            }
            Text(if(folder?.shared==true)"New chats use this group’s shared memory." else "New chats start with a fresh memory space.",
                style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if(edit) item {
            OutlinedTextField(lib.groupName,{if(it.length<=80)lib.groupName=it},Modifier.fillMaxWidth(),label={Text("Group name")})
            Row(verticalAlignment=Alignment.CenterVertically) {
                Checkbox(lib.share,{lib.share=it},Modifier.semantics { contentDescription="Share memory for new chats" })
                Text("Share memory for new chats")
            }
            AdaActions {
                AdaTextButton({lib.saveGroup(false)},enabled=ready){Text("Create")}
                if(folder!=null) {
                    AdaTextButton({lib.saveGroup(true)},enabled=ready){Text("Update")}
                    AdaTextButton({remove=true},enabled=ready){Text("Remove")}
                }
            }
        }
        item {
            AdaTextButton({if(lib.retained==null)lib.loadKept() else lib.retained=null},enabled=ready) {
                Text(if(lib.retained==null)"Memories kept after deletion" else "Hide retained memories")
            }
            if(lib.retained?.isEmpty()==true)Text("No retained memories.")
        }
        items(lib.retained.orEmpty()) { item ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp)){
                    Text(item.value)
                    Text(item.label+" · "+localTime(item.at),style=MaterialTheme.typography.labelSmall)
                    AdaTextButton({lib.reset();lib.forget=item.id;lib.preview()},enabled=ready){Text("Review removal")}
                }
            }
        }
        item {
            OutlinedTextField(lib.query,{if(it.length<=120)lib.query=it},Modifier.fillMaxWidth(),singleLine=true,label={Text("Search titles")})
            if(dates) {
                OutlinedTextField(lib.start,{lib.start=it},Modifier.fillMaxWidth(),label={Text("From · YYYY-MM-DD")})
                OutlinedTextField(lib.through,{lib.through=it},Modifier.fillMaxWidth(),label={Text("Through · YYYY-MM-DD")})
            }
            AdaActions {
                AdaTextButton({dates=!dates}){Text("Dates")}
                AdaTextButton({lib.search()},enabled=!lib.busy){Text("Search")}
                Text("${data?.total ?: 0} results",style=MaterialTheme.typography.labelMedium)
            }
            if(data?.total==0) Text("No matching conversations.")
            if(lib.filter.isNotEmpty()) AdaTextButton(onClick={lib.reset();lib.all=true},enabled=ready){
                Text("Select all filtered results")
            }
        }
        items(data?.items.orEmpty(),key={it.id}) { item ->
            val selected=(item.id in lib.chosen)!=lib.all
            Card(modifier=Modifier.fillMaxWidth().combinedClickable(enabled=ready,
                onLongClick={lib.select(item.id)},onClick={if(lib.count>0) lib.select(item.id) else lib.open(item)})) {
                Row(Modifier.padding(vertical=8.dp,horizontal=4.dp),verticalAlignment=Alignment.CenterVertically) {
                    Checkbox(selected,{lib.select(item.id)},enabled=ready,
                        modifier=Modifier.semantics { contentDescription="Select "+item.title })
                    Column(Modifier.weight(1f)) {
                        Text(item.title,style=MaterialTheme.typography.titleMedium)
                        Text(item.mode.replaceFirstChar { it.uppercase() }+" · "+localTime(item.activity),style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.primary)
                        Text((data?.groups?.find { it.id==item.group_id }?.name ?: "Ungrouped")+" / "+item.space,style=MaterialTheme.typography.bodySmall)
                    }
                    AdaTextButton({showMove=item},Modifier.semantics { contentDescription="Options for "+item.title },ready){Text("Options")}
                }
            }
        }
        item {
            Row {
                if(lib.offset>0) AdaTextButton({lib.search((lib.offset-50).coerceAtLeast(0))},enabled=ready){Text("Previous")}
                data?.cursor?.let {n -> AdaTextButton({lib.search(n)},enabled=ready){Text("Next")} }
            }
        }
    }
    if(lib.count>0) AdaActions {
        Text("${lib.count} selected")
        AdaTextButton(lib::reset,enabled=ready){Text("Clear")}
        AdaOutlinedButton(lib::preview,enabled=ready){Text("Review deletion")}
    }
}

@Composable private fun ColumnScope.ReviewChats(lib:ConversationLibrary,plan:LibraryResult) {
    val spaceOrFile = plan.space != null || plan.document_versions.isNotEmpty()
    Column(Modifier.weight(1f).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(12.dp)) {
        plan.space?.let {
            Text("Delete space “"+it.name+"”",style=MaterialTheme.typography.titleLarge)
            Text("This removes the entire space and the items listed below. Cancel to keep the space and remove individual items instead.")
        }
        if(plan.document_versions.isNotEmpty()) {
            Text("Remove all listed document versions from ADA. Original files on your device stay untouched.")
            plan.document_versions.forEach { Text(it.filename+" · version "+it.version) }
        }
        Text("Delete ${plan.ids.size} conversations and ${plan.memories.count { !it.keep }} memories.",style=MaterialTheme.typography.titleMedium)
        val sessions = plan.counts["agent_runs"] ?: 0
        if (sessions > 0) {
            Text("Delete tool history for these chats", style = MaterialTheme.typography.titleMedium)
            Text("$sessions sessions · ${plan.counts["agent_steps"] ?: 0} steps · ${plan.counts["agent_approvals"] ?: 0} decisions · ${plan.counts["agent_receipts"] ?: 0} receipts")
            Text("This removes saved tool inputs and results. Any pending approval requests close without running.")
        }
        plan.conversations.forEach { Text(it.title+" · "+it.mode) }
        Text("Saved turns · "+((plan.counts["requests"] ?: 0)+plan.private_turns))
        Text("Independent goals, reminders, exports and provider copies remain. ${plan.renamed_spaces} generated space names will reset.")
        plan.work.forEach { item -> Text("Keep · "+item.description+if(item.reminder)" · reminder unchanged" else " · source detached") }
        plan.memories.forEach { m ->
            Card(Modifier.fillMaxWidth()) {
                Row(verticalAlignment=Alignment.CenterVertically) {
                    if(!spaceOrFile && m.id!=lib.forget) Checkbox(m.id in lib.keep,{lib.keep=if(it) lib.keep+m.id else lib.keep-m.id;lib.dirty=true},
                        Modifier.semantics { contentDescription="Keep "+m.value })
                    Text((if(m.id==lib.forget || spaceOrFile)"Remove " else "Keep ")+m.value)
                }
                m.quotes.forEach { q ->
                    Text(localTime(q.at)+" · "+q.speaker+(if(q.whole)" · whole message" else " · excerpt")+(if(q.overlap)" · overlaps" else ""),
                        Modifier.padding(horizontal=10.dp),style=MaterialTheme.typography.labelSmall)
                    Text(q.quote,Modifier.padding(10.dp))
                }
            }
        }
        plan.affected.forEach { turn -> Row(verticalAlignment=Alignment.CenterVertically) {
            Checkbox(turn.id in lib.affected,{lib.affected=if(it) lib.affected+turn.id else lib.affected-turn.id;lib.dirty=true},
                Modifier.semantics { contentDescription="Make reply and retry unavailable for "+turn.title+" "+localTime(turn.at) })
            Text("Make this reply and retry unavailable · "+turn.title+" · "+localTime(turn.at))
        }}
        plan.blockers.forEach { blocker ->
            Text(when(blocker) {
                "active_tool" -> "A tool session is still running. Wait for it to finish before reviewing again."
                "linked_agent_runs", "linked_agent_steps", "linked_agent_approvals", "linked_agent_receipts" ->
                    "A saved tool session still depends on this content. Review its chat before deleting."
                "active_request", "active_import", "active_extraction" -> "ADA is still processing this item. Wait for it to finish and open a new review."
                "linked_chat_groups" -> "Remove the linked group in Chat library before deleting its space."
                "linked_history_records" -> "This space still contains saved history. Review that history separately."
                "linked_retrieval_traces", "linked_requests" -> "A saved reply cites this document. Review the conversation first."
                "approve_affected_turns" -> "Select the affected replies above and update the preview."
                "dependent_private_turn" -> "A Private conversation depends on this evidence. Review those chats together."
                else -> "Deletion paused to protect linked data · "+blocker.removePrefix("linked_").replace('_',' ')
            },color=MaterialTheme.colorScheme.error)
        }
        if(lib.page?.capabilities?.confirm!=true)Text("Deletion is disabled on this server.")
        if(lib.dirty)AdaOutlinedButton(lib::preview,enabled=!lib.busy){Text("Update preview")}
    }
    AdaActions {
        AdaTextButton(lib::cancelReview,enabled=!lib.busy){Text("Cancel")}
        AdaButton(lib::confirm,enabled=!lib.dirty && !lib.busy && plan.blockers.isEmpty() && lib.page?.capabilities?.confirm==true) {Text("Delete permanently")}
    }
}
