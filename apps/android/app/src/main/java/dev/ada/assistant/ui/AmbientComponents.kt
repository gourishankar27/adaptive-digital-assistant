package dev.ada.assistant.ui

import android.animation.ValueAnimator
import android.database.ContentObserver
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.compose.animation.core.*
import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import dev.ada.assistant.data.ApiFailure
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

enum class AdaPresenceState(val label: String) {
    Idle("Idle"), Listening("Listening"), Thinking("Processing"), Speaking("Speaking"),
    Acting("Running a task"), Unconfirmed("Waiting for confirmation"), Offline("Server unavailable"), Error("Needs attention")
}

/** Presentation only: unknown delivery is never presented as confirmed model execution. */
fun adaPresenceState(chat: ChatState, voice: VoiceState = VoiceState(), acting: Boolean = false): AdaPresenceState = when {
    voice.playing -> AdaPresenceState.Speaking
    voice.phase == VoicePhase.Recording -> AdaPresenceState.Listening
    chat.fault in setOf(ApiFailure.Unreachable, ApiFailure.Dns, ApiFailure.ServerNotReady) -> AdaPresenceState.Offline
    chat.fault != null || voice.phase in setOf(VoicePhase.Error, VoicePhase.Denied) -> AdaPresenceState.Error
    chat.pending?.phase in setOf(PendingPhase.Failed, PendingPhase.Conflict, PendingPhase.Blocked) -> AdaPresenceState.Error
    acting -> AdaPresenceState.Acting
    voice.phase == VoicePhase.Transcribing || chat.pending?.phase == PendingPhase.Running -> AdaPresenceState.Thinking
    chat.connecting || chat.pending != null || voice.playbackLoading -> AdaPresenceState.Unconfirmed
    else -> AdaPresenceState.Idle
}

@Composable
fun AdaBackground(modifier: Modifier = Modifier, quiet: Boolean = false, content: @Composable BoxScope.() -> Unit) {
    val colors = MaterialTheme.colorScheme
    val visuals = LocalAdaVisuals.current
    Box(modifier.fillMaxSize().background(colors.background).drawBehind {
        val base = (if (visuals.dark) .20f else .13f) * if (quiet) .8f else 1.35f
        fun light(color: Color, x: Float, y: Float, reach: Float, strength: Float) =
            drawRect(Brush.radialGradient(listOf(color.copy(alpha = strength), color.copy(alpha = strength * .35f), Color.Transparent),
                center = Offset(size.width * x, size.height * y), radius = size.maxDimension * reach))
        light(visuals.aurora[0], .05f, -.02f, .55f, base)
        light(visuals.aurora[1], 1.05f, .10f, .42f, base * .7f)
        light(visuals.aurora[2], .95f, 1.02f, .45f, base * .42f)
    }, content = content)
}

/** A single owner of safe system insets; the background alone reaches the screen edges. */
@Composable
fun AdaAppFrame(content: @Composable () -> Unit) {
    AdaBackground(quiet = true) {
        Scaffold(containerColor = Color.Transparent, contentColor = MaterialTheme.colorScheme.onBackground, contentWindowInsets = WindowInsets.safeDrawing) { insets ->
            Box(Modifier.fillMaxSize().padding(insets).consumeWindowInsets(insets)) { content() }
        }
    }
}

@Composable
fun AdaGlassSurface(modifier: Modifier = Modifier, boundary: Boolean = false, content: @Composable () -> Unit) {
    val visuals = LocalAdaVisuals.current
    val shape = MaterialTheme.shapes.extraLarge
    Surface(modifier.shadow(if (visuals.dark) 18.dp else 10.dp, shape, ambientColor = visuals.glow, spotColor = visuals.glow), shape = shape,
        color = visuals.glass.compositeOver(MaterialTheme.colorScheme.background), contentColor = MaterialTheme.colorScheme.onSurface,
        border = if (boundary) BorderStroke(AdaLayout.border, MaterialTheme.colorScheme.outline)
            else BorderStroke(AdaLayout.border, Brush.verticalGradient(listOf(visuals.highlight, visuals.edge))), content = content)
}

@Composable
private fun ambientMotionAllowed(): Boolean {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var active by remember(lifecycle) { mutableStateOf(lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) }
    var enabled by remember(context) { mutableStateOf(ValueAnimator.areAnimatorsEnabled()) }
    DisposableEffect(context, lifecycle) {
        val listener = LifecycleEventObserver { _, _ -> active = lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) }
        val observer = object : ContentObserver(Handler(Looper.getMainLooper())) {
            override fun onChange(selfChange: Boolean) { enabled = ValueAnimator.areAnimatorsEnabled() }
        }
        lifecycle.addObserver(listener)
        context.contentResolver.registerContentObserver(Settings.Global.getUriFor(Settings.Global.ANIMATOR_DURATION_SCALE), false, observer)
        onDispose { lifecycle.removeObserver(listener); context.contentResolver.unregisterContentObserver(observer) }
    }
    return active && enabled && LocalAdaMotionEnabled.current
}

/** Vector light and orbit. No bitmap, blur, waveform or invented audio-amplitude signal. */
@Composable
fun AdaPresence(state: AdaPresenceState, modifier: Modifier = Modifier, motion: Boolean = true, describe: Boolean = true) {
    val colors = MaterialTheme.colorScheme
    val visuals = LocalAdaVisuals.current
    val reduced = state in setOf(AdaPresenceState.Offline, AdaPresenceState.Error, AdaPresenceState.Unconfirmed)
    val view = LocalView.current
    var onScreen by remember { mutableStateOf(false) }
    val animate = motion && onScreen && ambientMotionAllowed() && !reduced
    var breath = 0f
    var orbit = 0f
    if (animate) {
        val transition = rememberInfiniteTransition(label = "ADA presence")
        val pulse by transition.animateFloat(0f, 1f, infiniteRepeatable(tween(AdaMotion.breathing, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "Presence breathing")
        breath = pulse
        if (state in setOf(AdaPresenceState.Thinking, AdaPresenceState.Acting)) {
            val angle by transition.animateFloat(0f, 360f, infiniteRepeatable(tween(AdaMotion.orbit, easing = LinearEasing)), label = "Task orbit")
            orbit = angle
        }
    }
    val targetAccent = when (state) {
        AdaPresenceState.Listening -> visuals.listening
        AdaPresenceState.Speaking -> visuals.warmth
        AdaPresenceState.Offline, AdaPresenceState.Error, AdaPresenceState.Unconfirmed -> colors.onSurfaceVariant
        else -> colors.primary
    }
    val accent = if (animate) {
        val eased by animateColorAsState(targetAccent, tween(AdaMotion.transition), label = "Presence light")
        eased
    } else targetAccent
    val semantics = if (describe) Modifier.semantics { contentDescription = "ADA presence"; stateDescription = state.label } else Modifier.clearAndSetSemantics { }
    Canvas(modifier.aspectRatio(1f).onGloballyPositioned { coordinates ->
        val bounds = coordinates.boundsInWindow()
        onScreen = bounds.width > 0 && bounds.height > 0 && bounds.bottom > 0 && bounds.top < view.height && bounds.right > 0 && bounds.left < view.width
    }.then(semantics).testTag("ada-presence-${state.name}")) {
        val unit = size.minDimension
        val radius = unit * (.27f + breath * if (state == AdaPresenceState.Listening) .018f else .009f)
        val dim = if (reduced) .35f else 1f
        val deep = visuals.gradient.first()
        val magenta = if (state in setOf(AdaPresenceState.Listening, AdaPresenceState.Speaking)) accent else visuals.gradient.last()
        // Halo, then the ring's far side, the sphere, and the ring's near side.
        drawCircle(Brush.radialGradient(listOf(accent.copy(alpha = .34f * dim), visuals.glow.copy(alpha = .14f * dim), Color.Transparent), radius = unit * .5f))
        val ringSize = Size(unit * .86f, unit * .30f)
        val ringTop = Offset(center.x - ringSize.width / 2, center.y - ringSize.height / 2)
        val ring = Brush.linearGradient(listOf(visuals.listening.copy(alpha = .75f * dim), accent.copy(alpha = .55f * dim), magenta.copy(alpha = .2f * dim)))
        rotate(orbit - 24f) { drawArc(ring, 180f, 180f, false, ringTop, ringSize, style = Stroke(1.25.dp.toPx(), cap = StrokeCap.Round)) }
        drawCircle(Brush.linearGradient(listOf(accent, deep, magenta), start = center - Offset(radius, radius), end = center + Offset(radius, radius)), radius, alpha = if (reduced) .45f else 1f)
        drawCircle(Brush.radialGradient(listOf(Color.Transparent, colors.background.copy(alpha = if (visuals.dark) .55f else .18f)), center = center - Offset(radius * .25f, radius * .3f), radius = radius * 1.55f), radius)
        drawCircle(Brush.radialGradient(listOf(Color.White.copy(alpha = .62f * dim), Color.Transparent), center = center - Offset(radius * .38f, radius * .46f), radius = radius * .62f), radius)
        drawCircle(Brush.verticalGradient(listOf(Color.White.copy(alpha = .55f * dim), Color.Transparent, magenta.copy(alpha = .5f * dim)), startY = center.y - radius, endY = center.y + radius), radius, style = Stroke(1.dp.toPx()))
        rotate(orbit - 24f) { drawArc(ring, 0f, 180f, false, ringTop, ringSize, style = Stroke(1.5.dp.toPx(), cap = StrokeCap.Round)) }
        rotate(orbit - 24f) {
            val angle = 22f * PI / 180
            val moon = center + Offset((cos(angle) * ringSize.width / 2).toFloat(), (sin(angle) * ringSize.height / 2).toFloat())
            drawCircle(Brush.radialGradient(listOf(visuals.listening.copy(alpha = .6f * dim), Color.Transparent), center = moon, radius = unit * .07f), unit * .07f, moon)
            drawCircle(Color.White.copy(alpha = if (reduced) .4f else .95f), unit * .017f, moon)
        }
    }
}

@Composable
fun AdaPresenceHeading(title: String, explanation: String, state: AdaPresenceState = AdaPresenceState.Idle, compact: Boolean = false) {
    Column(Modifier.fillMaxWidth().padding(vertical = AdaSpacing.medium), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
        AdaPresence(state, Modifier.size(if (compact) AdaLayout.presence else AdaLayout.orb))
        Text(title, style = if (compact) MaterialTheme.typography.headlineSmall else MaterialTheme.typography.displaySmall, textAlign = TextAlign.Center, modifier = Modifier.semantics { heading() })
        Text(explanation, style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** Assistant reading stays unboxed; only owner messages use a quiet, tinted surface. */
@Composable
fun AdaMessageSurface(user: Boolean, modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth(), horizontalAlignment = if (user) Alignment.End else Alignment.Start) {
        val visuals = LocalAdaVisuals.current
        val shape = RoundedCornerShape(topStart = 22.dp, topEnd = 22.dp, bottomStart = 22.dp, bottomEnd = 6.dp)
        val tint = MaterialTheme.colorScheme.primaryContainer
        Surface(Modifier.widthIn(max = AdaLayout.reading).fillMaxWidth(if (user) .88f else 1f)
            .then(if (user) Modifier.background(Brush.linearGradient(listOf(tint, visuals.gradient.last().copy(alpha = if (visuals.dark) .34f else .10f).compositeOver(tint))), shape) else Modifier),
            shape = if (user) shape else RectangleShape, color = Color.Transparent,
            border = if (user) BorderStroke(AdaLayout.border, visuals.edge) else null,
            contentColor = if (user) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface) {
            Column(verticalArrangement = Arrangement.spacedBy(AdaSpacing.small), content = content)
        }
    }
}

@Composable
fun AdaSectionHeading(title: String, explanation: String? = null) {
    Column(Modifier.padding(vertical = AdaSpacing.small), verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
        Text(title, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.semantics { heading() })
        explanation?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
    }
}
