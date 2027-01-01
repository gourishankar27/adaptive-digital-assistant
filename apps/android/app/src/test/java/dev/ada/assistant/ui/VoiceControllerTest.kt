package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import dev.ada.assistant.audio.*
import java.util.UUID
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.*
import kotlinx.coroutines.withContext
import org.junit.Assert.*
import org.junit.Test

private val voiceConversation = adaJson.decodeFromString<ConversationDto>(fixture("conversation-current.json"))
private val voiceOwner = SessionIdentity("https://ada.test/", UUID.randomUUID())
private val voiceConnection = ConnectionCredential.parse(voiceOwner.server, "synthetic-voice-test-token", false)!!
private val voiceFeatures = adaJson.decodeFromString<CapabilitiesDto>(fixture("capabilities-current.json")).copy(
    streaming = true, generation_cancellation = true, stream_protocol = "ada-stream-v1", voice_input = VOICE_PROTOCOL)
private class VoiceReviewStore : SessionStore {
    var draft: VoiceDraft? = null; var fail = false
    var gate: CompletableDeferred<Unit>? = null
    override suspend fun voiceDraft(identity: SessionIdentity) = draft?.takeIf { it.identity == identity }
    override suspend fun saveVoiceDraft(draft: VoiceDraft) { gate?.let { withContext(NonCancellable) { it.await() } }; if (fail) throw SessionStorageException(); validateVoiceDraft(draft); this.draft = draft }
    override suspend fun removeVoiceDraft(identity: SessionIdentity, transcript: UUID) { if (draft?.identity == identity && draft?.transcript?.transcript_id == transcript) draft = null }
    override suspend fun readCredential(): StoredCredential? = null
    override suspend fun saveCredential(credential: StoredCredential) {}
    override suspend fun clear() { draft = null }
    override suspend fun pending(identity: SessionIdentity): PendingMessage? = null
    override suspend fun savePending(message: PendingMessage) = error("Controller must not submit")
    override suspend fun removePending(identity: SessionIdentity, requestId: UUID) {}
}
private fun noVoiceApi() = java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader, arrayOf(AdaApi::class.java)) { _, method, _ -> error("Unexpected: ${method.name}") } as AdaApi
private class VoiceReviewApi : AdaApi by noVoiceApi() {
    var response = adaJson.decodeFromString<RequestDto>(fixture("request-current.json")).copy(conversation_id = voiceConversation.id)
    var gate: CompletableDeferred<ApiResult<RequestDto>>? = null
    override suspend fun voiceInputs(connection: ConnectionCredential, conversation: UUID) = ApiResult.Success(emptyList<VoiceLineageDto>())
    override suspend fun request(connection: ConnectionCredential, id: UUID): ApiResult<RequestDto> = gate?.let { withContext(NonCancellable) { it.await() } } ?: ApiResult.Success(response.copy(request_id = id))
}
private class Recorder(private val continuous: Boolean=false) : SpeechCapture {
    override val longForm get()=continuous
    override val longFormAvailable get()=continuous
    override val modelSha256 get()=if(continuous) "a".repeat(64) else null
    var rows=emptyList<TranscriptSegmentDto>()
    override fun transcriptSegments()=rows
    override var availability = SpeechAvailability.Available
    override val version get()=if(continuous) "sherpa-onnx-1.13.8" else "Android synthetic test engine"
    override var quietMs: Long? = null
    override val engineId get()=if(continuous) LONG_VOICE_PARAKEET else "android_on_device"
    override val adapterInfo get()=SpeechAdapterInfo(if(continuous) SPOKEN_PARAKEET else PLATFORM_ASR_ADAPTER,SpeechTask.Asr)
    var callback: CaptureListener? = null; var starts = 0; var stops = 0; var cancels = 0
    override fun start(language: String, listener: CaptureListener) { starts++; callback = listener }
    override fun stop() { stops++ }
    override fun cancel() { cancels++ }
    override fun close() { cancel() }
}
private class Player : SpeechPlayback {
    var text: String? = null; var stops = 0; var done: ((String?) -> Unit)? = null
    override fun initialize(ready: (List<SpeechVoice>) -> Unit) = ready(listOf(SpeechVoice("offline-en", "Offline English", "en-US")))
    override fun play(text: String, voice: String, speed: Float, finished: (String?) -> Unit) { this.text = text; done = finished }
    override fun stop() { stops++ }
    override fun close() { stop() }
}
@OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
class VoiceControllerTest {
    private class LocalPack(override var installed: Boolean): LocalSpeechRuntime {
        override val available = true
        override val modelDigest = "a".repeat(64)
        override fun install() { installed=true }
        override fun remove() { installed=false }
        override fun recognizer(): StreamingSpeechDecoder = error("mic must not start on install")
        override fun wakeDetector(): WakeWordDecoder = error("no automatic wake")
        override fun synthesizer(): LocalVoiceSynthesizer = error("no automatic playback")
    }

    @Test fun theChatMicrophoneStopsAfterAPauseAndKeepsTheTranscriptForReview() = runTest {
        val pack = LocalPack(true)
        val local = Recorder(true)
        val store = VoiceReviewStore()
        val c = VoiceController(VoiceReviewApi(),store,this,{}, {testScheduler.currentTime})
        c.attachRuntime(pack)
        c.attachAudio(SelectableCapture(Recorder(),local,pack),Player())
        assertFalse(c.state.value.fluent)
        c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures.copy(long_voice_input=LONG_VOICE_PROTOCOL))
        c.context(voiceConversation,true,false)
        runCurrent()
        assertTrue(c.state.value.fluent)
        fun begin() {
            assertTrue(c.requestRecording(stopOnPause=true))
            c.permissionResult(true)
            local.callback!!.ready()
        }
        begin()
        local.callback!!.partial("Remind me to")
        advanceTimeBy(2_000); local.callback!!.partial("Remind me to call home")
        advanceTimeBy(2_000); local.quietMs = 0
        local.callback!!.partial("Remind me to call home.") // The same words, read again.
        advanceTimeBy(1_000)
        assertEquals("still talking, words not read yet", 0, local.stops)
        local.quietMs = 4_900
        advanceTimeBy(2_500)
        assertEquals("five full seconds", 0, local.stops)
        local.quietMs = 5_000
        advanceTimeBy(300)
        assertEquals(1, local.stops)
        assertEquals(VoicePhase.Transcribing, c.state.value.phase)
        val text = "Remind me to call home."
        local.rows = listOf(TranscriptSegmentDto(UUID.randomUUID(),0,1,text,voiceHash(text)))
        local.callback!!.result(text)
        assertEquals(LONG_VOICE_PARAKEET, c.state.value.draft!!.transcript.engine_id)
        runCurrent()

        // A second tap adds to the same message, also after an edit.
        c.edit("Remind me to call home tonight."); runCurrent()
        local.quietMs = 0; begin()
        assertNull(c.state.value.draft)
        assertEquals("Remind me to call home tonight.", c.state.value.partialText)
        local.callback!!.partial("And buy milk")
        assertEquals("Remind me to call home tonight. And buy milk", c.state.value.partialText)
        val more = "And buy milk."
        local.rows = listOf(TranscriptSegmentDto(UUID.randomUUID(),0,1,more,voiceHash(more)))
        local.callback!!.checkpoint(local.rows, 1) {}; runCurrent()
        local.callback!!.result(more); runCurrent()
        val both = c.state.value.draft!!
        assertEquals("Remind me to call home tonight. And buy milk.", both.reviewedText)
        assertEquals(listOf(text, more), both.transcript.segments.map { it.text })
        validateVoiceDraft(both); assertEquals(both, store.draft); assertNull(c.state.value.fault)

        // Silence, a discarded recording and leaving ADA keep what was there.
        begin(); local.quietMs = 6_000; advanceTimeBy(10_500)
        assertEquals(both, c.state.value.draft); assertFalse(c.captureActive)
        begin(); local.callback!!.checkpoint(local.rows.map { it.copy(id=UUID.randomUUID()) }, 1) {}; runCurrent()
        assertEquals(3, store.draft!!.transcript.segments.size)
        c.discard(); runCurrent()
        assertEquals(both, c.state.value.draft); assertEquals(both, store.draft)
        begin(); c.observeForeground(false); c.observeForeground(true); runCurrent()
        assertEquals(both, c.state.value.draft)

        c.clearDraft()
        assertNull("The box is empty at once", c.state.value.draft)
        runCurrent(); assertNull(store.draft); assertFalse(c.state.value.saving)

        local.quietMs = 0
        begin()
        advanceTimeBy(12_000)
        assertEquals("speech is heard, the model is still loading", VoicePhase.Recording, c.state.value.phase)
        local.quietMs = 6_000
        advanceTimeBy(500)
        assertEquals(VoicePhase.Error, c.state.value.phase)
        assertTrue(c.state.value.notice!!.contains("didn't hear anything"))
        c.reset()
    }

    @Test fun installedEnglishCaptureSurvivesNaturalPausesAndReattachment() = runTest {
        val pack = LocalPack(true)
        val local = Recorder(true)
        val short = Recorder()
        val c = VoiceController(VoiceReviewApi(),VoiceReviewStore(),this,{}, {testScheduler.currentTime})
        c.attachRuntime(pack)
        fun attach() = c.attachAudio(SelectableCapture(short,local,pack),Player())
        attach()
        c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures.copy(long_voice_input=LONG_VOICE_PROTOCOL))
        c.context(voiceConversation,true,false)
        runCurrent()
        assertTrue(c.state.value.longFormEnabled)
        assertEquals(0,local.starts)
        assertTrue(c.requestRecording())
        c.permissionResult(true)
        val mic = requireNotNull(local.callback)
        mic.ready()
        mic.partial("I was thinking")
        advanceTimeBy(15_000)
        mic.partial("I was thinking about a project")
        assertEquals(VoicePhase.Recording,c.state.value.phase)
        assertEquals(0,short.starts)
        assertEquals(0,local.stops)
        c.stopCapture()
        assertEquals(1,local.stops)
        c.discard()
        c.longForm(false)
        attach()
        assertFalse(c.state.value.longFormEnabled)
        c.longForm(true)
        attach()
        assertTrue(c.state.value.longFormEnabled)
        c.reset()
    }

    @Test fun installSelectsLongOnlyWhenBothEndsSupportIt() = runTest {
        for (supported in listOf(false,true)) {
            val pack = LocalPack(false)
            val c = VoiceController(VoiceReviewApi(),VoiceReviewStore(),this,{}, {testScheduler.currentTime})
            c.attachRuntime(pack)
            c.attachAudio(SelectableCapture(Recorder(),Recorder(true),pack),Player())
            c.setVerifiedSession(voiceConnection,voiceOwner,voiceFeatures.copy(
                long_voice_input=if(supported) LONG_VOICE_PROTOCOL else "unsupported"))
            c.context(voiceConversation,true,false)
            runCurrent()
            assertFalse(c.state.value.longFormEnabled)
            c.installModels()
            assertFalse(c.requestRecording())
            run {
                c.state.first { !it.modelWork }
            }
            assertTrue(c.state.value.localModelsInstalled)
            assertEquals(supported,c.state.value.longFormEnabled)
            assertFalse(c.captureActive)
            c.reset()
        }
    }

    @Test fun identityNeedsCapabilityAndKeepsAnExplicitVoiceSelection() {
        val previous = voiceFeatures.copy(identity_prompt_version = null)
        val ready = previous.copy(identity_prompt_version = "ada-baseline-v6")
        assertFalse(previous.offersIdentity("ada-baseline-v4"))
        assertTrue(ready.offersIdentity("ada-baseline-v5"))
        assertFalse(ready.offersIdentity("ada-baseline-v6"))
        assertFalse(ready.offersIdentity("ada-baseline-v7"))
        val voices = listOf(SpeechVoice("neural/2","Nicole","en-US"), SpeechVoice("neural/1","Bella","en-US"))
        assertEquals("neural/1", preferredVoice(voices, "en-US", null))
        assertEquals(BROOKLYN_VOICE, preferredVoice(voices + SpeechVoice(BROOKLYN_VOICE, "Brooklyn", "en-US"), "en-US", null))
        assertEquals("neural/2", preferredVoice(voices, "en-US", "neural/2"))
        assertNull(preferredVoice(voices, "en-US", "missing"))
        assertNull(preferredVoice(voices, "de-DE", null))
        assertTrue(VOICE_PREVIEW_TEXT.contains("AI assistant"))
    }

    @Test fun offlineLeaseIsRevokedOnConversationSwitch() = runTest {
        val rig = ready()
        val authority = dev.ada.assistant.audio.WakeAuthority
        val offline = dev.ada.assistant.audio.WakeAuthority.Grant(voiceOwner,voiceConversation.id,
            voiceConversation.scope_id,0,System.currentTimeMillis()+60000,true,offlineAllowed=true)
        try {
            authority.arm(offline)
            assertTrue(authority.offline(offline))
            rig.c.observeForeground(false)
            assertNotNull(authority.listener())
            rig.c.context(voiceConversation.copy(id=UUID.randomUUID()),true,false)
            assertNull(authority.listener())
        } finally {
            authority.revoke()
            rig.c.reset()
        }
    }

    @Test fun tapStartStopShowsPartialThenEncryptedEditableDraftWithoutApproval() = runTest {
        val (c, _, store, input) = ready()
        assertTrue(c.requestRecording("Typed introduction:"))
        c.permissionResult(true); input.callback!!.ready()
        input.callback!!.partial("Generated partial")
        assertEquals("Typed introduction: Generated partial", c.state.value.partialText)
        assertNull(store.draft); assertNull(c.composerDraftForSend())
        c.stopCapture(); assertEquals(1, input.stops)
        input.callback!!.result("Generated cattle 🫖"); runCurrent()
        assertNull(c.state.value.partialText)
        assertEquals("Typed introduction: Generated cattle 🫖", store.draft!!.reviewedText)
        assertFalse(store.draft!!.approved); assertNull(c.approvedDraft())
        c.edit("Typed introduction: Reviewed kettle 🫖"); runCurrent()
        assertEquals("Reviewed kettle 🫖", c.composerDraftForSend()!!.reviewedText.substringAfter(": "))
        assertEquals("Generated cattle 🫖", store.draft!!.transcript.original_text)
        c.reset()
    }
    @Test fun stopBeforeRecordingIsReadyIsIgnoredAndASecondTapCannotStartAnother() = runTest {
        val (c, _, store, input) = ready()
        assertTrue(c.requestRecording())
        c.stopCapture() // Permission phase: nothing is recording yet.
        assertEquals(VoicePhase.Permission, c.state.value.phase)
        assertFalse(c.requestRecording())
        c.permissionResult(true)
        c.stopCapture() // Checking phase: still not recording.
        assertEquals(0, input.stops); assertEquals(VoicePhase.Checking, c.state.value.phase)
        assertFalse(c.requestRecording()); assertEquals(1, input.starts)
        input.callback!!.ready(); c.stopCapture(); input.callback!!.result("Generated words"); runCurrent()
        assertEquals("Generated words", store.draft!!.reviewedText)
        c.reset()
    }
    @Test fun discardedOrInterruptedRecordingCannotBeRevivedByLateRecognizerCallbacks() = runTest {
        val (c, _, store, input) = ready()
        assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
        val late = input.callback!!; late.partial("Private synthetic partial")
        c.discard()
        assertNull(c.state.value.partialText)
        assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
        late.result("Old generated result")
        assertEquals(VoicePhase.Recording, c.state.value.phase); assertEquals(0, input.stops)
        c.stopCapture(); input.callback!!.result("Current generated result"); runCurrent()
        assertEquals("Current generated result", store.draft!!.reviewedText)
        c.reset()
    }
    @Test fun onlyAnActiveContinuousTurnKeepsTheChatAwake() {
        for (phase in VoicePhase.entries) {
            val state = VoiceState(phase = phase)
            assertFalse(state.keepScreenOn)
            assertEquals(phase == VoicePhase.Recording, state.copy(longFormEnabled = true).keepScreenOn)
        }
    }

    @Test fun blockedTapExplainsWhyRecordingCannotStart() = runTest {
        val (c, _, store, input) = ready()
        assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
        c.stopCapture(); input.callback!!.result("Generated words"); runCurrent()
        assertFalse(c.requestRecording())
        assertEquals("Send or discard these words before recording again.", c.state.value.notice)
        c.discard(); runCurrent(); assertNull(store.draft)
        c.context(voiceConversation, true, true)
        assertFalse(c.requestRecording())
        assertEquals("Wait for the current reply to finish before recording.", c.state.value.notice)
        c.context(null, true, false); runCurrent()
        assertFalse(c.requestRecording())
        assertEquals("Open a conversation before recording.", c.state.value.notice)
        c.context(voiceConversation, false, false); runCurrent()
        val before = c.state.value.notice
        assertFalse(c.requestRecording()) // Hidden screen: silent, no new notice.
        assertEquals(before, c.state.value.notice)
        assertEquals(1, input.starts)
        c.reset()
    }
    @Test fun combinedOverLimitDraftIsEditableButCannotBeSentOrSavedUntilShortened() = runTest {
        val (c, _, store, input) = ready()
        c.requestRecording("a".repeat(3999)); c.permissionResult(true); input.callback!!.result("word"); runCurrent()
        assertNotNull(c.state.value.draft); assertNull(store.draft); assertNull(c.composerDraftForSend())
        c.edit("Short reviewed wording"); runCurrent()
        assertNotNull(c.composerDraftForSend()); assertNotNull(store.draft)
        c.reset()
    }
    private data class Rig(val c: VoiceController, val api: VoiceReviewApi, val store: VoiceReviewStore, val input: Recorder, val output: Player)
    private fun TestScope.ready(continuous:Boolean=false, connected:Boolean=false): Rig {
        val store = VoiceReviewStore(); val api = VoiceReviewApi(); val recorder = Recorder(continuous); val player = Player()
        val c = VoiceController(api, store, this, {}, { testScheduler.currentTime })
        c.attachAudio(recorder, player); c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures.copy(long_voice_input=if(continuous) LONG_VOICE_PROTOCOL else "unsupported",connected_protocol=if(connected) CONNECTED else "disabled"))
        c.context(voiceConversation, true, false); runCurrent()
        return Rig(c, api, store, recorder, player)
    }
    @Test fun continuousInputSurvivesSixtySecondsAndRecoversCompletedCheckpointAfterPause() = runTest {
        val(c,_,store,input)=ready(true)
        assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
        advanceTimeBy(80000); runCurrent()
        assertEquals(0,input.stops); assertEquals(VoicePhase.Recording,c.state.value.phase)
        val row=TranscriptSegmentDto(UUID.randomUUID(),0,80000,"Public completed segment",voiceHash("Public completed segment"))
        input.rows=listOf(row)
        var committed=false
        input.callback!!.checkpoint(input.rows,80000) { committed=it }; runCurrent()
        assertTrue(committed); assertNotNull(store.draft); assertNull(c.state.value.draft)
        c.observeForeground(false); c.observeForeground(true); runCurrent()
        assertEquals("Public completed segment",c.state.value.draft!!.transcript.original_text)
        assertFalse(c.state.value.draft!!.approved); assertNull(c.approvedDraft()); c.reset()
    }
    @Test fun calendarWordsKeepListeningWithoutBeingStoredAndAreAskedOnce() = runTest {
        for(taken in listOf(true,false)) {
            val(c,_,store,input)=ready(true,connected=true)
            val asked=mutableListOf<String>(); c.askCalendar={asked+=it;taken}
            assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
            val mic=input.callback!!
            fun row(n:Int,text:String)=TranscriptSegmentDto(UUID.randomUUID(),n,n*2000L+2000,text,voiceHash(text))
            val first=row(0,"Good morning"); val second=row(1,"what is on my calendar")
            mic.checkpoint(listOf(first),2000) {}; runCurrent(); assertNotNull(store.draft)
            var going=false
            mic.checkpoint(listOf(first,second),4000) {going=it}; runCurrent()
            assertTrue("A refusal here would end the recording",going)
            assertFalse(store.draft!!.transcript.original_text.contains("calendar"))
            assertEquals(VoicePhase.Recording,c.state.value.phase)
            mic.result("Good morning what is on my calendar next week"); runCurrent()
            assertEquals(listOf("Good morning what is on my calendar next week"),asked)
            assertNull(store.draft); assertNull(c.state.value.draft); assertFalse(c.captureActive)
            c.reset()
        }
    }
    @Test fun aCalendarQuestionSpokenInTwoGoesIsAskedAsOneAndLeavesNothingBehind() = runTest {
        val(c,_,store,input)=ready(true,connected=true)
        val asked=mutableListOf<String>(); c.askCalendar={asked+=it;true}
        c.requestRecording(); c.permissionResult(true); input.callback!!.ready()
        input.rows=listOf(TranscriptSegmentDto(UUID.randomUUID(),0,2000,"Good morning",voiceHash("Good morning")))
        advanceTimeBy(2500); input.callback!!.result("Good morning"); runCurrent()
        assertNotNull(store.draft)
        assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
        input.callback!!.result("what is on my calendar"); runCurrent()
        assertEquals(listOf("Good morning what is on my calendar"),asked)
        assertNull(store.draft); assertNull(c.state.value.draft); assertEquals(VoicePhase.Idle,c.state.value.phase)
        c.reset()
    }
    @Test fun explicitDiscardRemovesContinuousCheckpointsAndRejectsLateSaving() = runTest {
        val(c,_,store,input)=ready(true)
        c.requestRecording(); c.permissionResult(true); input.callback!!.ready()
        val row=TranscriptSegmentDto(UUID.randomUUID(),0,5000,"Public checkpoint",voiceHash("Public checkpoint"))
        val old=input.callback!!
        old.checkpoint(listOf(row),5000) {}; runCurrent(); assertNotNull(store.draft)
        c.discard(); runCurrent(); assertNull(store.draft)
        var late=true; old.checkpoint(listOf(row),5000) {late=it}; runCurrent()
        assertFalse(late); assertNull(store.draft); c.reset()
    }
    @Test fun publicPreviewDoesNotReadOrWriteServerDataAndLateCompletionIsFenced() = runTest {
        val (c, api, store, input, output) = ready()
        api.gate = CompletableDeferred() // Preview must not wait for an HTTP reply.
        c.previewVoice()
        assertTrue(c.state.value.playing)
        assertEquals(VOICE_PREVIEW_TEXT, output.text)
        assertNull(store.draft); assertEquals(0, input.starts)
        val late = output.done!!
        c.stopPlayback(); c.previewVoice(); late("old error")
        assertTrue(c.state.value.playing)
        c.observeForeground(false)
        assertFalse(c.state.value.playing)
        val previous = output.text; c.previewVoice(); assertEquals(previous, output.text)
        c.reset()
    }
    @Test fun previewCannotInterruptRecordingOrSurviveIdentityOrNavigationChanges() = runTest {
        val (c, _, _, input, output) = ready()
        c.requestRecording(); c.permissionResult(true); input.callback!!.ready()
        c.previewVoice(); assertNull(output.text)
        c.discard(); c.previewVoice(); assertTrue(c.state.value.playing)
        c.context(voiceConversation, false, false); assertFalse(c.state.value.playing)
        c.context(voiceConversation, true, false); c.previewVoice()
        val late = output.done!!; c.reset(); late(null)
        assertFalse(c.state.value.playing); c.previewVoice(); assertFalse(c.state.value.playing)
    }
    @Test fun missingMatchingLanguageRequiresExplicitVoiceChoiceAndNeverSwitchesSilently() = runTest {
        val (c, _, _, input) = ready()
        val player = object : SpeechPlayback {
            var plays = 0
            override fun initialize(ready: (List<SpeechVoice>) -> Unit) = ready(listOf(SpeechVoice("fr", "French", "fr-FR")))
            override fun play(text: String, voice: String, speed: Float, finished: (String?) -> Unit) { plays++ }
            override fun stop() = Unit
            override fun close() = Unit
        }
        c.attachAudio(input, player); assertNull(c.state.value.voiceId)
        c.previewVoice(); assertEquals(0, player.plays)
        c.selectVoice("fr"); c.previewVoice(); assertEquals(1, player.plays)
        c.reset()
    }
    @Test fun ownPermissionDialogDefersGrantUntilTheSameHostResumes() = runTest {
        val (c, _, store, input) = ready()
        assertTrue(c.requestRecording()); c.permissionDialogLaunched()
        c.observeForeground(false); c.permissionResult(true)
        assertEquals(VoicePhase.Permission,c.state.value.phase)
        assertEquals(0,input.starts); assertNull(store.draft)
        c.observeForeground(true)
        assertEquals(1,input.starts); assertEquals(VoicePhase.Checking,c.state.value.phase)
        c.reset()
    }
    @Test fun ownDialogDenialAndPermanentDenialAreNotLostOnPause() = runTest {
        for (permanent in listOf(false,true)) {
            val (c, _, store, input) = ready()
            c.requestRecording(); c.permissionDialogLaunched(); c.observeForeground(false)
            c.permissionResult(false,permanent); c.observeForeground(true)
            assertEquals(VoicePhase.Denied,c.state.value.phase)
            assertEquals(permanent,c.state.value.permissionPermanent)
            assertEquals(0,input.starts); assertNull(store.draft); c.reset()
        }
    }
    @Test fun stoppedHostAndChangedOwnerFencePermissionResults() = runTest {
        val (c, _, _, input) = ready()
        c.requestRecording(); c.permissionDialogLaunched(); c.observeForeground(false)
        c.permissionHostStopped(); c.permissionResult(true); c.observeForeground(true)
        assertEquals(VoicePhase.Interrupted,c.state.value.phase); assertEquals(0,input.starts)
        c.requestRecording(); c.permissionDialogLaunched(); c.reset()
        c.permissionResult(true); c.observeForeground(true); assertEquals(0,input.starts)
        c.reset()
    }
    @Test fun navigationAndPendingTurnFencePermissionWithoutStartingCapture() = runTest {
        val (c, _, _, input) = ready()
        c.requestRecording(); c.permissionDialogLaunched(); c.observeForeground(false)
        c.context(voiceConversation,false,false); c.permissionResult(true); c.observeForeground(true)
        assertEquals(0,input.starts); assertEquals(VoicePhase.Interrupted,c.state.value.phase)
        c.context(voiceConversation,true,false); c.requestRecording(); c.permissionDialogLaunched()
        c.context(voiceConversation,true,true); c.permissionResult(true)
        assertEquals(0,input.starts); c.reset()
    }
    @Test fun ordinaryPauseWithoutOwnDialogStillCancelsPermissionIntent() = runTest {
        val (c, _, _, input) = ready()
        c.requestRecording(); c.observeForeground(false); c.permissionResult(true); c.observeForeground(true)
        assertEquals(VoicePhase.Interrupted,c.state.value.phase); assertEquals(0,input.starts); c.reset()
    }
    @Test fun savedDraftInAnotherConversationBlocksCaptureUntilOpenedOrDiscarded() = runTest {
        val (c, _, store, input) = ready()
        c.requestRecording(); c.permissionResult(true); input.callback!!.result("Generated owned draft"); runCurrent()
        val original = store.draft!!
        c.context(voiceConversation.copy(id = UUID.randomUUID()), true, false)
        assertFalse(c.requestRecording()); runCurrent()
        assertEquals(original.conversationId, c.state.value.savedDraftConversation); assertFalse(c.requestRecording())
        c.discard(); runCurrent(); assertNull(store.draft); assertNull(c.state.value.savedDraftConversation)
        assertTrue(c.requestRecording()); c.reset()
    }
    @Test fun saveInterruptedByBackgroundChecksCommittedDraftOnResumeWithoutSending() = runTest {
        val (c, _, store, input) = ready()
        store.gate = CompletableDeferred()
        c.requestRecording(); c.permissionResult(true); input.callback!!.result("Generated delayed draft"); runCurrent()
        assertTrue(c.state.value.saving); c.observeForeground(false); assertNull(c.state.value.draft)
        store.gate!!.complete(Unit); runCurrent(); assertNotNull(store.draft)
        c.observeForeground(true); runCurrent(); assertEquals(store.draft,c.state.value.draft)
        assertFalse(c.state.value.draftLoading); assertNull(c.approvedDraft()); c.reset()
    }
    @Test fun permissionDenialHardwareAndLanguageDoNotCaptureOrPost() = runTest {
        val (c, _, store, input) = ready()
        assertEquals("en-US", c.state.value.language)
        assertTrue(c.requestRecording()); c.permissionResult(false, true)
        assertEquals(VoicePhase.Denied, c.state.value.phase); assertTrue(c.state.value.permissionPermanent)
        assertEquals(0, input.starts); assertNull(store.draft)
        input.availability = SpeechAvailability.NoMicrophone
        assertFalse(c.requestRecording()); assertEquals(VoicePhase.Unavailable, c.state.value.phase)
        input.availability = SpeechAvailability.Available; c.language("invalid_tag")
        assertFalse(c.requestRecording()); c.reset()
    }
    @Test fun recordingReviewAndEditInvalidateApprovalAndNeverSendAutomatically() = runTest {
        val (c, _, store, input) = ready()
        assertTrue(c.requestRecording()); c.permissionResult(true); input.callback!!.ready()
        advanceTimeBy(1500); c.stopCapture(); assertEquals(1, input.stops)
        input.callback!!.result("Generated cattle 🫖"); runCurrent()
        assertNull(c.approvedDraft()); assertEquals("Generated cattle 🫖", store.draft!!.transcript.original_text)
        c.edit("Reviewed kettle 🫖"); runCurrent(); c.approve(true); runCurrent()
        assertEquals("Reviewed kettle 🫖", c.approvedDraft()!!.reviewedText)
        assertEquals(1500, c.approvedDraft()!!.transcript.duration_ms)
        c.edit("Edited again"); runCurrent(); assertNull(c.approvedDraft())
        assertEquals("Generated cattle 🫖", store.draft!!.transcript.original_text)
        c.discard(); runCurrent(); assertNull(store.draft); assertNull(c.state.value.draft); c.reset()
    }
    @Test fun maxDurationAndTimeoutStopCaptureAndLateCallbacksAreIgnored() = runTest {
        val (c, _, store, input) = ready()
        c.requestRecording(); c.permissionResult(true); input.callback!!.ready(); val late = input.callback!!
        advanceTimeBy(60_001); runCurrent(); assertEquals(1, input.stops); assertEquals(VoicePhase.Transcribing, c.state.value.phase)
        advanceTimeBy(15_001); runCurrent(); assertEquals(VoicePhase.Error, c.state.value.phase)
        late.result("Late generated text"); runCurrent(); assertNull(store.draft)
        c.requestRecording(); c.permissionResult(true); val background = input.callback!!
        c.observeForeground(false); background.result("Background generated text"); runCurrent()
        assertNull(c.state.value.draft); assertNull(store.draft); c.reset()
    }
    @Test fun encryptedSaveFailureApprovalRecoveryAndScopeSwitchFailClosed() = runTest {
        val (c, _, store, input) = ready(); store.fail = true
        c.requestRecording(); c.permissionResult(true); input.callback!!.result("Generated review"); runCurrent()
        assertNotNull(c.state.value.fault); c.approve(true); runCurrent(); assertNull(c.approvedDraft())
        store.fail = false; c.saveAgain(); runCurrent(); c.approve(true); runCurrent(); assertNotNull(c.approvedDraft())
        c.context(voiceConversation.copy(id = UUID.randomUUID()), true, false); runCurrent(); assertNull(c.state.value.draft)
        c.context(voiceConversation, true, false); runCurrent(); assertNotNull(c.state.value.draft)
        c.reset(); assertNull(c.state.value.draft); input.callback!!.result("Old owner callback"); runCurrent(); assertNull(c.state.value.draft)
    }
    @Test fun playbackRequiresOwnedCompletedSafeTextAndStopNeverCancelsGeneration() = runTest {
        val (c, api, store, _, player) = ready(); val rid = UUID.randomUUID()
        api.response = api.response.copy(status = "running", response = "Partial")
        c.play(rid); runCurrent(); assertNull(player.text)
        api.response = api.response.copy(status = "completed", response = "<think>hidden</think>Hello [M1] ```debug``` https://private.test/quote")
        c.play(rid); runCurrent(); assertEquals("Hello", player.text); assertTrue(c.state.value.playing)
        player.done!!.invoke("Focus interrupted"); assertFalse(c.state.value.playing)
        c.play(rid); runCurrent(); c.stopPlayback(); assertFalse(c.state.value.playing)
        c.play(rid); runCurrent(); c.observeForeground(false); assertFalse(c.state.value.playing); c.reset()
    }
    @Test fun delayedPlaybackCannotCrossOwnerOrConversationAndOldVoiceCapabilitiesAreOptional() = runTest {
        val (c, api, store, _, player) = ready(); val rid = UUID.randomUUID()
        api.gate = CompletableDeferred(); c.play(rid); runCurrent()
        c.reset(); api.gate!!.complete(ApiResult.Success(api.response.copy(request_id = rid))); runCurrent()
        assertNull(player.text); assertFalse(c.state.value.playing)
        c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures.copy(voice_input = "unsupported"))
        store.draft = VoiceDraft(voiceOwner, voiceConversation.id, voiceConversation.scope_id,
            TranscriptInputDto(UUID.randomUUID(), "android_on_device", "Synthetic old-server test", "en-US", 1, "Generated old draft"), "Reviewed old draft", true)
        c.context(voiceConversation, true, false); runCurrent(); assertFalse(c.requestRecording())
        assertNotNull(c.state.value.draft); assertNull(c.approvedDraft()); c.reset()
    }

    private class LaptopPlayer : SpeechPlayback by Player() {
        var open: ((String) -> LaptopSound)? = null; var report: (LaptopReport) -> Unit = {}
        override fun laptopVoice(open: ((String) -> LaptopSound)?, report: (LaptopReport) -> Unit): Boolean { this.open = open; this.report = report; return true }
    }
    private class LaptopApi(private val states: ArrayDeque<String>) : AdaApi by VoiceReviewApi() {
        var asked = 0
        override suspend fun prepareLaptopVoice(connection: ConnectionCredential): ApiResult<LaptopVoiceDto> {
            asked++; return states.removeFirstOrNull()?.let { ApiResult.Success(LaptopVoiceDto(LAPTOP_VOICE, it)) } ?: ApiResult.Failure(ApiFailure.Unreachable)
        }
    }
    @Test fun theLaptopsVoiceIsOfferedKeptReadyAndReplacedWhenItIsGone() = runTest {
        val api = LaptopApi(ArrayDeque(listOf("starting", "starting", "ready", "ready"))); val player = LaptopPlayer(); var saved: Boolean? = null
        val c = VoiceController(api, VoiceReviewStore(), this, {}, { testScheduler.currentTime })
        c.attachAudio(Recorder(), player); c.rememberLaptop(false) { saved = it }
        c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures); runCurrent()
        assertEquals(listOf("offline-en"), c.state.value.voices.map { it.id }); assertNull(player.open)
        val offered = voiceFeatures.copy(laptop_voice = LAPTOP_VOICE)
        c.setVerifiedSession(voiceConnection, voiceOwner, offered); runCurrent()
        assertEquals("offline-en", c.state.value.voiceId); assertNotNull(player.open); assertEquals("not chosen, so not started", 0, api.asked)
        c.selectVoice(LAPTOP_BREEZE); runCurrent()
        assertEquals(true, saved); assertEquals("starting", c.state.value.laptopVoice)
        advanceTimeBy(6_100); assertEquals("ready", c.state.value.laptopVoice); assertEquals(3, api.asked)
        advanceTimeBy(60_000); assertEquals("no asking once it is ready", 3, api.asked)
        c.observeForeground(false); c.observeForeground(true); runCurrent(); assertEquals(4, api.asked)
        player.report(LaptopReport(null, LaptopReport.Problem.NoSound)); runCurrent()
        assertEquals("away", c.state.value.laptopVoice); assertEquals(5, api.asked)
        c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures); runCurrent()
        assertEquals("ADA still has a voice", "offline-en", c.state.value.voiceId); assertNull(c.state.value.laptopVoice)
        c.setVerifiedSession(voiceConnection, voiceOwner, offered); runCurrent()
        assertEquals(LAPTOP_BREEZE, c.state.value.voiceId)
        c.reset(); assertNull(player.open); assertNull(c.state.value.laptopVoice); assertEquals("offline-en", c.state.value.voiceId)
    }
    @Test fun theChoiceOfTheLaptopsVoiceIsRemembered() = runTest {
        val c = VoiceController(LaptopApi(ArrayDeque(listOf("ready"))), VoiceReviewStore(), this, {}, { testScheduler.currentTime })
        c.rememberLaptop(true) {}; c.attachAudio(Recorder(), LaptopPlayer()); assertEquals("offline-en", c.state.value.voiceId)
        c.setVerifiedSession(voiceConnection, voiceOwner, voiceFeatures.copy(laptop_voice = LAPTOP_VOICE)); runCurrent()
        assertEquals(LAPTOP_BREEZE, c.state.value.voiceId); assertEquals("ready", c.state.value.laptopVoice); c.reset()
    }
}
