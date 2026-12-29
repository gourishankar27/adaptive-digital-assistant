package dev.ada.assistant.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.material3.Button as MaterialButton
import androidx.compose.material3.OutlinedButton as MaterialOutlinedButton
import androidx.compose.material3.TextButton as MaterialTextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import dev.ada.assistant.data.ApiFailure

/** Reserve real layout space, in addition to Material's expanded hit area. */
@Composable fun AdaTextButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) {
    MaterialTextButton(onClick, modifier.heightIn(min = AdaSpacing.touch), enabled, shape = MaterialTheme.shapes.small,
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = AdaSpacing.small), content = content)
}

/** The one filled action on a card or screen: gradient, light top edge and a soft glow. */
@Composable fun AdaButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) {
    val visuals = LocalAdaVisuals.current
    val scheme = MaterialTheme.colorScheme
    val shape = MaterialTheme.shapes.small
    MaterialButton(onClick,
        modifier.heightIn(min = AdaSpacing.touch)
            .then(if (enabled) Modifier.shadow(12.dp, shape, ambientColor = visuals.glow, spotColor = visuals.glow)
                .background(Brush.linearGradient(visuals.gradient), shape)
                .border(AdaLayout.border, Brush.verticalGradient(listOf(Color.White.copy(alpha = .38f), Color.White.copy(alpha = .06f))), shape)
            else Modifier),
        enabled, shape = shape, elevation = null,
        colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent, contentColor = Color.White,
            disabledContainerColor = scheme.surfaceVariant.copy(alpha = .6f), disabledContentColor = scheme.onSurfaceVariant.copy(alpha = .62f)),
        content = content)
}

/** Second choice: tinted glass, clearly tappable without competing with [AdaButton]. */
@Composable fun AdaOutlinedButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val visuals = LocalAdaVisuals.current
    MaterialOutlinedButton(onClick, modifier.heightIn(min = AdaSpacing.touch), enabled, shape = MaterialTheme.shapes.small,
        border = BorderStroke(AdaLayout.border, if (enabled) scheme.primary.copy(alpha = if (visuals.dark) .42f else .5f) else visuals.edge),
        colors = ButtonDefaults.outlinedButtonColors(containerColor = scheme.primary.copy(alpha = if (enabled) .10f else .03f), contentColor = scheme.primary,
            disabledContentColor = scheme.onSurfaceVariant.copy(alpha = .62f)),
        content = content)
}

/** Durable, human-readable feedback; no exception names or private error bodies. */
@Composable fun AdaNotice(message: String, modifier: Modifier = Modifier, error: Boolean = false) {
    val focus = remember { FocusRequester() }
    LaunchedEffect(message, error) { if (error) focus.requestFocus() }
    val tone = if (error) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary
    Surface(
        color = if (error) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.secondaryContainer,
        contentColor = if (error) MaterialTheme.colorScheme.onErrorContainer else MaterialTheme.colorScheme.onSecondaryContainer,
        shape = MaterialTheme.shapes.small, border = BorderStroke(AdaLayout.border, tone.copy(alpha = .35f)),
    ) {
        Row(Modifier.fillMaxWidth().padding(start = 14.dp), verticalAlignment = Alignment.CenterVertically) {
            AdaIconGlyph(if (error) AdaIcon.Alert else AdaIcon.Info, Modifier.size(20.dp))
            Text(message, style = MaterialTheme.typography.bodyMedium,
                modifier = modifier.weight(1f).padding(horizontal = 12.dp, vertical = 14.dp)
                    .then(if (error) Modifier.focusRequester(focus).focusable() else Modifier)
                    .semantics { liveRegion = LiveRegionMode.Polite })
        }
    }
}

@Composable fun AdaFailureNotice(failure: ApiFailure, modifier: Modifier = Modifier) {
    val message = failure.message() + if (failure is ApiFailure.Busy && failure.retryAfterSeconds != null)
        " Wait at least ${failure.retryAfterSeconds} seconds before retrying." else ""
    AdaNotice(message, modifier, error = true)
}

@Composable fun AdaLoading(label: String, modifier: Modifier = Modifier) {
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
        LinearProgressIndicator(Modifier.fillMaxWidth().clip(CircleShape).semantics { contentDescription = label }, trackColor = MaterialTheme.colorScheme.surfaceVariant)
        Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.clearAndSetSemantics {})
    }
}

@Composable fun AdaSettingsHeading(title: String) {
    Text(title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.semantics { heading() })
}

@Composable fun AdaSettingsGroup(title: String, tag: String, icon: AdaIcon? = null, detail: String? = null, content: @Composable () -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    AdaPanel {
        Column(Modifier.fillMaxWidth()) {
            Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).testTag(tag)
                .clickable(role = Role.Button) { expanded = !expanded }
                .semantics(mergeDescendants = true) { heading(); stateDescription = if (expanded) "Expanded" else "Collapsed" }
                .padding(horizontal = AdaSpacing.medium, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                icon?.let { AdaIconTile(it) }
                Column(Modifier.weight(1f)) {
                    Text(title, style = MaterialTheme.typography.titleMedium)
                    detail?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                }
                CompositionLocalProvider(LocalContentColor provides MaterialTheme.colorScheme.onSurfaceVariant) {
                    AdaIconGlyph(if (expanded) AdaIcon.Close else AdaIcon.Expand)
                }
            }
            if (expanded) Column(Modifier.padding(start = AdaSpacing.medium, end = AdaSpacing.medium, bottom = AdaSpacing.medium), verticalArrangement = Arrangement.spacedBy(12.dp)) { content() }
        }
    }
}

@Composable fun AdaChoice(selected: Boolean, label: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, detail: String? = null) {
    val scheme = MaterialTheme.colorScheme
    val visuals = LocalAdaVisuals.current
    val shape = MaterialTheme.shapes.small
    Row(modifier.fillMaxWidth().heightIn(min = AdaSpacing.touch).clip(shape)
        .background(if (selected) scheme.primary.copy(alpha = .14f) else scheme.surfaceVariant.copy(alpha = .28f))
        .border(AdaLayout.border, if (selected) scheme.primary.copy(alpha = .6f) else visuals.edge, shape)
        .selectable(selected, enabled = enabled, role = Role.RadioButton, onClick = onClick)
        .padding(horizontal = 12.dp, vertical = AdaSpacing.small), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        RadioButton(selected, onClick = null, enabled = enabled)
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.bodyLarge)
            detail?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant) }
        }
    }
}

@Composable fun AdaChoiceChip(selected: Boolean, label: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    val scheme = MaterialTheme.colorScheme
    FilterChip(selected, onClick, label = { Text(label) }, enabled = enabled, shape = CircleShape,
        colors = FilterChipDefaults.filterChipColors(containerColor = scheme.surfaceVariant.copy(alpha = .35f), labelColor = scheme.onSurfaceVariant,
            selectedContainerColor = scheme.primaryContainer, selectedLabelColor = scheme.onPrimaryContainer,
            disabledSelectedContainerColor = scheme.primaryContainer, disabledLabelColor = if (selected) scheme.onPrimaryContainer else scheme.onSurfaceVariant.copy(alpha = .55f)),
        border = FilterChipDefaults.filterChipBorder(enabled, selected, borderColor = LocalAdaVisuals.current.edge, disabledBorderColor = LocalAdaVisuals.current.edge, selectedBorderColor = scheme.primary.copy(alpha = .7f), selectedBorderWidth = AdaLayout.border),
        modifier = modifier.heightIn(min = AdaSpacing.touch).semantics { role = Role.RadioButton })
}

@Composable fun AdaToggle(checked: Boolean, label: String, change: (Boolean) -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, switch: Boolean = false) {
    Row(modifier.fillMaxWidth().heightIn(min = AdaSpacing.touch).clip(MaterialTheme.shapes.small)
        .toggleable(checked, enabled = enabled, role = if (switch) Role.Switch else Role.Checkbox, onValueChange = change),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (switch) {
            Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
            Switch(checked, onCheckedChange = null, enabled = enabled)
        } else {
            Checkbox(checked, onCheckedChange = null, enabled = enabled)
            Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        }
    }
}

@Composable fun AdaTechnicalDetails(text: String) {
    var expanded by remember { mutableStateOf(false) }
    AdaTextButton({ expanded = !expanded }, Modifier.heightIn(min = AdaSpacing.touch).semantics { stateDescription = if (expanded) "Expanded" else "Collapsed" }) {
        Text(if (expanded) "Hide technical details" else "Show technical details")
    }
    if (expanded) SafeChatText(text, links = false)
}

@Composable fun AdaConfirmation(title: String, explanation: String, confirmLabel: String, dismiss: () -> Unit, confirm: () -> Unit, tag: String) {
    val cancelFocus = remember { FocusRequester() }
    AlertDialog(onDismissRequest = dismiss, modifier = Modifier.testTag("$tag-dialog"),
        title = { Text(title) }, text = { Text(explanation) },
        confirmButton = { AdaTextButton(confirm, Modifier.heightIn(min = AdaSpacing.touch).testTag("$tag-confirm")) { Text(confirmLabel) } },
        dismissButton = {
            val focusedWindow = LocalWindowInfo.current.isWindowFocused
            LaunchedEffect(focusedWindow) {
                if (focusedWindow) { withFrameNanos {}; cancelFocus.requestFocus() }
            }
            AdaTextButton(dismiss, Modifier.heightIn(min = AdaSpacing.touch).focusProperties { canFocus = true }
                .focusRequester(cancelFocus).testTag("$tag-cancel")) { Text("Cancel") }
        })
}
