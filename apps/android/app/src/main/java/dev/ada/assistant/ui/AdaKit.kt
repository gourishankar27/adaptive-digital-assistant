package dev.ada.assistant.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import dev.ada.assistant.data.ScopeDto
import java.util.UUID

/*
 * Shared visual building blocks for every feature screen. They hold presentation only:
 * no controller, network or permission logic belongs here.
 */

enum class AdaTone { Accent, Success, Caution, Error, Quiet }

@Composable private fun AdaTone.color(): Color = when (this) {
    AdaTone.Accent -> MaterialTheme.colorScheme.primary
    AdaTone.Success -> LocalAdaVisuals.current.success
    AdaTone.Caution -> LocalAdaVisuals.current.caution
    AdaTone.Error -> MaterialTheme.colorScheme.error
    AdaTone.Quiet -> MaterialTheme.colorScheme.onSurfaceVariant
}

/** Raised card: a top-lit gradient with a light edge. Everything grouped on a screen sits on one of these. */
@Composable fun AdaPanel(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, enabled: Boolean = true, highlighted: Boolean = false, content: @Composable () -> Unit) {
    val visuals = LocalAdaVisuals.current
    val shape = MaterialTheme.shapes.medium
    val edge = if (highlighted) Brush.linearGradient(listOf(MaterialTheme.colorScheme.primary.copy(alpha = .75f), visuals.gradient.last().copy(alpha = .55f)))
        else Brush.verticalGradient(listOf(visuals.highlight, visuals.edge))
    Box(modifier.fillMaxWidth()
        .shadow(if (visuals.dark) 0.dp else 6.dp, shape, ambientColor = visuals.glow, spotColor = visuals.glow)
        .clip(shape).background(Brush.verticalGradient(visuals.card)).border(AdaLayout.border, edge, shape)
        .then(if (onClick != null) Modifier.clickable(enabled = enabled, role = Role.Button, onClick = onClick) else Modifier)) {
        CompositionLocalProvider(LocalContentColor provides MaterialTheme.colorScheme.onSurface, content = content)
    }
}

/** A titled [AdaPanel] with the standard inner rhythm. */
@Composable fun AdaCard(title: String? = null, explanation: String? = null, icon: AdaIcon? = null, modifier: Modifier = Modifier,
    highlighted: Boolean = false, status: String? = null, tone: AdaTone = AdaTone.Accent, content: @Composable ColumnScope.() -> Unit = {}) {
    AdaPanel(modifier, highlighted = highlighted) {
        Column(Modifier.fillMaxWidth().padding(AdaSpacing.medium), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            if (title != null) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                icon?.let { AdaIconTile(it, tone = tone) }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.semantics { heading() })
                    explanation?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                }
                status?.let { AdaStatusPill(it, tone) }
            }
            content()
        }
    }
}

/** Rounded tile behind a glyph; the label always belongs to the text beside it. */
@Composable fun AdaIconTile(icon: AdaIcon, modifier: Modifier = Modifier, size: Dp = AdaLayout.tile, filled: Boolean = false, tone: AdaTone = AdaTone.Accent) {
    val visuals = LocalAdaVisuals.current
    val color = tone.color()
    val shape = MaterialTheme.shapes.extraSmall
    val fill = if (filled) Brush.linearGradient(visuals.gradient) else Brush.linearGradient(listOf(color.copy(alpha = .26f), color.copy(alpha = .10f)))
    Box(modifier.size(size).then(if (filled) Modifier.shadow(10.dp, shape, ambientColor = visuals.glow, spotColor = visuals.glow) else Modifier)
        .background(fill, shape).border(AdaLayout.border, if (filled) Color.White.copy(alpha = .25f) else color.copy(alpha = .28f), shape), contentAlignment = Alignment.Center) {
        CompositionLocalProvider(LocalContentColor provides if (filled) Color.White else color) { AdaIconGlyph(icon, Modifier.size(size * .5f)) }
    }
}

@Composable fun AdaStatusPill(text: String, tone: AdaTone = AdaTone.Accent, modifier: Modifier = Modifier) {
    val color = tone.color()
    Row(modifier.background(color.copy(alpha = .14f), CircleShape).border(AdaLayout.border, color.copy(alpha = .32f), CircleShape).padding(horizontal = 10.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(6.dp).background(color, CircleShape))
        Text(text, style = MaterialTheme.typography.labelSmall, color = color, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** Title block at the top of a feature. */
@Composable fun AdaFeatureHeader(title: String, explanation: String? = null, icon: AdaIcon? = null) {
    Row(Modifier.fillMaxWidth().padding(top = AdaSpacing.small, bottom = AdaSpacing.tiny), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        icon?.let { AdaIconTile(it, size = 54.dp, filled = true) }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.semantics { heading() })
            explanation?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}

/** Standard scrolling feature page. */
@Composable fun AdaFeaturePage(title: String, explanation: String? = null, icon: AdaIcon? = null, modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.widthIn(max = AdaLayout.reading).fillMaxSize().verticalScroll(rememberScrollState())
        .padding(start = AdaSpacing.medium, end = AdaSpacing.medium, bottom = AdaSpacing.section), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        AdaFeatureHeader(title, explanation, icon)
        content()
    }
}

/** A tappable row: icon, name, plain explanation and an optional state. */
@Composable fun AdaActionRow(icon: AdaIcon, title: String, detail: String? = null, onClick: () -> Unit, modifier: Modifier = Modifier,
    enabled: Boolean = true, status: String? = null, tone: AdaTone = AdaTone.Accent, highlighted: Boolean = false) {
    AdaPanel(modifier, onClick, enabled, highlighted) {
        Row(Modifier.fillMaxWidth().heightIn(min = 68.dp).padding(horizontal = 14.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            AdaIconTile(icon, tone = tone)
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(title, style = MaterialTheme.typography.titleSmall, color = if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
                detail?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                status?.let { AdaStatusPill(it, tone, Modifier.padding(top = 3.dp)) }
            }
            if (enabled) CompositionLocalProvider(LocalContentColor provides MaterialTheme.colorScheme.onSurfaceVariant) { AdaIconGlyph(AdaIcon.Forward, Modifier.size(18.dp)) }
        }
    }
}

/** Small explanatory text; safety statements stay visible but do not shout. */
@Composable fun AdaHint(text: String, modifier: Modifier = Modifier) {
    Text(text, modifier, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

/** Boxed statement a person should read before acting, such as a consent warning. */
@Composable fun AdaCallout(text: String, modifier: Modifier = Modifier, tone: AdaTone = AdaTone.Accent, icon: AdaIcon = AdaIcon.Info) {
    val color = tone.color()
    Row(modifier.fillMaxWidth().background(color.copy(alpha = .10f), MaterialTheme.shapes.small).border(AdaLayout.border, color.copy(alpha = .24f), MaterialTheme.shapes.small)
        .padding(horizontal = 14.dp, vertical = 12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        CompositionLocalProvider(LocalContentColor provides color) { AdaIconGlyph(icon, Modifier.size(20.dp)) }
        Text(text, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
    }
}

@Composable fun AdaFact(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(AdaSpacing.medium)) {
        Text(label, Modifier.weight(.42f), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, Modifier.weight(.58f), style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable fun AdaBusy(label: String = "Working") {
    LinearProgressIndicator(Modifier.fillMaxWidth().clip(CircleShape).semantics { contentDescription = label }, trackColor = MaterialTheme.colorScheme.surfaceVariant)
}

/** Buttons that wrap instead of squeezing at large text sizes. */
@OptIn(ExperimentalLayoutApi::class)
@Composable fun AdaActions(content: @Composable () -> Unit) {
    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(AdaSpacing.small), verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) { content() }
}

/** One of several short options. */
@Composable fun <T> AdaOptions(options: List<Pair<T, String>>, selected: T?, enabled: Boolean = true, label: String? = null, choose: (T) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        label?.let { Text(it, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        AdaActions { options.forEach { (value, name) -> AdaChoiceChip(value == selected, name, { choose(value) }, enabled = enabled) } }
    }
}

/** Every private feature works inside one knowledge scope; this is the single way to pick it. */
@Composable fun AdaScopePicker(scopes: List<ScopeDto>, selected: UUID?, enabled: Boolean, modifier: Modifier = Modifier, explanation: String = "Choose where this belongs. Scopes stay separate.",
                                preview: List<Pair<AdaIcon, String>> = emptyList(), choose: (UUID) -> Unit) {
    AdaCard("Knowledge scope", explanation, AdaIcon.Layers, modifier.testTag("scope-picker"), highlighted = selected == null) {
        if (scopes.isEmpty()) AdaHint("Open a conversation or create a project to get a scope.")
        else AdaActions { scopes.forEach { scope ->
            AdaChoiceChip(scope.id == selected, scope.name, { choose(scope.id) }, enabled = enabled,
                modifier = Modifier.semantics { stateDescription = if (scope.id == selected) "Selected scope" else "Not selected" })
        } }
    }
    if (selected == null && scopes.isNotEmpty() && preview.isNotEmpty()) AdaPreviewList(preview)
}

/** Says what a feature offers before a scope is chosen, so its first screen is never blank. Plain text, nothing to tap. */
@Composable private fun AdaPreviewList(points: List<Pair<AdaIcon, String>>) {
    Column(Modifier.fillMaxWidth().padding(top = AdaSpacing.small).testTag("scope-preview"), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        AdaSectionHeading("After you choose a scope")
        points.forEach { (icon, text) ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                AdaIconTile(icon, size = 40.dp)
                Text(text, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/** One list entry holding several parts, spaced like the parts of a feature page. */
internal fun LazyListScope.adaItem(content: @Composable ColumnScope.() -> Unit) =
    item { Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp), content = content) }

/** Chooses a scope, then one source inside it. Nothing is requested until a source is tapped. */
@Composable fun <T> AdaSourcePicker(scopes: List<ScopeDto>, kinds: List<Pair<T, String>>, scope: UUID?, kind: T?, enabled: Boolean,
                                    reset: () -> Unit, label: String = "What would you like to open?", preview: List<Pair<AdaIcon, String>> = emptyList(), open: (UUID, T) -> Unit) {
    var area by remember { mutableStateOf(scope ?: scopes.singleOrNull()?.id) }
    AdaScopePicker(scopes, area, enabled, preview = preview) { if (it != area) { area = it; if (scope != null) reset() } }
    area?.let { id -> AdaOptions(kinds, kind.takeIf { scope == id }, enabled, label) { open(id, it) } }
}

/** Shows whether a private source is on, what that means, and the one control that changes it. */
@Composable fun AdaAccessCard(title: String, warning: String, on: Boolean, enabled: Boolean, allow: String, stop: String, change: () -> Unit) {
    AdaCard(title, icon = AdaIcon.Shield, status = if (on) "On" else "Off", tone = if (on) AdaTone.Success else AdaTone.Quiet) {
        Text(warning, style = MaterialTheme.typography.bodyMedium)
        if (on) AdaTextButton(change, enabled = enabled) { Text(stop) }
        else AdaButton(change, Modifier.fillMaxWidth(), enabled = enabled) { Text(allow) }
    }
}

@Composable private fun fieldColors(): TextFieldColors {
    val scheme = MaterialTheme.colorScheme
    val fill = scheme.surfaceVariant.copy(alpha = if (LocalAdaVisuals.current.dark) .38f else .5f)
    return OutlinedTextFieldDefaults.colors(focusedContainerColor = fill, unfocusedContainerColor = fill, disabledContainerColor = fill.copy(alpha = .18f), errorContainerColor = fill,
        focusedBorderColor = scheme.primary, unfocusedBorderColor = scheme.outline.copy(alpha = .75f), disabledBorderColor = scheme.outline.copy(alpha = .3f),
        focusedLabelColor = scheme.primary, unfocusedLabelColor = scheme.onSurfaceVariant)
}

/** Filled, full-width text field. Parameters match Material's so screens can swap it in directly. */
@Composable fun AdaField(value: String, onValueChange: (String) -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, readOnly: Boolean = false,
    label: @Composable (() -> Unit)? = null, placeholder: @Composable (() -> Unit)? = null, supportingText: @Composable (() -> Unit)? = null, isError: Boolean = false,
    visualTransformation: VisualTransformation = VisualTransformation.None, keyboardOptions: KeyboardOptions = KeyboardOptions.Default, keyboardActions: KeyboardActions = KeyboardActions.Default,
    singleLine: Boolean = false, maxLines: Int = if (singleLine) 1 else Int.MAX_VALUE, minLines: Int = 1) =
    OutlinedTextField(value, onValueChange, modifier.fillMaxWidth(), enabled = enabled, readOnly = readOnly, label = label, placeholder = placeholder, supportingText = supportingText, isError = isError,
        visualTransformation = visualTransformation, keyboardOptions = keyboardOptions, keyboardActions = keyboardActions, singleLine = singleLine, maxLines = maxLines, minLines = minLines,
        shape = MaterialTheme.shapes.small, colors = fieldColors())

@Composable fun AdaField(value: TextFieldValue, onValueChange: (TextFieldValue) -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, readOnly: Boolean = false,
    label: @Composable (() -> Unit)? = null, placeholder: @Composable (() -> Unit)? = null, supportingText: @Composable (() -> Unit)? = null, isError: Boolean = false,
    singleLine: Boolean = false, maxLines: Int = if (singleLine) 1 else Int.MAX_VALUE, minLines: Int = 1) =
    OutlinedTextField(value, onValueChange, modifier.fillMaxWidth(), enabled = enabled, readOnly = readOnly, label = label, placeholder = placeholder, supportingText = supportingText, isError = isError,
        singleLine = singleLine, maxLines = maxLines, minLines = minLines, shape = MaterialTheme.shapes.small, colors = fieldColors())
