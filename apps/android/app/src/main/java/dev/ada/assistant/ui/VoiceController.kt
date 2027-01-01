package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import dev.ada.assistant.audio.*
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.withLock

enum class SpeechAvailability { Available, UnsupportedDevice, NoMicrophone, NoEngine }
enum class VoicePhase { Idle, Permission, Checking, Recording, Transcribing, Review, Denied, Interrupted, Unavailable, Error }
data class SpeechVoice(val id: String, val label: String, val language: String)
private const val BUTTON_SILENCE_MS = 10_000L
const val VOICE_PREVIEW_TEXT = "Hello, I’m ADA, your AI assistant. We can take this one step at a time."

internal fun preferredVoice(voices: List<SpeechVoice>, language: String, selected: String?): String? {
    // The laptop's voice is there only while the laptop offers it. ADA keeps speaking without it.
    if (selected != null && !(selected == LAPTOP_BREEZE && voices.none { it.id == selected })) return voices.firstOrNull { it.id == selected }?.id
    val matching = voices.filter { it.language.equals(language, true) }
    return listOf(BROOKLYN_VOICE, "neural/1").firstOrNull { id -> matching.any { it.id == id } } ?: matching.firstOrNull()?.id
}
interface SpeechCapture {
    val longForm: Boolean get() = false
    val longFormAvailable: Boolean get() = false
    val modelSha256: String? get() = null
    val engineId: String get() = if (longForm) LONG_VOICE_ENGINE else "android_on_device"
    /** Milliseconds without speech while recording, or null when this recorder cannot tell. */
    val quietMs: Long? get() = null
    fun prepare() {}
    fun selectLongForm(enabled: Boolean): Boolean = !enabled
    fun transcriptSegments(): List<TranscriptSegmentDto> = emptyList()
    fun capturedDurationMs(): Long? = null
    val adapterInfo: SpeechAdapterInfo get() = SpeechAdapterInfo(PLATFORM_ASR_ADAPTER, SpeechTask.Asr)
    val availability: SpeechAvailability
    val version: String
    fun start(language: String, listener: CaptureListener)
    fun stop()
    fun cancel()
    fun close()
}
interface CaptureListener {
    fun checkpoint(segments: List<TranscriptSegmentDto>, duration: Long, saved: (Boolean) -> Unit) { saved(false) }
    fun ready()
    fun ended()
    fun partial(text: String) {}
    fun result(text: String)
    fun failed(code: String)
}
interface SpeechPlayback {
    val adapterInfo: SpeechAdapterInfo get() = SpeechAdapterInfo(PLATFORM_TTS_ADAPTER, SpeechTask.Tts)
    fun initialize(ready: (List<SpeechVoice>) -> Unit)
    fun play(text: String, voice: String, speed: Float, finished: (String?) -> Unit)
    /** Lets this player speak with the laptop's voice, or no longer. False when it cannot. */
    fun laptopVoice(open: ((String) -> LaptopSound)?, report: (LaptopReport) -> Unit): Boolean = false
    fun stop()
    fun close()
}
data class VoiceState(val enabled: Boolean = false, val availability: SpeechAvailability = SpeechAvailability.NoEngine,
    val longFormEnabled: Boolean = false, val longFormAvailable: Boolean = false, val longFormSupported: Boolean = false,
    val conversationPlayback: Boolean = false, val conversationStyle: String = "listen",
    val localModelsIncluded: Boolean = false, val localModelsInstalled: Boolean = false, val modelWork: Boolean = false,
    val captureAdapter: SpeechAdapterInfo? = null, val playbackAdapter: SpeechAdapterInfo? = null,
    val phase: VoicePhase = VoicePhase.Idle, val durationMs: Long = 0,
    val language: String = "en-US", val draft: VoiceDraft? = null, val partialText: String? = null,
    val savedDraftConversation: UUID? = null, val savedDraftTranscript: UUID? = null,
    val saving: Boolean = false, val draftLoading: Boolean = false, val permissionPermanent: Boolean = false,
    val voices: List<SpeechVoice> = emptyList(), val voiceId: String? = null, val speed: Float = 1f,
    /** "ready", "starting", "off" or "away" while the laptop's voice is chosen. */
    val laptopVoice: String? = null, val laptopReport: LaptopReport? = null,
    val playing: Boolean = false, val playbackLoading: Boolean = false, val playbackRequest: UUID? = null,
    val history: List<VoiceLineageDto> = emptyList(), val historyLoading: Boolean = false,
    val lineage: VoiceLineageDto? = null, val longLineage: LongVoiceLineageDto? = null, val lineageRequest: UUID? = null,
    val fault: ApiFailure? = null, val notice: String? = null, val wakeNotice: String? = null,
    val stopsOnPause: Boolean = false,
    /** Why the last tap could not do what was asked, shown beside the message box. */
    val hint: String? = null) {
    /** The stronger model is on this phone, so Chat can offer its own microphone button. */
    val fluent: Boolean get() = enabled && longFormEnabled && captureAdapter?.id == SPOKEN_PARAKEET
    val keepScreenOn: Boolean get() = (longFormEnabled && phase == VoicePhase.Recording) || wakeNotice != null
    override fun toString() = "VoiceState(redacted)"
}

/** Generated input is a separate encrypted review draft. This controller never submits a turn. */
class VoiceController(private val api: AdaApi, private val store: SessionStore,
    private val scope: CoroutineScope, private val unauthorized: () -> Unit,
    private val now: () -> Long = System::currentTimeMillis) {
    private val mutable = MutableStateFlow(VoiceState()); val state = mutable.asStateFlow()
    private var features: CapabilitiesDto? = null
    private var connection: ConnectionCredential? = null; private var identity: SessionIdentity? = null
    private var conversation: UUID? = null; private var scopeId: UUID? = null
    private var visible = false; private var foreground = true; private var pending = false
    private var epoch = 0L; private var selection = 0L; private var captureKey = 0L; private var playbackKey = 0L; private var audioKey = 0L
    private var input: SpeechCapture? = null; private var output: SpeechPlayback? = null
    private var started = 0L; private var checkingStarted = 0L; private var stoppedAt = 0L
    private var timer: Job? = null; private var saver: Job? = null; private var playerJob: Job? = null
    private var recoveryNeeded = false
    private var permissionDialog = false
    private var permissionDecision: Pair<Boolean, Boolean>? = null
    private var recordingPrefix = ""
    /** The draft being added to. It is on screen as text while recording and comes back if nothing is added. */
    private var continuing: VoiceDraft? = null
    private var heard = ""
    private var heardAt: Long? = null
    val quietMs get() = input?.quietMs
    private var capturedCheckpoint = false
    private var activeTranscript: UUID?=null
    private val captureStorage = kotlinx.coroutines.sync.Mutex()
    private var runtime: LocalSpeechRuntime?=null
    private var sessionRenewing=false
    private var privateReadKey=0L
    private var restoreRecordingMode:Pair<SessionIdentity,Boolean>?=null
    private var connected=false
    private var mail=false
    /** Words that must go to a temporary answer and never into a stored draft. */
    private fun temporary(text:String)=connected && (temporaryIntent(text) || follows(text) || mail && mailQuestion(text))
    /** A short follow-up to the calendar answer on screen. */
    var follows:(String)->Boolean={false}
    /** Takes a spoken calendar question for a temporary answer. False leaves it unanswered. */
    var askCalendar:(String)->Boolean={false}
    private var serverVoiceInput=false
    // A mode choice belongs to the verified session. Selecting a decoder never opens the mic.
    private var shortByChoice = false

    private fun preferContinuous() = !shortByChoice && runtime?.installed == true &&
        state.value.longFormSupported && input?.longFormAvailable == true

    private fun selectRecorder(continuous: Boolean): Boolean {
        val capture = input ?: return !continuous
        if (capture.longForm == continuous) return true
        return capture.selectLongForm(continuous) && capture.longForm == continuous
    }
    fun attachRuntime(value: LocalSpeechRuntime) { runtime=value; update { it.copy(localModelsIncluded=value.available,localModelsInstalled=value.installed,longFormAvailable=value.installed) } }
    fun installModels(remove: Boolean=false) {
        val engine=runtime ?: return
        if(identity==null || !visible || !foreground || captureActive || state.value.modelWork || state.value.draft != null) return
        stopPlayback(); WakeAuthority.revoke(); input?.selectLongForm(false)
        val e=epoch
        update { it.copy(modelWork=true, longFormEnabled=false, notice="Checking local speech files…") }
        scope.launch {
            val success=withContext(Dispatchers.IO) { try { if(remove) engine.remove() else engine.install(); true } catch (_: Exception) { false } }
            // The install belongs to this account and device, not to the chat open when it began.
            if (epoch != e || identity == null) return@launch
            if (success && !remove) shortByChoice = false
            val selected = selectRecorder(preferContinuous())
            update { it.copy(modelWork=false,localModelsInstalled=engine.installed,longFormAvailable=engine.installed,
                enabled=serverVoiceInput && selected,longFormEnabled=input?.longForm==true,
                availability=input?.availability ?: SpeechAvailability.NoEngine,captureAdapter=input?.adapterInfo,
                language=if(input?.longForm==true) "en-US" else it.language,
                notice=when {
                    !success -> "Could not change speech files. Stop audio, check free space and retry."
                    !selected -> "Continuous recording could not start. Verify your local files."
                    remove -> "Local files removed. Android short recording may stop on silence."
                    input?.longForm == true -> "Continuous recording ready."
                    else -> "Local files verified. This server does not offer continuous recording."
                }) }
            val key = audioKey
            output?.initialize { voices -> if(epoch == e && key == audioKey) { installedVoices = voices; showVoices() } }
        }
    }
    private var selectedVoice: String? = null
    private var installedVoices: List<SpeechVoice> = emptyList()
    private var laptopOffered = false
    private var laptopJob: Job? = null
    private var saveLaptop: (Boolean) -> Unit = {}
    fun rememberLaptop(chosen: Boolean, save: (Boolean) -> Unit) { saveLaptop = save; if (chosen && selectedVoice == null) selectedVoice = LAPTOP_BREEZE }
    private fun showVoices() {
        val voices = installedVoices + if (laptopOffered) listOf(SpeechVoice(LAPTOP_BREEZE, "Breeze · from your laptop", "en-US")) else emptyList()
        update { it.copy(voices = voices, voiceId = preferredVoice(voices, it.language, selectedVoice)) }
    }
    private fun offerLaptop(c: ConnectionCredential?, features: CapabilitiesDto?) {
        val open: ((String) -> LaptopSound)? = if (c == null || features?.laptop_voice != LAPTOP_VOICE) null else { text -> api.laptopSound(c, text) }
        laptopOffered = output?.laptopVoice(open) { report ->
            if (identity != null) { update { it.copy(laptopReport = report) }; if (report.problem != null) readyLaptop() }
        } == true && open != null
        showVoices()
        readyLaptop()
    }
    /** Breeze needs about a minute to start, so the laptop is asked before there is something to say. */
    private fun readyLaptop() {
        laptopJob?.cancel()
        val c = connection
        if (c == null || !laptopOffered || !foreground || state.value.voiceId != LAPTOP_BREEZE) { update { it.copy(laptopVoice = null) }; return }
        laptopJob = scope.launch {
            repeat(60) {
                val found = (api.prepareLaptopVoice(c) as? ApiResult.Success)?.value?.state ?: "away"
                update { it.copy(laptopVoice = found) }
                if (found == "ready" || found == "away") return@launch
                delay(3000)
            }
        }
    }
    private fun update(f: (VoiceState) -> VoiceState) { mutable.value = f(state.value) }
    private fun current(e: Long, s: Long) = e == epoch && s == selection && identity != null
    fun attachAudio(recorder: SpeechCapture, player: SpeechPlayback) {
        detachAudio(); input = recorder; output = player
        val selected = selectRecorder(identity != null && (state.value.longFormEnabled || preferContinuous() ||
            (recorder.longForm && !shortByChoice && state.value.longFormSupported)))
        update { it.copy(availability = recorder.availability, captureAdapter = recorder.adapterInfo,
            playbackAdapter = player.adapterInfo, longFormAvailable = recorder.longFormAvailable,
            longFormEnabled = recorder.longForm, enabled = serverVoiceInput && selected) }
        val key = audioKey
        offerLaptop(connection, features)
        player.initialize { voices -> if (key == audioKey) { installedVoices = voices; showVoices(); readyLaptop() } }
    }
    fun detachAudio() { audioKey++; interruptCapture(); stopPlayback(); input?.close(); output?.close(); input = null; output = null; installedVoices = emptyList(); laptopOffered = false; laptopJob?.cancel(); update { it.copy(voices = emptyList(), voiceId = null, captureAdapter = null, playbackAdapter = null, availability = SpeechAvailability.NoEngine) } }
    fun reset(preserveWake:Boolean=false) {
        connected=false
        mail=false
        serverVoiceInput=false
        if(preserveWake) identity?.let {restoreRecordingMode=it to state.value.longFormEnabled} else restoreRecordingMode=null
        sessionRenewing=false;privateReadKey++
        if(!preserveWake) {
            shortByChoice=false
            WakeAuthority.revoke()
        }
        input?.selectLongForm(false)
        epoch++; selection++; recoveryNeeded = false; saver?.cancel(); interruptCapture(); stopPlayback(); connection = null; identity = null
        conversation = null; scopeId = null; visible = false; pending = false
        mutable.value = VoiceState(availability = input?.availability ?: SpeechAvailability.NoEngine,
            localModelsIncluded=runtime?.available==true,localModelsInstalled=runtime?.installed==true,longFormAvailable=runtime?.installed==true,
            captureAdapter = input?.adapterInfo, playbackAdapter = output?.adapterInfo,
            voices = state.value.voices, voiceId = state.value.voiceId)
        features = null; offerLaptop(null, null)
    }
    fun setVerifiedSession(c: ConnectionCredential, verified: SessionIdentity, features: CapabilitiesDto) {
        val keepShort = shortByChoice && (identity == verified || restoreRecordingMode?.first == verified)
        val previouslyContinuous = restoreRecordingMode?.takeIf {it.first==verified}?.second ?: (identity==verified && state.value.longFormEnabled)
        val selected = previouslyContinuous || (!keepShort && features.hasLongVoice() && runtime?.installed == true)
        reset(WakeAuthority.listener()?.let { it.identity==verified && it.dataEpoch==c.dataEpoch }==true); connection = c; identity = verified
        this.features = features; offerLaptop(c, features)
        connected=features.connected_protocol==CONNECTED
        mail=features.gmail_read && features.mail_questions==MAIL_ASK
        serverVoiceInput=features.hasVoiceInput()
        shortByChoice = keepShort
        val restored=!selected || (features.hasLongVoice() && input?.longFormAvailable==true && selectRecorder(true))
        update { it.copy(enabled = features.hasVoiceInput() && restored, longFormSupported = features.hasLongVoice(), longFormAvailable = input?.longFormAvailable == true, longFormEnabled = input?.longForm == true,
            availability=input?.availability ?: SpeechAvailability.NoEngine,captureAdapter=input?.adapterInfo,
            notice=if(restored) null else "Continuous recording is unavailable. Reinstall local speech files or reconnect before explicitly choosing Android short recording.") }
    }
    /** Same verified owner/epoch/scope only; renewal must not reset an owned mic gesture. */
    fun renewCaptureSession(c:ConnectionCredential,verified:SessionIdentity,features:CapabilitiesDto,row:ConversationDto):Boolean {
        if(identity!=verified || connection?.dataEpoch!=c.dataEpoch || conversation!=row.id || scopeId!=row.scope_id ||
            !foreground || !visible || !state.value.longFormEnabled || !features.hasLongVoice() || !features.hasVoiceInput()) return false
        connected=features.connected_protocol==CONNECTED
        mail=features.gmail_read && features.mail_questions==MAIL_ASK
        this.features=features;offerLaptop(c,features)
        connection=c;sessionRenewing=false;serverVoiceInput=features.hasVoiceInput()
        update {it.copy(history=emptyList(),historyLoading=false,lineage=null,longLineage=null,lineageRequest=null)}
        return true
    }
    fun hidePrivatePlayback() {sessionRenewing=true;privateReadKey++;stopPlayback();update {it.copy(history=emptyList(),historyLoading=false,lineage=null,longLineage=null,lineageRequest=null)}}
    fun longForm(enabled: Boolean) {
        if (captureActive || state.value.modelWork || state.value.draft != null || (enabled && !state.value.longFormSupported)) return
        if (input?.selectLongForm(enabled) == true) {
            shortByChoice = !enabled
            update { it.copy(enabled=serverVoiceInput,longFormEnabled=enabled,availability=input?.availability ?: SpeechAvailability.NoEngine,captureAdapter=input?.adapterInfo,language="en-US",notice=null) }
        }
    }
    fun conversationPlayback(enabled: Boolean) { stopPlayback(); update { it.copy(conversationPlayback=enabled) } }
    fun conversationStyle(style: String) { if(style in setOf("listen", "questions", "suggestions")) update { it.copy(conversationStyle=style) } }
    fun chooseContext(start: Int, end: Int) {
        val draft = state.value.draft ?: return
        if (!draft.transcript.isLong()) return
        val next = draft.copy(contextStart=start,contextEnd=end,approved=false)
        if (next.contextText() == null) { update { it.copy(notice="Select an exact excerpt of up to 4,000 characters for this reply.") }; return }
        update { it.copy(draft=next) }; persist(next)
    }
    fun context(row: ConversationDto?, show: Boolean, hasPending: Boolean) {
        pending = hasPending
        if (hasPending && state.value.phase == VoicePhase.Permission) interruptCapture()
        if (!show && visible) { interruptCapture(); stopPlayback() }
        visible = show
        if (conversation == row?.id && scopeId == row?.scope_id) {
            if (recoveryNeeded && visible && foreground) restoreDraft()
            return
        }
        selection++; if(WakeAuthority.listener()?.let { it.identity==identity && it.conversation==row?.id && it.scope==row.scope_id }!=true) WakeAuthority.revoke(); interruptCapture(); stopPlayback(); saver?.cancel()
        conversation = row?.id; scopeId = row?.scope_id
        update { it.copy(draft = null, savedDraftConversation = null, savedDraftTranscript = null, phase = VoicePhase.Idle, saving = false, history = emptyList(), historyLoading = false, lineage = null, longLineage = null, lineageRequest = null, fault = null, notice = null, hint = null) }
        restoreDraft()
        if (state.value.enabled) refreshHistory()
    }
    private fun restoreDraft() {
        val verified = identity ?: return; val cid = conversation ?: return; val sid = scopeId ?: return
        recoveryNeeded = false
        val e = epoch; val s = selection
        update { it.copy(draftLoading = true) }
        scope.launch {
            try {
                val saved = store.voiceDraft(verified)
                if (!current(e, s)) return@launch
                update { it.copy(draftLoading = false) }
                if (saved != null) {
                    validateVoiceDraft(saved)
                    if (saved.conversationId == cid && saved.scopeId == sid) update { it.copy(draft = saved, savedDraftConversation = null, savedDraftTranscript = null, phase = VoicePhase.Review, notice = "Saved voice draft restored for review. Nothing was sent.") }
                    else update { it.copy(savedDraftConversation = saved.conversationId, savedDraftTranscript = saved.transcript.transcript_id, notice = "A saved voice draft belongs to another conversation. Open or discard it before recording here.") }
                } else if (state.value.draft == null) {
                    update { it.copy(savedDraftConversation = null, savedDraftTranscript = null, phase = VoicePhase.Idle) }
                }
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { if (current(e, s)) update { it.copy(draftLoading = false, notice = "Voice draft recovery is unavailable. Reconnect before recording.", fault = ApiFailure.IncompatibleContract) } }
        }
    }
    fun observeForeground(active: Boolean) {
        foreground = active
        if (!active) {
            if (!(permissionDialog && state.value.phase == VoicePhase.Permission)) interruptCapture()
            stopPlayback()
            if (state.value.saving) { recoveryNeeded = true; saver?.cancel(); update { it.copy(draft = null, saving = false, phase = VoicePhase.Interrupted, notice = "The voice draft was hidden while storage was finishing. Reopen this conversation to check the encrypted saved draft. Nothing was sent.") } }
        }
        readyLaptop()
        if (active && recoveryNeeded && visible) restoreDraft()
        if (active) permissionDecision?.let { permissionResult(it.first,it.second) }
    }
    /** The OS prompt may pause this same visible activity; it is not microphone capture. */
    fun permissionDialogLaunched() {
        if (state.value.phase == VoicePhase.Permission && foreground && visible && identity != null && !pending) permissionDialog = true
    }
    /** A stopped activity is a real departure, including Home while the prompt is open. */
    fun permissionHostStopped() { if (state.value.phase == VoicePhase.Permission) interruptCapture() }
    val captureActive get() = state.value.phase in setOf(VoicePhase.Permission, VoicePhase.Checking, VoicePhase.Recording, VoicePhase.Transcribing)
    /** Why recording cannot start now, shown in Voice controls; null when silent. */
    private fun recordingBlocked(): String? = when {
        !state.value.enabled -> null // Voice controls already explain the unavailable state.
        identity == null -> "Sign in before recording."
        conversation == null -> "Open a conversation before recording."
        pending -> "Wait for the current reply to finish before recording."
        state.value.draftLoading -> "Checking the saved voice draft. Try again in a moment."
        state.value.fault == ApiFailure.IncompatibleContract -> "Voice drafts are unavailable. Reconnect before recording."
        state.value.draft?.let(::canContinue) == false -> "Send or discard these words before recording again."
        state.value.saving -> "Still saving. Try again in a moment."
        state.value.savedDraftConversation != null -> "A saved voice draft belongs to another conversation. Open or discard it before recording here."
        recoveryNeeded -> "Reopen this conversation to check its saved voice draft before recording."
        else -> null
    }
    /** One message can be spoken in several goes, as long as the same model heard all of it. */
    private fun canContinue(draft: VoiceDraft): Boolean {
        val recorder = input ?: return false; val spoken = draft.transcript
        return recorder.longForm && spoken.engine_id == recorder.engineId && spoken.modelSha256 == recorder.modelSha256 &&
            spoken.engine_version == recorder.version && !draft.approved && spoken.segments.size < 500 && spoken.duration_ms < LONG_VOICE_DURATION - 60_000
    }
    fun requestRecording(typed: String = "", stopOnPause: Boolean = false): Boolean {
        val earlier = state.value.draft
        val prefix = earlier?.reviewedText ?: typed
        if (!visible || !foreground || captureActive || state.value.modelWork) return false
        if (!state.value.enabled || identity == null || conversation == null || pending || state.value.draftLoading || state.value.fault == ApiFailure.IncompatibleContract || state.value.saving || (earlier != null && !canContinue(earlier)) || state.value.savedDraftConversation != null || recoveryNeeded) {
            recordingBlocked()?.let { reason -> update { it.copy(notice = reason, hint = reason) } }
            return false
        }
        if (input?.availability != SpeechAvailability.Available) { update { it.copy(phase = VoicePhase.Unavailable, notice = "On-device speech input is unavailable. Text entry remains available.") }; return false }
        if (!voiceLanguageValid(state.value.language)) { update { it.copy(fault = ApiFailure.Validation, notice = "Choose a valid language tag, such as en-US or hi-IN.") }; return false }
        if (prefix.isNotEmpty() && !voiceTextValid(prefix, if (earlier != null) LONG_VOICE_TEXT else 4000) && !(prefix.isBlank() && prefix.length <= 4000)) { update { it.copy(fault = ApiFailure.Validation, notice = "Shorten or clear the typed draft before recording.") }; return false }
        permissionDialog = false; permissionDecision = null
        recordingPrefix = prefix; capturedCheckpoint = false; continuing = earlier
        captureKey++; stopPlayback(); update { it.copy(phase = VoicePhase.Permission, draft = null, partialText = earlier?.reviewedText, fault = null, notice = null, hint = null, durationMs = 0, stopsOnPause = stopOnPause) }; return true
    }
    fun permissionResult(granted: Boolean, permanent: Boolean = false) {
        if (state.value.phase != VoicePhase.Permission || !visible || identity == null || pending || !state.value.enabled) return
        if (!foreground) {
            if (permissionDialog) permissionDecision = granted to permanent
            return
        }
        permissionDialog = false; permissionDecision = null
        if (!granted) { update { it.copy(phase = VoicePhase.Denied, permissionPermanent = permanent, notice = if (permanent) "Microphone access is blocked. Enable it in Android app settings or type your message." else "Microphone access was denied. You can retry or type your message.") }; keepEarlier(); return }
        val recorder = input ?: return; val verified = identity ?: return
        val cid = conversation ?: return; val sid = scopeId ?: return
        val e = epoch; val s = selection; val key = captureKey; val language = state.value.language; val prefix = recordingPrefix
        fun allowed() = current(e,s) && key == captureKey && foreground && visible
        val earlier = continuing
        fun whole(id: UUID, duration: Long, text: String, segments: List<TranscriptSegmentDto>) =
            earlier?.transcript?.continued(segments, duration) ?: TranscriptInputDto(id,recorder.engineId,recorder.version,language,duration,text,
                if(recorder.longForm) recorder.modelSha256 else null,segments)
        started = 0; stoppedAt = 0; checkingStarted = now(); heard = ""; heardAt = null
        update { it.copy(phase = VoicePhase.Checking, permissionPermanent = false, notice = "Checking on-device language support") }
        recorder.start(language, object : CaptureListener {
            private val transcriptId = (earlier?.transcript?.transcript_id ?: UUID.randomUUID()).also { activeTranscript=it }
            override fun checkpoint(segments: List<TranscriptSegmentDto>, duration: Long, saved: (Boolean) -> Unit) {
                if (!allowed() || !recorder.longForm) { saved(false); return }
                val text = segments.joinToString(" ") { it.text }
                // Calendar and mail words are never stored. Keep listening, so the rest is heard too.
                if(temporary(combineVoiceText(prefix,text))) {saved(true);return}
                val transcript = whole(transcriptId,duration,text,segments)
                val draft = VoiceDraft(verified,cid,sid,transcript,combineVoiceText(prefix,text),conversationStyle=state.value.conversationStyle)
                scope.launch {
                    var success = false
                    try {
                        captureStorage.lock()
                        try { if (allowed()) { store.saveVoiceDraft(draft); capturedCheckpoint=true; success=true } }
                        finally { captureStorage.unlock() }
                    } catch (_: Exception) { }
                    saved(success)
                }
            }
            override fun ready() { if (allowed()) { started = now(); update { it.copy(phase = VoicePhase.Recording, notice = "Recording on device. Tap Stop, then edit and Send. Discard abandons this recording.") } } }
            override fun ended() { if (allowed()) { stoppedAt = now(); update { it.copy(phase = VoicePhase.Transcribing, notice = "Finishing the on-device transcript") } } }
            override fun partial(text: String) {
                if (allowed() && state.value.phase == VoicePhase.Recording && voiceTextValid(text,if(recorder.longForm) LONG_VOICE_TEXT else 4000)) {
                    val key = spokenKey(text)
                    if (key.isNotEmpty() && key != heard) { heard = key; heardAt = now() }
                    update { it.copy(partialText = combineVoiceText(prefix, text)) }
                }
            }
            override fun failed(code: String) {
                if (!allowed()) return
                captureKey++; timer?.cancel(); recorder.cancel()
                if (capturedCheckpoint) { continuing=null; recoveryNeeded=true; restoreDraft() }
                update { it.copy(phase = VoicePhase.Error, partialText = null, notice = when(code) {
                    "language_unavailable" -> "This language is not installed for on-device recognition. Choose another language or type your message."
                    "support_unavailable" -> "Installed on-device language support could not be verified. You can type your message or try another engine configuration."
                    "permission_lost" -> "Microphone permission was removed. Recording stopped."
                    "interrupted" -> "Audio input was interrupted. The recording was discarded."
                    "no_match" -> "No transcript was recognized. Try again or type your message."
                    else -> "On-device recognition failed. Try again or type your message."
                }) }
                keepEarlier()
            }
            override fun result(text: String) {
                if (!allowed()) return
                captureKey++; timer?.cancel(); recorder.cancel()
                if(temporary(combineVoiceText(prefix,text))){
                    val asked=askCalendar(combineVoiceText(prefix,text).trim())
                    // Earlier words without a calendar mention may already have a checkpoint.
                    val before = continuing
                    if(before!=null && asked) {
                        // The words in the message box were the start of this question.
                        continuing=null; capturedCheckpoint=false
                        update{it.copy(draft=before,partialText=null)}
                        clearDraft()
                        return
                    }
                    if(before!=null) { if(capturedCheckpoint) putBack(before) }
                    else if(capturedCheckpoint) { update{it.copy(phase=VoicePhase.Idle)}; discard() }
                    update{it.copy(phase=if(asked)VoicePhase.Idle else VoicePhase.Error,partialText=null,notice=if(asked)null else TEMPORARY_NOTICE)}
                    keepEarlier()
                    return
                }
                val elapsedBase = ((if (stoppedAt > 0) stoppedAt else now()) - (if (started > 0) started else checkingStarted)).coerceIn(1,if(recorder.longForm) LONG_VOICE_DURATION else 60_000)
                val elapsed = recorder.capturedDurationMs() ?: elapsedBase
                val transcript = whole(transcriptId,elapsed,text,if(recorder.longForm) recorder.transcriptSegments() else emptyList())
                try { validateTranscript(transcript) } catch (_: Exception) { update { it.copy(phase = VoicePhase.Error, partialText = null, notice = "The transcript was empty, invalid or too long. Nothing was sent.") }; keepEarlier(); return }
                continuing = null
                val draft = VoiceDraft(verified,cid,sid,transcript,combineVoiceText(prefix, text),conversationStyle=state.value.conversationStyle)
                update { it.copy(draft = draft, partialText = null, phase = VoicePhase.Review, durationMs = elapsed, notice = "Voice draft: edit the message field, then Send to approve this wording. Nothing was sent.") }
                if (voiceTextValid(draft.reviewedText,if(recorder.longForm) LONG_VOICE_TEXT else 4000)) persist(draft)
                else update { it.copy(fault = ApiFailure.Validation, notice = "Shorten the combined typed and voice draft to 4,000 characters before saving or sending.") }
            }
        })
        timer = scope.launch {
            while (allowed()) {
                delay(250)
                if (!allowed()) break
                if (state.value.phase == VoicePhase.Recording) {
                    val maximum = if(recorder.longForm) LONG_VOICE_DURATION else 60_000L
                    val elapsed = (now() - started).coerceIn(0,maximum); update { it.copy(durationMs = elapsed) }
                    val words = heardAt
                    if (elapsed >= maximum) stopCapture()
                    else if (state.value.stopsOnPause && words != null && pauseEnds(now() - words, recorder.quietMs, SPEECH_PAUSE_MS)) stopCapture()
                    else if (state.value.stopsOnPause && words == null && elapsed >= BUTTON_SILENCE_MS &&
                        ((recorder.quietMs ?: elapsed) >= BUTTON_SILENCE_MS / 2 || elapsed >= 2 * BUTTON_SILENCE_MS)) {
                        interruptCapture()
                        update { it.copy(phase = VoicePhase.Error, notice = "I didn't hear anything. Tap the microphone to try again.", hint = if (it.draft != null) "I didn't hear anything new." else null) }
                    }
                } else if ((state.value.phase == VoicePhase.Checking && now() - checkingStarted >= 15_000) ||
                    (state.value.phase == VoicePhase.Transcribing && now() - stoppedAt >= 15_000)) {
                    interruptCapture(); update { it.copy(phase = VoicePhase.Error, notice = "Speech recognition timed out. Nothing was sent.") }
                    if (recoveryNeeded) restoreDraft()
                }
            }
        }
    }
    fun stopCapture() {
        if (state.value.phase != VoicePhase.Recording) return
        stoppedAt = now(); update { it.copy(phase = VoicePhase.Transcribing, notice = "Recording stopped; finishing the transcript") }; input?.stop()
    }
    private fun interruptCapture() {
        permissionDialog = false; permissionDecision = null; recordingPrefix = ""
        val active = captureActive; captureKey++; timer?.cancel(); input?.cancel()
        if (capturedCheckpoint && active) recoveryNeeded=true
        update { it.copy(partialText = null) }
        if (active) update { it.copy(phase = VoicePhase.Interrupted, notice = "Recording was discarded after leaving the recording screen or an interruption.") }
        if (capturedCheckpoint && active) continuing = null // The saved copy already holds the earlier words.
        keepEarlier()
    }
    /** A recording that added nothing leaves the earlier words exactly as they were. */
    private fun keepEarlier() {
        val before = continuing ?: return
        continuing = null
        update { it.copy(draft = before, partialText = null, phase = VoicePhase.Review, hint = if (it.phase == VoicePhase.Error) it.notice else null) }
    }
    /** Storage only lets a saved draft grow, so going back to the shorter one replaces it. */
    private fun putBack(draft: VoiceDraft) {
        capturedCheckpoint = false
        scope.launch {
            try { captureStorage.withLock { store.removeVoiceDraft(draft.identity, draft.transcript.transcript_id); store.saveVoiceDraft(draft) } }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { update { it.copy(notice = "The voice draft could not be encrypted. Send it before closing ADA.") } }
        }
    }
    /** Clears the words at once, so that typing or speaking again never waits for storage. */
    fun clearDraft() {
        val draft = state.value.draft ?: return
        val e = epoch; val s = selection
        saver?.cancel()
        update { it.copy(draft = null, saving = true, phase = VoicePhase.Idle, fault = null, notice = null, hint = null) }
        scope.launch {
            var removed = false
            try { captureStorage.withLock { store.removeVoiceDraft(draft.identity, draft.transcript.transcript_id) }; removed = true }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { }
            if (current(e,s)) update { it.copy(saving = false, hint = if (removed) it.hint else "The saved copy could not be removed. Open Voice to discard it.") }
        }
    }
    fun edit(text: String) { val draft = state.value.draft ?: return; val next = draft.copy(reviewedText=text,approved=false,contextStart=null,contextEnd=null); update { it.copy(draft = next, hint = null) }; if (voiceTextValid(text,if(draft.transcript.isLong()) LONG_VOICE_TEXT else 4000)) persist(next) else update { it.copy(fault = ApiFailure.Validation, notice = "Use 1–4000 valid Unicode characters before approving.") } }
    fun approve(approved: Boolean) { val draft = state.value.draft ?: return; if (draft.contextText() == null) return; val next = draft.copy(approved = approved); update { it.copy(draft = next) }; persist(next) }
    private fun persist(draft: VoiceDraft) {
        if(temporary(draft.reviewedText) || temporary(draft.transcript.original_text)){
            saver?.cancel()
            update {it.copy(saving=false,notice=TEMPORARY_NOTICE)}
            return
        }
        saver?.cancel(); val e = epoch; val s = selection
        update { it.copy(saving = true) }
        saver = scope.launch {
            try { store.saveVoiceDraft(draft); if (current(e,s) && state.value.draft == draft) update { it.copy(saving = false, fault = null) } }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { if (current(e,s)) update { it.copy(saving = false, draft = it.draft?.copy(approved = false), fault = ApiFailure.IncompatibleContract, notice = "The voice draft could not be encrypted. Nothing was sent. Discard it or try saving again.") } }
        }
    }
    fun saveAgain() { state.value.draft?.let(::persist) }
    fun approvedDraft(): VoiceDraft? = state.value.draft?.takeIf { state.value.enabled && it.approved && !state.value.saving && !state.value.draftLoading && !captureActive && state.value.fault == null && visible && foreground && !pending && it.identity == identity && it.conversationId == conversation && it.scopeId == scopeId }
    /** Only the explicit composer Send action may turn this reviewed snapshot into approval. */
    fun composerDraftForSend(): VoiceDraft? = state.value.draft?.takeIf { state.value.enabled && it.contextText() != null && !state.value.saving && !state.value.draftLoading && !captureActive && state.value.fault == null && visible && foreground && !pending && it.identity == identity && it.conversationId == conversation && it.scopeId == scopeId }
    fun sent(transcript: UUID) { if (state.value.draft?.transcript?.transcript_id == transcript) { saver?.cancel(); update { it.copy(draft = null, hint = null, saving = false, phase = VoicePhase.Idle, notice = "Reviewed voice input reserved with the original request ID") } } }
    fun rejected(message: PendingMessage) {
        val transcript = message.voiceTranscript ?: return
        if (message.identity != identity || message.conversationId != conversation || message.voiceScopeId != scopeId) return
        val draft = VoiceDraft(message.identity, message.conversationId, requireNotNull(message.voiceScopeId), transcript,message.longReviewedText ?: message.body.content,contextStart=message.longContextStart,contextEnd=message.longContextStart + message.body.content.codePointCount(0,message.body.content.length),conversationStyle=message.longConversationStyle)
        update { it.copy(draft = draft, phase = VoicePhase.Review, fault = null) }; persist(draft)
    }
    fun discard() {
        continuing?.takeIf { captureActive }?.let { before ->
            if (capturedCheckpoint) putBack(before)
            interruptCapture()
            return
        }
        val checkpoint=activeTranscript.takeIf { capturedCheckpoint }
        interruptCapture(); val draft = state.value.draft
        if(draft==null && checkpoint!=null) {
            val verified=identity ?: return; val e=epoch; val s=selection
            update { it.copy(saving=true) }
            scope.launch {
                try {
                    captureStorage.lock()
                    try { store.removeVoiceDraft(verified,checkpoint) } finally { captureStorage.unlock() }
                    if(current(e,s)) { recoveryNeeded=false; capturedCheckpoint=false; update { it.copy(saving=false,phase=VoicePhase.Idle,notice="Recording and its encrypted checkpoints discarded") } }
                } catch (_: Exception) { if(current(e,s)) update { it.copy(saving=false,notice="Checkpoint deletion could not be confirmed. Reopen to recover or discard it.") } }
            }
            return
        }
        if (draft == null && state.value.savedDraftTranscript != null) {
            val verified = identity ?: return; val tid = state.value.savedDraftTranscript ?: return
            val e = epoch; val s = selection
            scope.launch {
                try { store.removeVoiceDraft(verified,tid); if (current(e,s)) { update { it.copy(savedDraftConversation = null, savedDraftTranscript = null, notice = "Saved voice draft discarded on this device") }; restoreDraft() } }
                catch (_: Exception) { if (current(e,s)) update { it.copy(notice = "Encrypted voice draft could not be discarded. Resolve storage before recording again.") } }
            }
            return
        }
        if (draft == null) { update { it.copy(phase = VoicePhase.Idle, notice = "Recording discarded") }; return }
        val e = epoch; val s = selection
        saver?.cancel(); update { it.copy(saving = true) }
        scope.launch {
            try { store.removeVoiceDraft(draft.identity,draft.transcript.transcript_id); if (current(e,s)) update { it.copy(draft = null, saving = false, phase = VoicePhase.Idle, notice = "Voice draft discarded on this device") } }
            catch (_: Exception) { if (current(e,s)) update { it.copy(saving = false, notice = "Encrypted voice draft could not be discarded. Resolve storage before recording again.") } }
        }
    }
    fun language(tag: String) { if (!captureActive && state.value.draft == null) update { it.copy(language = tag, fault = null) } }
    fun selectVoice(id: String) { if (state.value.voices.any { it.id == id }) { stopPlayback(); selectedVoice = id; saveLaptop(id == LAPTOP_BREEZE); update { it.copy(voiceId = id) }; readyLaptop() } }
    fun speed(value: Float) { if (value in setOf(0.75f,1f,1.25f,1.5f)) { stopPlayback(); update { it.copy(speed = value) } } }
    /** Public, fixed sample only: no HTTP request, microphone, draft or saved reply. */
    fun previewVoice() {
        val player = output ?: return; val selected = state.value.voiceId ?: return
        if (identity == null || !visible || !foreground || captureActive) return
        stopPlayback(); val key = playbackKey; val e = epoch; val s = selection
        update { it.copy(playing = true, notice = if (selected == LAPTOP_BREEZE) "Your laptop speaks a public sample. Nothing is saved."
            else "Previewing the selected installed voice with a public sample. Nothing is sent or saved.") }
        player.play(VOICE_PREVIEW_TEXT, selected, state.value.speed) { error ->
            if (current(e,s) && key == playbackKey) update { it.copy(playing = false, notice = if (error == null) "Voice preview finished" else "Voice preview stopped. Text remains available; choose an installed voice or try again.") }
        }
    }
    /** One fixed line after a wake. No private text, request, draft or saved reply. False when nothing can speak. */
    fun greet(line: String, finished: (Boolean) -> Unit): Boolean {
        val player = output ?: return false; val selected = state.value.voiceId ?: return false
        if (identity == null || !visible || !foreground || captureActive) return false
        stopPlayback(); val key = playbackKey; val e = epoch; val s = selection
        input?.prepare()
        update { it.copy(playing = true) }
        player.play(line, selected, state.value.speed) { error ->
            if (current(e,s) && key == playbackKey) { update { it.copy(playing = false) }; finished(error == null) }
        }
        return true
    }
    /** One temporary answer, read once. The words come from the screen and are not saved. */
    fun say(id: UUID, line: String): Boolean {
        val player = output ?: return false; val selected = state.value.voiceId ?: return false
        val text = safeSpeechText(line)
        if (identity == null || !visible || !foreground || captureActive || text.isBlank()) return false
        stopPlayback(); val key = playbackKey; val e = epoch; val s = selection
        update { it.copy(playing = true, playbackRequest = id) }
        player.play(text, selected, state.value.speed) { error ->
            if (current(e,s) && key == playbackKey) update { it.copy(playing = false, playbackRequest = null,
                notice = if (error == null) it.notice else "Reading stopped. The answer is still on screen.") }
        }
        return true
    }
    fun wakeNotice(text: String?) = update { it.copy(wakeNotice = text) }
    fun play(request: UUID) {
        val c = connection ?: return; val cid = conversation ?: return; val player = output ?: return
        val selected = state.value.voiceId ?: return
        if (!visible || !foreground || captureActive) return
        stopPlayback(); val key = playbackKey; val e = epoch; val s = selection
        update { it.copy(playbackLoading = true, playbackRequest = request, notice = "Checking the completed reply for playback") }
        playerJob = scope.launch {
            when(val result = api.request(c,request)) {
                is ApiResult.Failure -> { if (current(e,s) && key == playbackKey) { if (result.reason == ApiFailure.Unauthorized) unauthorized() else update { it.copy(playbackLoading = false, fault = result.reason, notice = "The completed reply could not be loaded for playback.") } } }
                is ApiResult.Success -> {
                    if (!current(e,s) || key != playbackKey || !visible || !foreground) return@launch
                    val row = result.value
                    if (row.input_trust !in setOf("user_explicit",UNREVIEWED) || row.request_id != request || row.conversation_id != cid || row.status != "completed" || row.response == null) { update { it.copy(playbackLoading = false, notice = "Playback is available only for an owned completed reply.") }; return@launch }
                    val text = safeSpeechText(row.response)
                    if (text.isBlank()) { update { it.copy(playbackLoading = false, notice = "This reply has no plain text to read. It remains available on screen.") }; return@launch }
                    update { it.copy(playing = true, playbackLoading = false, notice = "Reading completed reply text (up to 12,000 characters). Sources remain on screen.") }
                    player.play(text,selected,state.value.speed) { error -> if (current(e,s) && key == playbackKey) update { it.copy(playing = false, notice = if (error == null) "Playback finished" else "Playback stopped after an audio interruption or engine error") } }
                }
            }
        }
    }
    fun stopPlayback() { playbackKey++; playerJob?.cancel(); output?.stop(); update { it.copy(playing = false, playbackLoading = false, playbackRequest = null) } }
    fun inspectLineage(request: UUID) {
        if(sessionRenewing) return
        val c = connection ?: return; val cid = conversation ?: return; val sid = scopeId ?: return
        if (!state.value.enabled) return
        val e = epoch; val s = selection; val read=privateReadKey
        update { it.copy(lineage = null, longLineage = null, lineageRequest = request) }
        scope.launch {
            try {
                if(state.value.longFormSupported) {
                    val result=api.longVoiceInput(c,request)
                    if(!current(e,s) || read!=privateReadKey || state.value.lineageRequest!=request) return@launch
                    if(result is ApiResult.Success) {
                        result.value.validate(cid,sid); require(result.value.request_id==request)
                        update { it.copy(longLineage=result.value) }; return@launch
                    }
                    if(result is ApiResult.Failure && result.reason!=ApiFailure.NotFound) {
                        if(result.reason==ApiFailure.Unauthorized) unauthorized()
                        else update { it.copy(notice="Long voice provenance could not be loaded. Retry when the server is available.") }
                        return@launch
                    }
                }
                val result = api.voiceInput(c,request)
                if (!current(e,s) || read!=privateReadKey || state.value.lineageRequest != request) return@launch
                when(result) {
                    is ApiResult.Success -> { result.value.validate(cid,sid); require(result.value.request_id == request); update { it.copy(lineage = result.value) } }
                    is ApiResult.Failure -> if (result.reason == ApiFailure.Unauthorized) unauthorized()
                }
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { if (current(e,s) && read==privateReadKey) update { it.copy(notice = "Voice input provenance could not be verified.") } }
        }
    }
    fun refreshHistory() {
        if(sessionRenewing) return
        val c = connection ?: return; val cid = conversation ?: return; val sid = scopeId ?: return
        if (!state.value.enabled || state.value.historyLoading) return
        val e = epoch; val s = selection; val read=privateReadKey; update { it.copy(historyLoading = true) }
        scope.launch {
            try {
                when(val result = api.voiceInputs(c,cid)) {
                    is ApiResult.Failure -> { if (current(e,s) && read==privateReadKey) { if (result.reason == ApiFailure.Unauthorized) unauthorized() else update { it.copy(historyLoading = false) } } }
                    is ApiResult.Success -> { if (!current(e,s) || read!=privateReadKey) return@launch; result.value.forEach { it.validate(cid,sid) }; update { it.copy(history = result.value, historyLoading = false) } }
                }
            } catch (_: Exception) { if (current(e,s) && read==privateReadKey) update { it.copy(historyLoading = false, notice = "Voice input provenance could not be verified.") } }
        }
    }
}

private fun combineVoiceText(prefix: String, transcript: String) = when {
    prefix.isEmpty() -> transcript
    prefix.last().isWhitespace() -> prefix + transcript
    else -> "$prefix $transcript"
}
