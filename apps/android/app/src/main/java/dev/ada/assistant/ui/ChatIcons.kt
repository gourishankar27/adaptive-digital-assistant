package dev.ada.assistant.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlin.math.cos
import kotlin.math.sin

enum class AdaIcon {
    Chat, Memory, Back, More, Add, Refresh, Settings, Microphone, Attach, Send, Options, Sources, Close, Stop, Expand,
    Explore, Forward, Check, Info, Alert, Search, Spark, Wrench, Layers, Journal, Tasks, Loop, Bell, People, Review,
    Pulse, Moon, Calendar, Monitor, Shield, Study, Code, Debate, Camera, Timeline, Lock, Phone, Wave, Palette, Key, Music, Heart, Offline
}

/** Compact visual controls retain a full native touch target and a spoken action label. */
@Composable fun AdaIconButton(
    icon: AdaIcon,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    val scheme = MaterialTheme.colorScheme
    val colors = when (icon) {
        AdaIcon.Send -> IconButtonDefaults.iconButtonColors(
            containerColor = Color.Transparent,
            contentColor = Color.White,
            disabledContainerColor = scheme.surfaceContainerHighest,
            disabledContentColor = scheme.onSurface.copy(alpha = .38f),
        )
        AdaIcon.Stop -> IconButtonDefaults.iconButtonColors(
            containerColor = scheme.errorContainer,
            contentColor = scheme.onErrorContainer,
            disabledContainerColor = scheme.surfaceContainerHighest,
            disabledContentColor = scheme.onSurface.copy(alpha = .38f),
        )
        else -> IconButtonDefaults.iconButtonColors()
    }
    IconButton(
        onClick = onClick,
        enabled = enabled,
        colors = colors,
        modifier = modifier.sizeIn(minWidth = AdaSpacing.touch, minHeight = AdaSpacing.touch)
            .then(if (icon == AdaIcon.Send && enabled) Modifier.background(Brush.linearGradient(LocalAdaVisuals.current.gradient), CircleShape) else Modifier)
            .semantics { contentDescription = label },
    ) { AdaIconGlyph(icon) }
}

/** Code-native, decorative glyph; its enclosing control owns the accessible label. */
@Composable fun AdaIconGlyph(icon: AdaIcon, modifier: Modifier = Modifier) {
    val ink = LocalContentColor.current
    Canvas(modifier.size(24.dp)) {
        val stroke = Stroke(1.8f, cap = StrokeCap.Round, join = StrokeJoin.Round)
        fun line(x1: Float, y1: Float, x2: Float, y2: Float) =
            drawLine(ink, Offset(x1, y1), Offset(x2, y2), strokeWidth = 1.8f, cap = StrokeCap.Round)
        fun path(block: Path.() -> Unit) = drawPath(Path().apply(block), ink, style = stroke)
        withTransform({ scale(size.width / 24f, size.height / 24f, pivot = Offset.Zero) }) {
            when (icon) {
                AdaIcon.Chat -> {
                    drawRoundRect(ink, Offset(3f, 3f), Size(18f, 15f), CornerRadius(4f), style = stroke)
                    path { moveTo(8f, 18f); lineTo(6f, 22f); lineTo(13f, 18f) }
                }
                AdaIcon.Memory -> path { moveTo(6f, 3f); lineTo(18f, 3f); lineTo(18f, 21f); lineTo(12f, 17f); lineTo(6f, 21f); close() }
                AdaIcon.Back -> { line(19f, 12f, 5f, 12f); path { moveTo(11f, 6f); lineTo(5f, 12f); lineTo(11f, 18f) } }
                AdaIcon.More -> listOf(5f, 12f, 19f).forEach { drawCircle(ink, 1.6f, Offset(it, 12f)) }
                AdaIcon.Add -> { line(5f, 12f, 19f, 12f); line(12f, 5f, 12f, 19f) }
                AdaIcon.Refresh -> {
                    drawArc(ink, 38f, 292f, false, Offset(4f, 4f), Size(16f, 16f), style = stroke)
                    path { moveTo(15f, 4f); lineTo(19.5f, 4.5f); lineTo(19f, 9f) }
                }
                AdaIcon.Settings -> {
                    drawCircle(ink, 6.2f, Offset(12f, 12f), style = stroke)
                    drawCircle(ink, 2.3f, Offset(12f, 12f), style = stroke)
                    repeat(8) { index ->
                        val angle = index * Math.PI / 4.0
                        line(12f + cos(angle).toFloat() * 6.2f, 12f + sin(angle).toFloat() * 6.2f,
                            12f + cos(angle).toFloat() * 9f, 12f + sin(angle).toFloat() * 9f)
                    }
                }
                AdaIcon.Microphone -> {
                    drawRoundRect(ink, Offset(9f, 3f), Size(6f, 12f), CornerRadius(3f), style = stroke)
                    drawArc(ink, 0f, 180f, false, Offset(5f, 6f), Size(14f, 13f), style = stroke)
                    line(12f, 19f, 12f, 22f); line(8f, 22f, 16f, 22f)
                }
                AdaIcon.Attach -> path {
                    moveTo(8f, 12f); lineTo(14f, 6f); cubicTo(17f, 3f, 22f, 7f, 19f, 10f)
                    lineTo(10f, 19f); cubicTo(6f, 23f, 0f, 17f, 4f, 13f)
                    lineTo(13f, 4f); cubicTo(17f, 0f, 23f, 6f, 20f, 10f)
                }
                AdaIcon.Send -> {
                    path { moveTo(3f, 4f); lineTo(21f, 12f); lineTo(3f, 20f); lineTo(6f, 12f); close() }
                    line(6f, 12f, 15f, 12f)
                }
                AdaIcon.Options -> {
                    line(3f, 7f, 21f, 7f); line(3f, 17f, 21f, 17f)
                    drawCircle(ink, 3f, Offset(8f, 7f)); drawCircle(ink, 3f, Offset(16f, 17f))
                }
                AdaIcon.Sources -> {
                    path { moveTo(5f, 3f); lineTo(15f, 3f); lineTo(20f, 8f); lineTo(20f, 21f); lineTo(5f, 21f); close() }
                    path { moveTo(15f, 3f); lineTo(15f, 8f); lineTo(20f, 8f) }
                    line(9f, 12f, 16f, 12f); line(9f, 16f, 16f, 16f)
                }
                AdaIcon.Close -> { line(6f, 6f, 18f, 18f); line(6f, 18f, 18f, 6f) }
                AdaIcon.Stop -> drawRoundRect(ink, Offset(6f, 6f), Size(12f, 12f), CornerRadius(2f))
                AdaIcon.Expand -> path { moveTo(6f, 9f); lineTo(12f, 15f); lineTo(18f, 9f) }
                AdaIcon.Explore -> {
                    drawCircle(ink, 9f, Offset(12f, 12f), style = stroke)
                    path { moveTo(16f, 8f); lineTo(13.6f, 13.6f); lineTo(8f, 16f); lineTo(10.4f, 10.4f); close() }
                }
                AdaIcon.Forward -> path { moveTo(9f, 6f); lineTo(15f, 12f); lineTo(9f, 18f) }
                AdaIcon.Check -> path { moveTo(5f, 12.5f); lineTo(10f, 17.5f); lineTo(19f, 7f) }
                AdaIcon.Info -> { drawCircle(ink, 9f, Offset(12f, 12f), style = stroke); line(12f, 11f, 12f, 16f); drawCircle(ink, 1.2f, Offset(12f, 7.8f)) }
                AdaIcon.Alert -> {
                    path { moveTo(12f, 3.5f); lineTo(21.5f, 20f); lineTo(2.5f, 20f); close() }
                    line(12f, 10f, 12f, 14.5f); drawCircle(ink, 1.1f, Offset(12f, 17.3f))
                }
                AdaIcon.Search -> { drawCircle(ink, 6.5f, Offset(10.5f, 10.5f), style = stroke); line(15.4f, 15.4f, 20.5f, 20.5f) }
                AdaIcon.Spark -> {
                    path {
                        moveTo(11f, 3f); cubicTo(12f, 9f, 13f, 10f, 19f, 11f); cubicTo(13f, 12f, 12f, 13f, 11f, 19f)
                        cubicTo(10f, 13f, 9f, 12f, 3f, 11f); cubicTo(9f, 10f, 10f, 9f, 11f, 3f); close()
                    }
                    line(19f, 16f, 19f, 21f); line(16.5f, 18.5f, 21.5f, 18.5f)
                }
                AdaIcon.Wrench -> path {
                    moveTo(20f, 7f); cubicTo(21f, 11f, 17f, 14.5f, 13.5f, 13f); lineTo(7f, 20f); cubicTo(5f, 21.5f, 2.5f, 19f, 4f, 17f)
                    lineTo(11f, 10.5f); cubicTo(9.5f, 7f, 13f, 3f, 17f, 4f); lineTo(14.5f, 7f); lineTo(17f, 9.5f); close()
                }
                AdaIcon.Layers -> {
                    path { moveTo(12f, 3f); lineTo(21f, 8f); lineTo(12f, 13f); lineTo(3f, 8f); close() }
                    path { moveTo(3f, 12.5f); lineTo(12f, 17.5f); lineTo(21f, 12.5f) }
                    path { moveTo(3f, 16.5f); lineTo(12f, 21.5f); lineTo(21f, 16.5f) }
                }
                AdaIcon.Journal -> {
                    drawRoundRect(ink, Offset(5f, 3f), Size(14f, 18f), CornerRadius(2.5f), style = stroke)
                    line(9f, 3f, 9f, 21f); line(12f, 8f, 16f, 8f); line(12f, 12f, 16f, 12f)
                }
                AdaIcon.Tasks -> listOf(6f, 12f, 18f).forEach { y ->
                    path { moveTo(3f, y); lineTo(4.8f, y + 1.8f); lineTo(8f, y - 2f) }; line(11.5f, y, 21f, y)
                }
                AdaIcon.Loop -> {
                    path { moveTo(4f, 11f); cubicTo(4f, 7f, 7f, 6f, 10f, 6f); lineTo(19f, 6f) }
                    path { moveTo(16f, 3f); lineTo(19.5f, 6f); lineTo(16f, 9f) }
                    path { moveTo(20f, 13f); cubicTo(20f, 17f, 17f, 18f, 14f, 18f); lineTo(5f, 18f) }
                    path { moveTo(8f, 15f); lineTo(4.5f, 18f); lineTo(8f, 21f) }
                }
                AdaIcon.Bell -> {
                    path { moveTo(5f, 17f); cubicTo(7f, 15f, 6f, 9f, 8f, 6.5f); cubicTo(10f, 4f, 14f, 4f, 16f, 6.5f); cubicTo(18f, 9f, 17f, 15f, 19f, 17f); close() }
                    drawArc(ink, 10f, 160f, false, Offset(9.5f, 16.5f), Size(5f, 5f), style = stroke)
                }
                AdaIcon.People -> {
                    drawCircle(ink, 3.4f, Offset(9f, 8f), style = stroke)
                    path { moveTo(2.5f, 20f); cubicTo(2.5f, 12.5f, 15.5f, 12.5f, 15.5f, 20f) }
                    drawArc(ink, -100f, 200f, false, Offset(13f, 5f), Size(6f, 6f), style = stroke)
                    path { moveTo(17.5f, 14.2f); cubicTo(20f, 14.8f, 21.5f, 17f, 21.5f, 20f) }
                }
                AdaIcon.Review -> {
                    path { moveTo(3f, 13f); lineTo(6f, 4f); lineTo(18f, 4f); lineTo(21f, 13f); lineTo(21f, 20f); lineTo(3f, 20f); close() }
                    path { moveTo(3f, 13f); lineTo(8f, 13f); lineTo(9.5f, 16f); lineTo(14.5f, 16f); lineTo(16f, 13f); lineTo(21f, 13f) }
                }
                AdaIcon.Pulse -> path { moveTo(2f, 13f); lineTo(7f, 13f); lineTo(9.5f, 5f); lineTo(14f, 20f); lineTo(16.5f, 11f); lineTo(18f, 13f); lineTo(22f, 13f) }
                AdaIcon.Moon -> path { moveTo(19.5f, 14.5f); cubicTo(12f, 17.5f, 6.5f, 11f, 10f, 4f); cubicTo(-1f, 7f, 3f, 22f, 13f, 20.5f); cubicTo(16f, 20f, 18.5f, 17.5f, 19.5f, 14.5f); close() }
                AdaIcon.Calendar -> {
                    drawRoundRect(ink, Offset(3.5f, 5f), Size(17f, 16f), CornerRadius(3f), style = stroke)
                    line(3.5f, 10f, 20.5f, 10f); line(8f, 3f, 8f, 7f); line(16f, 3f, 16f, 7f); drawCircle(ink, 1.4f, Offset(12f, 15.3f))
                }
                AdaIcon.Monitor -> {
                    drawRoundRect(ink, Offset(2.5f, 4f), Size(19f, 13f), CornerRadius(2.5f), style = stroke)
                    line(12f, 17f, 12f, 21f); line(8f, 21f, 16f, 21f)
                }
                AdaIcon.Shield -> {
                    path { moveTo(12f, 2.8f); lineTo(20f, 6f); cubicTo(20f, 13f, 18f, 18f, 12f, 21.2f); cubicTo(6f, 18f, 4f, 13f, 4f, 6f); close() }
                    path { moveTo(8.5f, 11.8f); lineTo(11f, 14.3f); lineTo(15.5f, 9.3f) }
                }
                AdaIcon.Study -> {
                    path { moveTo(12f, 4f); lineTo(22f, 9f); lineTo(12f, 14f); lineTo(2f, 9f); close() }
                    path { moveTo(6f, 11.3f); lineTo(6f, 16f); cubicTo(9f, 19f, 15f, 19f, 18f, 16f); lineTo(18f, 11.3f) }
                }
                AdaIcon.Code -> {
                    path { moveTo(8f, 6f); lineTo(2.5f, 12f); lineTo(8f, 18f) }
                    path { moveTo(16f, 6f); lineTo(21.5f, 12f); lineTo(16f, 18f) }; line(13.7f, 4.5f, 10.3f, 19.5f)
                }
                AdaIcon.Debate -> {
                    line(12f, 3f, 12f, 21f); line(7f, 21f, 17f, 21f); line(4f, 6.5f, 20f, 6.5f)
                    path { moveTo(4.5f, 7f); lineTo(1.8f, 13.5f); cubicTo(2.5f, 16.5f, 6.5f, 16.5f, 7.2f, 13.5f); close() }
                    path { moveTo(19.5f, 7f); lineTo(16.8f, 13.5f); cubicTo(17.5f, 16.5f, 21.5f, 16.5f, 22.2f, 13.5f); close() }
                }
                AdaIcon.Camera -> {
                    path { moveTo(3f, 7.5f); lineTo(7.5f, 7.5f); lineTo(9f, 4.5f); lineTo(15f, 4.5f); lineTo(16.5f, 7.5f); lineTo(21f, 7.5f); lineTo(21f, 19.5f); lineTo(3f, 19.5f); close() }
                    drawCircle(ink, 3.6f, Offset(12f, 13f), style = stroke)
                }
                AdaIcon.Timeline -> {
                    line(6f, 3f, 6f, 21f)
                    listOf(6f, 12f, 18f).forEach { y -> drawCircle(ink, 2.1f, Offset(6f, y)); line(11f, y, if (y == 12f) 18f else 21f, y) }
                }
                AdaIcon.Lock -> {
                    drawRoundRect(ink, Offset(4.5f, 10.5f), Size(15f, 10.5f), CornerRadius(2.5f), style = stroke)
                    path { moveTo(8f, 10.5f); lineTo(8f, 7.5f); cubicTo(8f, 2f, 16f, 2f, 16f, 7.5f); lineTo(16f, 10.5f) }; line(12f, 14.5f, 12f, 17f)
                }
                AdaIcon.Phone -> {
                    drawRoundRect(ink, Offset(6f, 2.5f), Size(12f, 19f), CornerRadius(3f), style = stroke); line(10.5f, 18.3f, 13.5f, 18.3f)
                }
                AdaIcon.Wave -> listOf(4f to 3f, 8f to 6.5f, 12f to 9f, 16f to 5f, 20f to 2.5f).forEach { (x, reach) -> line(x, 12f - reach, x, 12f + reach) }
                AdaIcon.Palette -> {
                    path {
                        moveTo(12f, 3f); cubicTo(0f, 3f, 0f, 21f, 12f, 21f); cubicTo(15f, 21f, 13f, 17.5f, 14.5f, 16f)
                        cubicTo(16.5f, 14.5f, 21f, 17f, 21f, 12f); cubicTo(21f, 6.5f, 17f, 3f, 12f, 3f); close()
                    }
                    listOf(Offset(8f, 9f), Offset(12.5f, 7f), Offset(16.8f, 9.6f), Offset(7.2f, 13.6f)).forEach { drawCircle(ink, 1.3f, it) }
                }
                AdaIcon.Key -> { drawCircle(ink, 4.5f, Offset(8f, 16f), style = stroke); line(11.3f, 12.7f, 20.5f, 3.5f); line(17f, 7f, 20f, 10f) }
                AdaIcon.Music -> {
                    path { moveTo(9f, 18f); lineTo(9f, 5.5f); lineTo(20f, 3.5f); lineTo(20f, 16f) }
                    drawCircle(ink, 2.7f, Offset(6.3f, 18f), style = stroke); drawCircle(ink, 2.7f, Offset(17.3f, 16f), style = stroke)
                }
                AdaIcon.Heart -> path { moveTo(12f, 20.5f); cubicTo(-3f, 11f, 6f, -1f, 12f, 7f); cubicTo(18f, -1f, 27f, 11f, 12f, 20.5f); close() }
                AdaIcon.Offline -> { drawCircle(ink, 9f, Offset(12f, 12f), style = stroke); line(12f, 6.5f, 12f, 12f); line(12f, 12f, 16f, 14f) }
            }
        }
    }
}
