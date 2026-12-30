package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.ada.assistant.data.ScopeDto
import java.text.DateFormat
import java.util.Date
import java.util.UUID

@Composable
internal fun SpaceControls(
    vm: ChatViewModel, page: ChatPage<ScopeDto>, selected: UUID?,
    choose: (UUID) -> Unit, more: () -> Unit, enabled: Boolean = true,
) {
    val state by vm.state.collectAsStateWithLifecycle()
    var browsing by remember { mutableStateOf(false) }
    var naming by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    val current = page.items.firstOrNull { it.id == selected }
    val removable = state.capabilities?.space_management == true
    LaunchedEffect(state.newSpace) {
        if (state.newSpace != null) { naming = false; name = ""; browsing = false }
    }
    Text(current?.name ?: "Choose a space", style = MaterialTheme.typography.titleLarge)
    Text("A space keeps related chats, documents and memories together. New chats are separate by default.",
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    AdaActions {
        AdaOutlinedButton({ browsing = true }, enabled = enabled) { Text("Manage spaces") }
        AdaTextButton({ naming = true }, Modifier.testTag("space-new"), enabled && !page.loading) { Text("New space") }
        if (current != null && removable) {
            AdaTextButton({ vm.reviewDeletion(space = current.id) }, Modifier.testTag("delete-selected-space"), enabled) {
                Text("Delete space", color = MaterialTheme.colorScheme.error)
            }
        }
    }
    if (naming) AlertDialog(
        onDismissRequest = { if (!state.savingSpace) naming = false },
        properties = DialogProperties(securePolicy = SecureFlagPolicy.SecureOn),
        title = { Text("New space") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(name, { if (it.length <= 120) name = it },
                    Modifier.fillMaxWidth().testTag("space-name"), singleLine = true,
                    label = { Text("Space name") }, enabled = !state.savingSpace)
                Text("Private to your account. You can reuse this space for other chats or imports.")
                state.spaceNotice?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = {
            AdaButton({ vm.createNamedSpace(name) }, Modifier.testTag("space-create"),
                name.isNotBlank() && !state.savingSpace) { Text(if (state.savingSpace) "Creating…" else "Create space") }
        },
        dismissButton = { AdaTextButton({ naming = false }, enabled = !state.savingSpace) { Text("Cancel") } },
    )
    if (browsing) AlertDialog(
        onDismissRequest = { browsing = false },
        properties = DialogProperties(securePolicy = SecureFlagPolicy.SecureOn),
        title = { Text("Your spaces") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text("Filter loaded spaces") })
                val visible = page.items.filter { it.name.contains(query.trim(), ignoreCase = true) }
                    .sortedByDescending { it.created_at }
                LazyColumn(Modifier.weight(1f, fill = false)) {
                    if (visible.isEmpty()) item { Text("No matching spaces.") }
                    items(visible, key = { it.id }) { row ->
                        val date = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(row.created_at))
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            AdaTextButton({ choose(row.id); browsing = false },
                                Modifier.weight(1f).testTag("space-select-${row.id}")) {
                                Column(Modifier.fillMaxWidth()) {
                                    Text(row.name, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                    Text((if (row.id == selected) "Selected · " else "") + date,
                                        style = MaterialTheme.typography.labelSmall)
                                }
                            }
                            if (removable) AdaTextButton({ browsing = false; vm.reviewDeletion(space = row.id) },
                                Modifier.semantics { contentDescription = "Delete space " + row.name + " " + date }) {
                                Text("Delete", color = MaterialTheme.colorScheme.error)
                            }
                        }
                        HorizontalDivider()
                    }
                    if (page.hasMore) item { AdaTextButton(more, enabled = !page.loading) { Text("Load more spaces") } }
                }
            }
        },
        confirmButton = { AdaTextButton({ browsing = false }) { Text("Close") } },
    )
}
