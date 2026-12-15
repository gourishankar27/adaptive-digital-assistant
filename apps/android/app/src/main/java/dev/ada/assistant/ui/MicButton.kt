package dev.ada.assistant.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ripple
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics

/**
 * Tap to start recording, tap again to stop; long-press opens Voice controls.
 * One gesture handler only, so touch, keyboard and TalkBack behave the same way.
 */
@Composable fun MicButton(
    onClick: () -> Unit,
    onLongClick: () -> Unit,
    recording: Boolean,
    modifier: Modifier = Modifier,
) {
    val interactions = remember { MutableInteractionSource() }
    val colors = MaterialTheme.colorScheme
    val label = if (recording) "Stop recording" else "Start recording"
    CompositionLocalProvider(LocalContentColor provides if (recording) colors.onErrorContainer else colors.onSurfaceVariant) {
        Box(modifier.size(AdaSpacing.touch).clip(CircleShape)
            .background(if (recording) colors.errorContainer else colors.surface.copy(alpha = 0f))
            .combinedClickable(
                interactionSource = interactions, indication = ripple(), role = Role.Button,
                onClickLabel = label, onClick = onClick,
                onLongClickLabel = "Open voice controls", onLongClick = onLongClick,
            ).semantics { contentDescription = label },
            contentAlignment = Alignment.Center,
        ) { AdaIconGlyph(if (recording) AdaIcon.Stop else AdaIcon.Microphone) }
    }
}
