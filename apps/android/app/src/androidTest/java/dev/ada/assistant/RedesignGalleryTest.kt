package dev.ada.assistant

import android.graphics.Bitmap
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import androidx.test.espresso.Espresso.closeSoftKeyboard
import androidx.test.platform.app.InstrumentationRegistry
import dev.ada.assistant.data.*
import dev.ada.assistant.ui.*
import java.io.File
import java.util.UUID
import org.junit.After
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test

private const val NOW = 1_798_540_000_000L
private const val HOUR = 3_600_000L
private fun id(n: Int) = UUID.fromString("00000000-0000-4000-8000-%012d".format(n))
private val area = id(2)
private val chat = id(3)
private val hash = "a".repeat(64)

/** Every value here is invented for screenshots. No server, account or saved chat is involved. */
private fun sampleApi(offered: () -> CapabilitiesDto): AdaApi {
    fun note(n: Int, source: String, title: String, text: String) = HistoryObservation(id(n), source, NOW - n * HOUR, title, text, true, 1)
    fun task(n: Int, kind: String, text: String, status: String, due: Long?) = WorkItemDto(WORK_PROTOCOL, id(n), area, 1,
        WorkFieldsDto(kind, text, status), due_at = due, overdue = false, provenance = "owner_created", sources = emptyList(), created_at = NOW - 48 * HOUR, updated_at = NOW - HOUR)
    fun access(version: String, source: String) = SourceAccess(version, source, area, 0, 1, 1, true, "Sample notice. Your own server supplies the real privacy text shown here.")
    fun event(n: Int, role: String, text: String, request: Int) = EventDto(id(n), role, text, if (role == "user") "user_explicit" else "model_generated", id(request), "completed", NOW - (60 - n) * 60_000L, id(n + 500))
    fun claim(n: Int, subject: String, predicate: String, value: String, kind: String) = ClaimDto(id(n), area, subject, predicate, value, kind, "active", NOW - n * HOUR,
        created_at = NOW - n * HOUR, origin = "user_asserted", evidence = EvidenceDto(id(n + 500), 0, value.length, value, hash))
    val conversation = ConversationDto(chat, "Planning the garden week", area, "project", PersonalitySnapshotDto("Ada", "warm", "medium", "medium"), "ada-baseline-v6", 1, NOW - 5 * HOUR)
    val rows = listOf(conversation, conversation.copy(id = id(4), title = "Reading list for January"), conversation.copy(id = id(5), title = "Fixing the bike light"))
    val answers: Map<String, (Array<Any?>) -> Any> = mapOf(
        "me" to { MeDto(id(1), "Sample Owner") },
        "capabilities" to { offered() },
        "personalities" to { listOf(PersonalityDto(id(6), "Ada", "warm", "medium", "medium"), PersonalityDto(id(7), "Focus", "direct", "low", "low")) },
        "scopes" to { listOf(ScopeDto(area, "Garden project", "project", NOW - 90 * HOUR), ScopeDto(id(8), "Personal", "personal", NOW - 99 * HOUR)) },
        "conversations" to { args -> if (args[2] == 0) rows else emptyList<ConversationDto>() },
        "conversation" to { conversation },
        "events" to { args -> if (args[3] == 0) listOf(
            event(10, "user", "What should I finish before the weekend?", 20),
            event(11, "assistant", "Two things are still open: ordering the seedlings and measuring the raised bed.\n\nThe seedlings have a Friday cut-off, so I would start there.", 20),
            event(12, "user", "Good. Keep the plan short, please.", 21),
            event(13, "assistant", "Short version:\n\n1. Order seedlings today.\n2. Measure the bed tomorrow morning.", 21)) else emptyList<EventDto>() },
        "claims" to { args -> if (args[3] == 0) listOf(claim(30, "Raised bed", "size", "2.4 by 1.2 metres", "fact"), claim(31, "Replies", "length", "Short, with numbered steps", "preference"),
            claim(32, "Seedlings", "supplier", "Order from the local nursery", "decision")) else emptyList<ClaimDto>() },
        "workItems" to { args -> if (args[2] == 0) listOf(task(40, "goal", "Have the raised bed planted by spring", "planned", null), task(41, "task", "Order seedlings", "planned", NOW + 30 * HOUR),
            task(42, "task", "Measure the raised bed", "done", null)) else emptyList<WorkItemDto>() },
        "schedulePolicy" to { SchedulePolicyDto("ada-scheduling-v1", 1, true, true, "foreground_in_app", false) },
        "schedules" to { listOf(ScheduleDto("ada-scheduling-v1", id(50), area, 1, "active", definition = ScheduleDefinitionDto(text = "Water the seedlings", timezone = "UTC",
            start_local = "2026-12-30T09:00:00", frequency = "daily", count = 5, expires_at = "2027-01-10T09:00:00Z"), next_at = NOW + 20 * HOUR, delivered = 1, missed = 0,
            consent_revision = 1, origin_kind = "owner", created_at = NOW - 24 * HOUR, updated_at = NOW - HOUR)) },
        "scheduleInbox" to { listOf(ScheduleInboxDto("ada-scheduling-v1", id(51), area, id(50), id(52), "reminder", "Water the seedlings", state = "unread",
            available_at = NOW - HOUR, expires_at = NOW + 72 * HOUR, created_at = NOW - HOUR)) },
        "sourceAccess" to { args -> access(PRIVATE_HISTORY, args[2] as String) },
        "privateSearch" to { args -> (args[2] as HistoryQuery).source.let { source -> HistoryPage(listOf(note(60, source, "Hand trowel", "On the shed shelf, left side"), note(61, source, "Seed tin", "Kitchen drawer, second from the top"))) } },
        "pendingCleanup" to { emptyList<HistoryCleanup>() },
        "lifeAccess" to { access(LIFE, "life") },
        "journalAccess" to { access(JOURNAL, "journal") },
        "journalPending" to { emptyList<JournalInterrupted>() },
        "journalSearch" to { JournalPage(listOf(JournalEntry(id(70), "2026-12-28.md", "2026-12-28", hash, "A slow Sunday", true), JournalEntry(id(71), "2026-12-26.md", "2026-12-26", hash, "Planning the beds", true)), 0, false) },
        "studyAccess" to { access(STUDY, "study") },
        "studyCards" to { StudyCards(listOf(StudyCard(id(80), 1, "Soil", 2, NOW - HOUR, NOW + 400 * HOUR, "new", true, "What does loam mix together?"))) },
        "personalAccess" to { args -> access(PERSONAL, args[2] as String) },
        "energyPage" to { EnergyPage(listOf(EnergyItem(id(85), 1, NOW - 3 * HOUR, NOW + 90 * HOUR, "steady", "stated", "report", "balanced", false)), 0, 0, 1, 6, "One check-in this week, and it was steady.") },
        "speakerStatus" to { SpeakerStatus(revision = 1, samples = 0, sessions = 0, replay_risk = true, private_audio = false) },
        "stationGrant" to { StationGrant(area, 0, id(90), stationActions - "project_public", true, System.currentTimeMillis() + HOUR, true) },
        "outreachMode" to { ModeChoice(area, "home", "home", "Chosen by you", 0, 1, true, false, false, false, "UTC", 1320, 480, speech_allowed = false, expires_at = System.currentTimeMillis() + HOUR) },
        "accounts" to { emptyList<ConnectedAccount>() },
        "selectionAccess" to { SelectionAccess(SELECTION, area, 0, 15000L) },
        "voiceInputs" to { emptyList<VoiceLineageDto>() },
        "documentUploads" to { emptyList<DocumentUploadDto>() },
        "reflectionPolicy" to { ReflectionPolicyDto("ada-reflection-v1", 1, ReflectionSettingsDto(), globally_enabled = false, scheduling_consent = false, summary_generation = false, foreground_idle_seconds = 0) },
        "curiosityPolicy" to { CuriosityPolicyDto("ada-curiosity-v1", 1, CuriositySettingsDto(), "UTC", 2, 10, 30, 0) },
        "entities" to { listOf(EntityDto(id(95), area, "Robin", "person", "robin", 1, created_at = NOW - 40 * HOUR, is_self = false), EntityDto(id(96), area, "Raised bed", "project", "raised bed", 1, created_at = NOW - 30 * HOUR, is_self = false)) },
        "sensorAccess" to { args -> SensorAccess(OBSERVATIONS, args[2] as String, area, 0, 1, 1, true, "Sample notice. Your own server supplies the real text.", origin = "dev.ada.sample") },
        "sensorTimeline" to { args -> SensorTimeline(area, args[2] as String, emptyList(), 0, 7, 0, 0, 0, 0, false) },
    )
    return java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader, arrayOf(AdaApi::class.java)) { _, method, args ->
        val list = method.genericParameterTypes.lastOrNull().toString().contains(Regex("ApiResult<(\\? extends )?java\\.util\\.List<"))
        answers[method.name]?.let { ApiResult.Success(it((args ?: emptyArray<Any?>()) as Array<Any?>)) }
            ?: if (list) ApiResult.Success(emptyList<Any>()) else ApiResult.Failure(ApiFailure.NotFound)
    } as AdaApi
}

private class GalleryStore : SessionStore {
    private var saved: StoredCredential? = null
    override suspend fun readCredential() = saved
    override suspend fun saveCredential(credential: StoredCredential) { saved = credential }
    override suspend fun clear() { saved = null }
    override suspend fun pending(identity: SessionIdentity): PendingMessage? = null
    override suspend fun savePending(message: PendingMessage) = Unit
    override suspend fun removePending(identity: SessionIdentity, requestId: UUID) = Unit
}

/** Opens every feature from Explore with sample data and saves pictures of it. Runs only in its own validation app. */
class RedesignGalleryTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()
    private lateinit var vm: ChatViewModel
    private var dark by mutableStateOf(true)
    private val everything = CapabilitiesDto("v1", chat = true, streaming = true, tools = true, structured_memory = true, memory_writes = "explicit", memory_in_chat = true,
        memory_retrieval = "lexical", memory_citations = true, retrieval_traces = true, chat_prompt_version = "ada-baseline-v6", automatic_memory_extraction = false,
        historical_memory_queries = true, private_project_scopes = true, shared_scopes = false, edge_inference = false, personality_isolation = true, authority = "server",
        provider = "local", model = "sample-model", document_ingestion = "text_markdown_v1", document_uploads = true, document_retrieval = true, document_citations = true, document_max_bytes = 65536,
        scoped_entities = true, entity_writes = true, entity_resolution = "explicit_aliases_v1", memory_proposals = "selected_sources_v1", memory_review = true, memory_provenance = "review-v1",
        agent_tools = "approval_read_only_v1", agent_protocol = "ada-agent-v1", agent_registry = selectedAgentTools.toList(), episodes = "source_linked_v1", consolidation_jobs = "bounded_jobs_v1",
        stream_protocol = "ada-stream-v1", generation_cancellation = true, voice_input = VOICE_PROTOCOL, web_research = "ada-web-research-v1", curiosity_protocol = "ada-curiosity-v1",
        reflection_protocol = "ada-reflection-v1", scheduling_protocol = "ada-scheduling-v1", work_protocol = WORK_PROTOCOL, device_draft_sync = EDGE_PROTOCOL, playback_protocol = LAPTOP_SPEECH,
        observation_protocol = OBSERVATIONS, bedtime_protocol = BEDTIME, connected_protocol = CONNECTED, outreach_protocol = OUTREACH, station_protocol = STATION, personal_protocol = PERSONAL,
        energy_checkins = true, study_protocol = STUDY, selection_protocol = SELECTION, debate_protocol = DEBATE, frame_protocol = FRAME, life_protocol = LIFE, hands_free_voice = HANDS_FREE,
        speech_protocol = LAPTOP_SPEECH, history_protocol = PRIVATE_HISTORY, journal_protocol = JOURNAL)
    private var offered = everything

    @Before fun sampleHost() {
        assumeTrue(compose.activity.packageName == "dev.ada.validation.gallery.debug")
        vm = ViewModelProvider(compose.activity, object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST") override fun <T : androidx.lifecycle.ViewModel> create(modelClass: Class<T>): T =
                ChatViewModel(sampleApi { offered }, GalleryStore(), true) as T
        })[ChatViewModel::class.java]
        compose.runOnUiThread {
            compose.activity.window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
            compose.activity.enableEdgeToEdge(SystemBarStyle.dark(android.graphics.Color.TRANSPARENT), SystemBarStyle.dark(android.graphics.Color.TRANSPARENT))
        }
        compose.runOnIdle { vm.voice.attachAudio(InstrumentedVoiceCapture(), InstrumentedVoicePlayback()); vm.observeForeground(true) }
        compose.setContent {
            CompositionLocalProvider(LocalAdaMotionEnabled provides false) { AdaTheme(dark = dark) { AdaAppFrame { ChatApp(vm) {} } } }
        }
    }
    @After fun leave() { if (::vm.isInitialized) compose.runOnIdle { vm.disconnect() } }

    private fun shot(name: String, panel: Boolean = false) {
        closeSoftKeyboard(); compose.waitForIdle()
        // A panel is its own window, which Compose capture misses, so photograph the whole emulator screen for it.
        val picture = if (panel) InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot()
            else compose.onAllNodes(isRoot()).onFirst().captureToImage().asAndroidBitmap()
        File(compose.activity.filesDir, "gallery-${if (dark) "dark" else "light"}-$name.png").outputStream().use { assertTrue(picture.compress(Bitmap.CompressFormat.PNG, 100, it)) }
    }
    private fun signIn() {
        compose.runOnIdle { vm.connect("http://localhost:8000", "synthetic-gallery-token") }
        compose.waitUntil(10_000) { vm.state.value.account != null && vm.state.value.conversations.items.isNotEmpty() && !vm.state.value.scopes.loading }
    }
    private fun openChat() {
        compose.runOnIdle { vm.openConversation(chat) }
        compose.waitUntil(10_000) { vm.state.value.events.items.isNotEmpty() }
    }
    private fun main(isDark: Boolean) {
        compose.runOnIdle { dark = isDark }
        shot("01-sign-in"); signIn(); shot("02-home")
        openChat(); shot("03-chat")
        compose.runOnIdle { vm.navigate(ChatDestination.Explore) }; shot("04-explore")
        compose.runOnIdle { vm.navigate(ChatDestination.Settings) }; shot("05-settings")
    }

    @Test fun darkMainScreens() = main(true)
    @Test fun lightMainScreens() = main(false)

    /** The point of Explore: with the server offering everything, each tile opens its own screen and Back returns here. */
    @Test fun everyFeatureOpensFromExploreAndReturns() {
        signIn(); openChat()
        val problems = mutableListOf<String>()
        adaFeatures.filter { it.destination !in setOf(ChatDestination.Chat, ChatDestination.Conversations) }.forEach { feature ->
            compose.runOnIdle { vm.navigate(ChatDestination.Explore) }
            compose.onNodeWithTag("explore-list").performScrollToNode(hasTestTag("feature-${feature.key}"))
            compose.onNodeWithTag("feature-${feature.key}").performClick(); compose.waitForIdle()
            if (vm.state.value.destination != feature.destination) { problems += "${feature.key} did not open"; return@forEach }
            shot("feature-${feature.key}")
            compose.runOnIdle { vm.back() }; compose.waitForIdle()
            if (vm.state.value.destination != ChatDestination.Explore && feature.destination !in setOf(ChatDestination.Memory, ChatDestination.Documents)) problems += "${feature.key} did not return to Explore"
        }
        assertTrue(problems.joinToString("; "), problems.isEmpty())
    }

    /** Features that open inside a chat or over the app, instead of on a screen of their own. */
    @Test fun chatToolsOpenFromExplore() {
        signIn(); openChat()
        val problems = mutableListOf<String>()
        val inside = adaFeatures.filter { it.destination in setOf(ChatDestination.Chat, ChatDestination.Conversations) }
        assertEquals(setOf("voice", "hands-free", "laptop-dictation", "laptop-voice", "offline", "modes"), inside.map { it.key }.toSet())
        inside.forEach { feature ->
            compose.runOnIdle { vm.navigate(ChatDestination.Explore) }; compose.waitForIdle()
            compose.onNodeWithTag("explore-list").performScrollToNode(hasTestTag("feature-${feature.key}"))
            compose.onNodeWithTag("feature-${feature.key}").performClick(); compose.waitForIdle()
            if (feature.panel == null) {
                if (vm.state.value.destination != ChatDestination.Chat || compose.onAllNodesWithText("Laptop", substring = true).fetchSemanticsNodes().isEmpty()) problems += "${feature.key} shows no control in the chat"
                shot("chat-${feature.key}")
            } else {
                if (compose.onAllNodes(isDialog()).fetchSemanticsNodes().isEmpty()) problems += "${feature.key} opened no panel"
                else { shot("chat-${feature.key}", panel = true); androidx.test.espresso.Espresso.pressBack(); compose.waitForIdle() }
                if (compose.onAllNodes(isDialog()).fetchSemanticsNodes().isNotEmpty()) problems += "${feature.key} did not close"
            }
        }
        assertTrue(problems.joinToString("; "), problems.isEmpty())
    }

    /** Past the first card: picks a scope and shows what each private feature then offers. */
    @Test fun openedFeaturesShowTheirContent() {
        signIn(); openChat()
        val problems = mutableListOf<String>()
        listOf("journal" to null, "life" to null, "study" to null, "station" to null, "selection" to null, "bedtime" to null, "work" to null,
            "private-history" to "Where I left it", "personal" to "My energy", "observations" to "Steps").forEach { (key, source) ->
            compose.runOnIdle { vm.navigate(ChatDestination.Explore) }
            compose.onNodeWithTag("explore-list").performScrollToNode(hasTestTag("feature-$key"))
            compose.onNodeWithTag("feature-$key").performClick(); compose.waitForIdle()
            if (compose.onAllNodesWithTag("scope-preview").fetchSemanticsNodes().isEmpty()) problems += "$key has a blank first screen"
            compose.onNode(hasText("Garden project") and hasClickAction()).performClick(); compose.waitForIdle()
            source?.let { compose.onNode(hasText(it) and hasClickAction()).performClick(); compose.waitForIdle() }
            if (compose.onAllNodesWithTag("scope-preview").fetchSemanticsNodes().isNotEmpty()) problems += "$key kept its first screen after a scope was chosen"
            shot("open-$key")
        }
        assertTrue(problems.joinToString("; "), problems.isEmpty())
    }

    @Test fun aFeatureTheServerDoesNotOfferSaysSoAndStaysClosed() {
        offered = everything.copy(debate_protocol = "disabled"); signIn(); openChat()
        compose.runOnIdle { vm.navigate(ChatDestination.Explore) }
        compose.onNodeWithTag("explore-list").performScrollToNode(hasTestTag("feature-debate"))
        compose.onNodeWithTag("feature-debate").performClick()
        compose.onNodeWithTag("feature-closed-dialog").assertIsDisplayed()
        assertEquals(ChatDestination.Explore, vm.state.value.destination)
    }
}
