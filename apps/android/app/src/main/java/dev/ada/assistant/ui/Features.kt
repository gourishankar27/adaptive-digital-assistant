package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import dev.ada.assistant.data.BEDTIME
import dev.ada.assistant.data.CONNECTED
import dev.ada.assistant.data.CapabilitiesDto
import dev.ada.assistant.data.DEBATE
import dev.ada.assistant.data.EDGE_PROTOCOL
import dev.ada.assistant.data.HANDS_FREE
import dev.ada.assistant.data.JOURNAL
import dev.ada.assistant.data.LIFE
import dev.ada.assistant.data.OBSERVATIONS
import dev.ada.assistant.data.OUTREACH
import dev.ada.assistant.data.PERSONAL
import dev.ada.assistant.data.PRIVATE_HISTORY
import dev.ada.assistant.data.SELECTION
import dev.ada.assistant.data.STATION
import dev.ada.assistant.data.STUDY
import dev.ada.assistant.data.WORK_PROTOCOL
import dev.ada.assistant.data.frameProcessor
import dev.ada.assistant.data.hasAgentTools
import dev.ada.assistant.data.hasEpisodes

/** Controls that live inside another screen but still need a front door in Explore. */
enum class AdaPanelTarget { Voice, LaptopDictation, Offline, Modes }

/** One-shot request to open such a control. It opens a panel only; it never starts recording or sends anything. */
@Stable class AdaPanelRequests { var target by mutableStateOf<AdaPanelTarget?>(null) }
val LocalAdaPanelRequests = staticCompositionLocalOf { AdaPanelRequests() }

enum class AdaFeatureGroup(val title: String, val explanation: String) {
    Talk("Talk and think", "Speak with ADA, or test a decision"),
    Remember("Remember", "What ADA knows, and where it came from"),
    Plan("Plan and act", "Projects, reminders, your calendar and laptop"),
    Day("Your day", "Private reflection, rest and wellbeing"),
    Learn("Learn and look", "Study, code, research and the camera"),
}

/**
 * Every feature a person can open. [offered] mirrors the server check in ChatViewModel.navigate, which
 * remains the authority: a tile can explain why something is closed but can never open it.
 */
data class AdaFeature(
    val key: String, val title: String, val summary: String, val icon: AdaIcon, val group: AdaFeatureGroup,
    val destination: ChatDestination, val panel: AdaPanelTarget? = null, val needsChat: Boolean = false,
    /** Name of the server setting shown when it is off; null means the feature needs only this phone. */
    val setting: String? = null, val offered: (CapabilitiesDto) -> Boolean = { true },
)

enum class AdaFeatureState(val label: String, val tone: AdaTone) {
    Ready("Ready", AdaTone.Success), NeedsChat("Open a chat first", AdaTone.Caution), Off("Off on the server", AdaTone.Quiet), Unknown("Not checked yet", AdaTone.Quiet)
}

fun AdaFeature.stateFor(capabilities: CapabilitiesDto?, hasChat: Boolean): AdaFeatureState = when {
    capabilities == null && setting != null -> AdaFeatureState.Unknown
    capabilities != null && !offered(capabilities) -> AdaFeatureState.Off
    needsChat && !hasChat -> AdaFeatureState.NeedsChat
    else -> AdaFeatureState.Ready
}

val adaFeatures: List<AdaFeature> = listOf(
    AdaFeature("voice", "Voice controls", "Record a message, review the words, pick ADA's reading voice.", AdaIcon.Microphone, AdaFeatureGroup.Talk, ChatDestination.Chat, AdaPanelTarget.Voice, needsChat = true),
    AdaFeature("hands-free", "Hello Ada, hands-free", "The hands-free controls sit under the message box in a chat.", AdaIcon.Wave, AdaFeatureGroup.Talk, ChatDestination.Chat, needsChat = true, setting = "hands_free_voice") { it.hands_free_voice == HANDS_FREE },
    AdaFeature("laptop-dictation", "Laptop dictation", "Let the laptop turn longer speech into text.", AdaIcon.Monitor, AdaFeatureGroup.Talk, ChatDestination.Chat, AdaPanelTarget.LaptopDictation, needsChat = true, setting = "speech_protocol") { it.speech_protocol == "ada-speech-v1" },
    AdaFeature("laptop-voice", "ADA's laptop voice", "Hear replies in the laptop's voice. Controls sit under the message box.", AdaIcon.Music, AdaFeatureGroup.Talk, ChatDestination.Chat, needsChat = true, setting = "playback_protocol") { it.playback_protocol == "ada-speech-v1" },
    AdaFeature("debate", "Challenge my decision", "Test a choice against your own words and a set of standard objections.", AdaIcon.Debate, AdaFeatureGroup.Talk, ChatDestination.Debate, needsChat = true, setting = "debate_protocol") { it.debate_protocol == DEBATE },
    AdaFeature("curiosity", "Questions and curiosity", "Questions ADA may ask you, and when.", AdaIcon.Spark, AdaFeatureGroup.Talk, ChatDestination.Curiosity, setting = "curiosity_protocol") { it.curiosity_protocol == "ada-curiosity-v1" },
    AdaFeature("offline", "Offline question or timer", "Keep a question for later, or run a timer without the laptop.", AdaIcon.Offline, AdaFeatureGroup.Talk, ChatDestination.Chat, AdaPanelTarget.Offline, needsChat = true),

    AdaFeature("memory", "Memory", "Statements you saved, with the words that support them.", AdaIcon.Memory, AdaFeatureGroup.Remember, ChatDestination.Memory, setting = "structured_memory") { it.structured_memory },
    AdaFeature("proposals", "Memory suggestions", "Review what ADA suggests saving. Nothing is kept until you approve.", AdaIcon.Review, AdaFeatureGroup.Remember, ChatDestination.Proposals, setting = "memory_proposals") { it.memory_review && it.memory_proposals == "selected_sources_v1" && it.memory_provenance == "review-v1" },
    AdaFeature("entities", "People and projects", "Names, aliases and who or what they mean.", AdaIcon.People, AdaFeatureGroup.Remember, ChatDestination.Entities, setting = "entity_resolution") { it.scoped_entities && it.entity_writes && it.entity_resolution == "explicit_aliases_v1" },
    AdaFeature("documents", "Documents", "Import text, Markdown or PDF for ADA to cite.", AdaIcon.Sources, AdaFeatureGroup.Remember, ChatDestination.Documents, setting = "document_uploads") { it.document_uploads && it.document_ingestion == "text_markdown_v1" },
    AdaFeature("episodes", "History and episodes", "Summaries of a chat that link back to the original words.", AdaIcon.Layers, AdaFeatureGroup.Remember, ChatDestination.Episodes, needsChat = true, setting = "episodes") { it.hasEpisodes() },
    AdaFeature("private-history", "Private history", "Notes about people, objects, words and projects, kept out of chat.", AdaIcon.Lock, AdaFeatureGroup.Remember, ChatDestination.PrivateHistory, setting = "history_protocol") { it.history_protocol == PRIVATE_HISTORY },
    AdaFeature("life", "My history and people", "Look back over days, recap a week, prepare to meet someone.", AdaIcon.Timeline, AdaFeatureGroup.Remember, ChatDestination.Life, setting = "life_protocol") { it.life_protocol == LIFE },

    AdaFeature("work", "Projects and next actions", "Goals, tasks and the coaching you agree to.", AdaIcon.Tasks, AdaFeatureGroup.Plan, ChatDestination.Work, setting = "work_protocol") { it.work_protocol == WORK_PROTOCOL },
    AdaFeature("schedules", "Reminders and inbox", "Reminders you set and what came due.", AdaIcon.Bell, AdaFeatureGroup.Plan, ChatDestination.Schedules, setting = "scheduling_protocol") { it.scheduling_protocol == "ada-scheduling-v1" },
    AdaFeature("reflection", "While you were away", "Work ADA finished in the background, for your review.", AdaIcon.Loop, AdaFeatureGroup.Plan, ChatDestination.Reflection, setting = "reflection_protocol") { it.reflection_protocol == "ada-reflection-v1" },
    AdaFeature("connected", "Calendar and Gmail", "Look something up for a moment, or review a calendar change.", AdaIcon.Calendar, AdaFeatureGroup.Plan, ChatDestination.Connected, setting = "connected_protocol") { it.connected_protocol == CONNECTED },
    AdaFeature("station", "Windows actions", "Ask the laptop to do one reviewed thing.", AdaIcon.Monitor, AdaFeatureGroup.Plan, ChatDestination.Station, setting = "station_protocol") { it.station_protocol == STATION },
    AdaFeature("modes", "Mode and outreach", "Home, work or quiet. Decide when ADA may speak first.", AdaIcon.Options, AdaFeatureGroup.Plan, ChatDestination.Conversations, AdaPanelTarget.Modes, setting = "outreach_protocol") { it.outreach_protocol == OUTREACH },

    AdaFeature("journal", "Journal", "Private entries saved as files on your laptop.", AdaIcon.Journal, AdaFeatureGroup.Day, ChatDestination.Journal, setting = "journal_protocol") { it.journal_protocol == JOURNAL },
    AdaFeature("bedtime", "Bedtime", "A short set routine to close the day. No chat history.", AdaIcon.Moon, AdaFeatureGroup.Day, ChatDestination.Bedtime, setting = "bedtime_protocol") { it.bedtime_protocol == BEDTIME },
    AdaFeature("observations", "Health and listening", "Steps, sleep and music you choose to share.", AdaIcon.Pulse, AdaFeatureGroup.Day, ChatDestination.Observations, setting = "observation_protocol") { it.observation_protocol == OBSERVATIONS },
    AdaFeature("personal", "Voice privacy and check-ins", "Energy check-ins, voice checks and clips for later.", AdaIcon.Shield, AdaFeatureGroup.Day, ChatDestination.Personal, setting = "personal_protocol") { it.personal_protocol == PERSONAL },

    AdaFeature("study", "Study and practice", "Practise with cards you make from your own documents.", AdaIcon.Study, AdaFeatureGroup.Learn, ChatDestination.Study, setting = "study_protocol") { it.study_protocol == STUDY },
    AdaFeature("selection", "Talk through code", "Discuss code you select, step by step.", AdaIcon.Code, AdaFeatureGroup.Learn, ChatDestination.Selection, setting = "selection_protocol") { it.selection_protocol == SELECTION },
    AdaFeature("vision", "One camera frame", "Ask about one small photo you review first. Fine print will not be readable.", AdaIcon.Camera, AdaFeatureGroup.Learn, ChatDestination.Vision, setting = "frame_protocol") { frameProcessor(it.frame_protocol) != null },
    AdaFeature("research", "Public research", "Search the public web after you approve the request.", AdaIcon.Search, AdaFeatureGroup.Learn, ChatDestination.Research, needsChat = true, setting = "web_research") { it.web_research == "ada-web-research-v1" },
    AdaFeature("tools", "Read-only tools", "Let ADA look things up with your exact approval.", AdaIcon.Wrench, AdaFeatureGroup.Learn, ChatDestination.Tools, needsChat = true, setting = "agent_tools") { it.hasAgentTools() },
    AdaFeature("edge", "Device drafts and study", "Work saved on this phone while the laptop is away.", AdaIcon.Phone, AdaFeatureGroup.Learn, ChatDestination.Edge, setting = "device_draft_sync") { it.device_draft_sync == EDGE_PROTOCOL },
)

/** Destinations that are places in the app's frame instead of features. ExploreCatalogueTest keeps the two sets complete. */
internal val adaFrameDestinations = setOf(ChatDestination.Connect, ChatDestination.Conversations, ChatDestination.NewConversation, ChatDestination.Chat,
    ChatDestination.Sources, ChatDestination.Retrieval, ChatDestination.Settings, ChatDestination.Explore)

private enum class ExploreFilter(val label: String) { All("All"), Ready("Ready"), Closed("Not available") }

/** The front door to everything ADA can do. Drawn from state already loaded; opening it sends no request. */
@Composable fun ExploreScreen(state: ChatState, open: (AdaFeature) -> Unit, chooseChat: () -> Unit) {
    var filter by remember { mutableStateOf(ExploreFilter.All) }
    var closed by remember { mutableStateOf<AdaFeature?>(null) }
    val hasChat = state.conversation != null
    val states = remember(state.capabilities, hasChat) { adaFeatures.associateWith { it.stateFor(state.capabilities, hasChat) } }
    val ready = states.values.count { it == AdaFeatureState.Ready }
    val waiting = states.values.count { it == AdaFeatureState.NeedsChat }
    BoxWithConstraints(Modifier.widthIn(max = AdaLayout.content).fillMaxSize()) {
        // Tiles stay readable at large text sizes by giving up columns, not words.
        val columns = (maxWidth / (172.dp * LocalConfiguration.current.fontScale.coerceAtLeast(1f))).toInt().coerceIn(1, 4)
        LazyColumn(Modifier.fillMaxSize().testTag("explore-list"), contentPadding = PaddingValues(start = AdaSpacing.medium, end = AdaSpacing.medium, bottom = AdaSpacing.section),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item(key = "header") { AdaFeatureHeader("Explore", "Everything ADA can do, in one place.", AdaIcon.Explore) }
            item(key = "summary") {
                AdaCard(modifier = Modifier.testTag("explore-summary"), highlighted = true) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("$ready ready now", style = MaterialTheme.typography.titleLarge)
                            AdaHint(when {
                                state.capabilities == null -> "The server's features have not been checked yet."
                                waiting > 0 -> "$waiting more open once you choose a chat."
                                else -> "${adaFeatures.size - ready} are off on your server."
                            })
                        }
                        if (waiting > 0) AdaOutlinedButton(chooseChat, Modifier.testTag("explore-choose-chat")) { Text("Choose a chat") }
                    }
                    LinearProgressIndicator({ ready / adaFeatures.size.toFloat() }, Modifier.fillMaxWidth().clip(CircleShape), trackColor = MaterialTheme.colorScheme.surfaceVariant, drawStopIndicator = {})
                    state.conversation?.let { AdaHint("Using your open chat, ${it.title}.") }
                }
            }
            item(key = "filters") { AdaOptions(ExploreFilter.entries.map { it to it.label }, filter) { filter = it } }
            AdaFeatureGroup.entries.forEach { group ->
                val shown = adaFeatures.filter { it.group == group && when (filter) {
                    ExploreFilter.All -> true
                    ExploreFilter.Ready -> states[it] == AdaFeatureState.Ready
                    ExploreFilter.Closed -> states[it] != AdaFeatureState.Ready
                } }
                if (shown.isNotEmpty()) {
                    item(key = "group-${group.name}") {
                        Column(Modifier.padding(top = 12.dp)) {
                            Text(group.title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.semantics { heading() })
                            AdaHint(group.explanation)
                        }
                    }
                    items(shown.chunked(columns), key = { row -> row.joinToString("+") { it.key } }) { row ->
                        Row(Modifier.fillMaxWidth().height(IntrinsicSize.Max), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            row.forEach { feature ->
                                val status = states.getValue(feature)
                                FeatureTile(feature, status, Modifier.weight(1f).fillMaxHeight()) { if (status == AdaFeatureState.Ready) open(feature) else closed = feature }
                            }
                            repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
                        }
                    }
                }
            }
        }
    }
    closed?.let { feature -> FeatureClosedDialog(feature, states.getValue(feature), { closed = null }) { closed = null; chooseChat() } }
}

@Composable private fun FeatureTile(feature: AdaFeature, status: AdaFeatureState, modifier: Modifier, open: () -> Unit) {
    val ready = status == AdaFeatureState.Ready
    AdaPanel(modifier.testTag("feature-${feature.key}").semantics { stateDescription = status.label }, open) {
        Column(Modifier.fillMaxWidth().heightIn(min = 148.dp).padding(14.dp), verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
            AdaIconTile(feature.icon, tone = if (status == AdaFeatureState.Off || status == AdaFeatureState.Unknown) AdaTone.Quiet else AdaTone.Accent)
            Text(feature.title, style = MaterialTheme.typography.titleSmall, color = if (ready) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
            Text(feature.summary, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (!ready) { Spacer(Modifier.weight(1f)); AdaStatusPill(status.label, status.tone) }
        }
    }
}

/** Says why a feature is closed and what would open it. The phone cannot switch server features on. */
@Composable private fun FeatureClosedDialog(feature: AdaFeature, status: AdaFeatureState, dismiss: () -> Unit, chooseChat: () -> Unit) {
    val chat = status == AdaFeatureState.NeedsChat
    AlertDialog(onDismissRequest = dismiss, modifier = Modifier.testTag("feature-closed-dialog"),
        icon = { AdaIconTile(feature.icon, tone = if (chat) AdaTone.Accent else AdaTone.Quiet) },
        title = { Text(feature.title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(when (status) {
                    AdaFeatureState.NeedsChat -> "This works inside a chat, so ADA knows which scope to use. Open a chat, then come back here."
                    AdaFeatureState.Off -> "Your ADA server is not offering this feature, so the phone cannot open it. It is built, but switched off or not set up on the laptop."
                    else -> "Sign in again or wait for the laptop to answer, so this phone can see what the server offers."
                })
                if (status == AdaFeatureState.Off) feature.setting?.let { AdaFact("Server reports", it) }
            }
        },
        confirmButton = { if (chat) AdaTextButton(chooseChat, Modifier.testTag("feature-closed-choose-chat")) { Text("Choose a chat") } else AdaTextButton(dismiss) { Text("Close") } },
        dismissButton = if (chat) ({ AdaTextButton(dismiss) { Text("Not now") } }) else null)
}

/** Shortcuts on the home screen; only features that would really open are offered. */
@Composable internal fun FeatureShortcuts(state: ChatState, open: (AdaFeature) -> Unit, explore: () -> Unit) {
    val picks = listOf("journal", "work", "study", "vision", "life", "observations", "selection", "bedtime")
    val ready = picks.mapNotNull { key -> adaFeatures.first { it.key == key }.takeIf { it.stateFor(state.capabilities, state.conversation != null) == AdaFeatureState.Ready } }.take(3)
    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Max), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        ready.forEach { feature -> Shortcut(feature.icon, feature.title.substringBefore(" and "), Modifier.weight(1f).fillMaxHeight().testTag("shortcut-${feature.key}")) { open(feature) } }
        Shortcut(AdaIcon.Explore, "All features", Modifier.weight(1f).fillMaxHeight().testTag("shortcut-explore"), explore)
    }
}

@Composable private fun Shortcut(icon: AdaIcon, title: String, modifier: Modifier, open: () -> Unit) {
    AdaPanel(modifier, open) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 12.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
            AdaIconTile(icon, size = 40.dp)
            Text(title, style = MaterialTheme.typography.labelMedium, maxLines = 2, overflow = TextOverflow.Ellipsis, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
    }
}
