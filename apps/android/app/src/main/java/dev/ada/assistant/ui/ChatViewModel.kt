package dev.ada.assistant.ui

import androidx.lifecycle.ViewModel
import dev.ada.assistant.audio.WakeAuthority
import androidx.lifecycle.viewModelScope
import dev.ada.assistant.data.*
import java.time.OffsetDateTime
import java.time.format.DateTimeParseException
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Recovery state is client intent, never authorization. Every restored identity is verified by ADA. */
class ChatViewModel(
    private val api: AdaApi, private val store: SessionStore, private val allowDebugHttp: Boolean,
    private val pollDelaysMs: List<Long> = listOf(0, 1000, 2000, 4000, 8000, 16000),
    private val voiceClock: () -> Long = System::currentTimeMillis,
    edgePlatform: dev.ada.assistant.edge.DraftPlatform? = null,
) : ViewModel() {
    private val mutableState = MutableStateFlow(ChatState())
    internal val library = androidx.compose.runtime.mutableStateOf<ConversationLibrary?>(null)
    val libraryVisible = androidx.compose.runtime.mutableStateOf(false)
    private val removalMutex = Mutex()
    private var removalNumber = 0L
    private var removalRevision = 0L
    private var openingConversation: UUID? = null

    fun openLibrary() = startLibrary(null,null,null)

    fun reviewDeletion(chat:UUID?=null,space:UUID?=null,document:UUID?=null) {
        if ((space!=null || document!=null) && state.value.capabilities?.space_management!=true) return
        startLibrary(chat,space,document)
    }

    private fun startLibrary(chat:UUID?,space:UUID?,document:UUID?) {
        if(state.value.capabilities?.conversation_library!=CHAT_LIBRARY) {
            update { it.copy(notice="Chat library is unavailable on this server. No chat was started.") }
            return
        }
        val owner=identity ?: return
        val connection=credential ?: return
        closeLibrary()
        readAloud.stop()
        dictation.clear()
        library.value=ConversationLibrary(this,viewModelScope,api,connection,owner).also {
            if (chat!=null || space!=null || document!=null) it.reviewOne(chat,space,document)
            else it.search()
        }
    }

    fun closeLibrary() {
        library.value?.clear()
        library.value=null
    }

    internal suspend fun syncChatRemovals(connection:ConnectionCredential,owner:SessionIdentity,epoch:Long=generation) = removalMutex.withLock {
        val dataEpoch=connection.dataEpoch ?: return@withLock
        while(current(epoch)) {
            val page=api.library(connection,LibraryAction.changes, kotlinx.serialization.json.buildJsonObject {
                put("after",kotlinx.serialization.json.JsonPrimitive(removalNumber))
            })
            val batch=(page as? ApiResult.Success)?.value ?: throw SessionStorageException()
            if(!current(epoch) || batch.owner!=owner.owner.toString()) throw SessionStorageException()
            if(batch.changes.isEmpty()) return@withLock
            var last=removalNumber
            for(change in batch.changes) {
                if(change.sequence!=last+1) throw SessionStorageException()
                val ids=change.ids.map(UUID::fromString).toSet()
                val requests=change.requests.map(UUID::fromString).toSet()
                val spaces=change.spaces.map(UUID::fromString).toSet()
                val files=change.documents.map(UUID::fromString).toSet()
                if(unsavedComposer?.conversation in ids) { composerSave?.cancel(); unsavedComposer=null }
                storage.withLock {
                    if(!current(epoch)) return@withLock
                    store.forgetChats(owner,dataEpoch,ids,requests)
                    if (spaces.isNotEmpty() || files.isNotEmpty()) {
                        store.documentPending(owner)?.takeIf { it.scopeId in spaces || it.sourceId in files }
                            ?.let { store.removeDocumentPending(owner,it.uploadId) }
                        store.memoryPending(owner)?.reservation?.takeIf { it.scopeId in spaces }
                            ?.let { store.removeMemoryPending(owner, it.claimId) }
                    }
                }
                if(!current(epoch)) throw SessionStorageException()
                drafts.keys.removeAll(ids)
                if (agents.state.value.journal?.conversationId in ids && identity == owner) {
                    state.value.capabilities?.let { agents.setVerifiedSession(connection, owner, it) }
                }
                removalRevision++
                if ((spaces.isNotEmpty() || files.isNotEmpty()) && identity==owner) {
                    state.value.capabilities?.let { features ->
                        val doc = documents.state.value
                        val selected = doc.scopes.items.firstOrNull { it.id == doc.scopeId && it.id !in spaces }
                        if (doc.scopeId in spaces || doc.detail?.source_id in files || doc.draft.sourceId in files ||
                            doc.pending?.sourceId in files || doc.screen == DocumentScreen.Browse && !doc.saving && doc.pending == null) {
                            documents.setVerifiedSession(connection,owner,features)
                            if (selected != null) documents.useNewSpace(selected)
                            if (state.value.destination == ChatDestination.Documents) documents.refreshScopes()
                        } else documents.refreshScopes()
                        if (spaces.isNotEmpty()) {
                            if (memory.state.value.scopeId in spaces) {
                                memory.setVerifiedSession(connection,owner,features)
                                if (state.value.destination == ChatDestination.Memory) memory.activate()
                            } else memory.refreshScopes()
                        }
                    }
                }
                val currentChat=openingConversation in ids || state.value.conversation?.id in ids ||
                    state.value.events.items.any { it.request_id in requests }
                val pending=state.value.pending?.message
                val cleared=pending?.conversationId in ids || pending?.body?.request_id in requests
                if(currentChat || cleared) {
                    if (currentChat) {
                        openingConversation = null
                        selection++; sourceSelection++
                    }
                    if (cleared) {
                        pollJob?.cancel(); pollJob = null
                        streamJob?.cancel(); streamJob = null
                    }
                    readAloud.stop()
                }
                curiosityTurns.removeAll(requests)
                if (voiceComposerBase?.first in ids) voiceComposerBase = null
                if(voice.state.value.savedDraftConversation in ids || currentChat) voice.reset(preserveWake=true)
                library.value?.removed(change.ids)
                update { prior ->
                    val next=prior.copy(conversations=prior.conversations.copy(loading=false,items=prior.conversations.items.filterNot { it.id in ids }),
                        scopes=prior.scopes.copy(loading=false,items=prior.scopes.items.filterNot { it.id in spaces }),
                        createScopeId=prior.createScopeId?.takeUnless { it in spaces },
                        newSpace=prior.newSpace?.takeUnless { it in spaces },
                        submittedMessages=prior.submittedMessages.filterNot { it.key in requests || it.value.conversationId in ids },
                        pending=prior.pending.takeUnless { cleared }, sources=prior.sources.filterKeys { it !in requests },
                        stream=prior.stream.takeUnless { cleared }, streamConnected=prior.streamConnected && !cleared,
                        stopping=prior.stopping && !cleared,
                        offlineDraft=prior.offlineDraft?.takeUnless { it.target.conversation in ids })
                    if(currentChat) next.copy(conversation=null,destination=when(prior.destination) {
                        ChatDestination.Documents, ChatDestination.Memory, ChatDestination.NewConversation -> prior.destination
                        else -> ChatDestination.Conversations
                    },draft="",events=ChatPage(),
                        sources=emptyMap(),sourceRequestId=null,sourceLabel=null,trace=null,stream=null,companion=null,
                        notice=if (library.value?.direct == true) "Conversation deleted." else "This conversation changed on another device.") else next
                }
                last=change.sequence
            }
            val receipt=api.library(connection,LibraryAction.ack,kotlinx.serialization.json.buildJsonObject {
                put("after",kotlinx.serialization.json.JsonPrimitive(last))
            })
            if(!current(epoch) || receipt !is ApiResult.Success || (receipt.value.sequence ?: 0)<last) throw SessionStorageException()
            removalNumber=last
            if(batch.changes.size<100) break
        }
    }

    private fun syncLibrary() {
        if(state.value.capabilities?.conversation_library!=CHAT_LIBRARY) return
        val owner=identity ?: return
        sessionWork { connection, epoch ->
            try {
                syncChatRemovals(connection,owner,epoch)
                if(current(epoch) && foreground && library.value?.resume(connection,owner)==false) closeLibrary()
            }
            catch(_:SessionStorageException) {
                if(current(epoch)) update { it.copy(notice="Conversation cleanup needs a connection. Retry when online.") }
            }
        }
    }
    val state = mutableState.asStateFlow()
    val memory = MemoryController(api, store, viewModelScope) { expire() }
    val documents = DocumentController(api, store, viewModelScope, { expire() })
    val entities = EntityController(api, store, viewModelScope, { expire() })
    val proposals = ProposalController(api, store, viewModelScope, { expire() })
    val research = ResearchController(api, store, viewModelScope) { expire() }
    val curiosity = CuriosityController(api, store, viewModelScope) { expire() }
    val readAloud=ReadAloudController(api,viewModelScope) { expire() }
    val dictation = LaptopSpeechController(api, viewModelScope) { expire() }
    fun approveDictation(id:UUID,result:LaptopInterpretation,text:String):Boolean {
        val chat=state.value
        if(!foreground || chat.destination!=ChatDestination.Chat || chat.conversation?.scope_id!=id ||
            chat.pending!=null || chat.draft.isNotEmpty() || voice.captureActive || voice.state.value.draft!=null ||
            dictation.state.value.result!==result || result.epoch!=credential?.dataEpoch ||
            text.isBlank() || text.codePointCount(0,text.length)>4000) return false
        dictation.clear()
        updateDraft(text)
        return true
    }
    val privateHistory = PrivateHistoryController(api, viewModelScope) { expire() }
    val observations = ObservationController(api, viewModelScope) { expire() }
    val bedtime = BedtimeController(api, viewModelScope) { expire() }
    val connected = ConnectedController(api, viewModelScope) { expire() }
    val calendar = CalendarAnswers(api, viewModelScope) { expire() }
    val reminders = ReminderAnswers(api, viewModelScope, { expire() }) { scope, definition, done -> scheduling.remind(scope, definition, done) }
    val modes = ModeController(api, viewModelScope,store) { expire() }
    val station = StationController(api, viewModelScope) { expire() }
    val personal = PersonalController(api, viewModelScope) { expire() }
    val study = StudyController(api, viewModelScope) { expire() }
    val codeSession = SelectionController(api, viewModelScope) { expire() }
    val debate = DebateController(api, viewModelScope) { expire() }
    val vision = VisionController(api, viewModelScope) { expire() }
    val life = LifeController(api, viewModelScope) { expire() }
    val journal = JournalController(api, viewModelScope) { expire() }
    val work = WorkController(api, store, viewModelScope) { expire() }
    val edge = EdgeController(api, store, viewModelScope, edgePlatform) { expire() }
    val reflection = ReflectionController(api, store, viewModelScope) { expire() }
    val scheduling = ScheduleController(api, store, viewModelScope) { expire() }
    private val curiosityTurns = mutableSetOf<UUID>()
    private var coachingGeneration = 0L
    fun reportCompanion(rating: String) {
        val offer = state.value.companion?.offer ?: return
        val epoch = credential?.dataEpoch ?: return
        if (!foreground || state.value.destination != ChatDestination.Chat ||
            state.value.conversation?.scope_id != offer.scope_id || !state.value.useMemory) return
        if (work.feedback(offer, epoch, rating)) {
            hideCompanion()
            update { it.copy(notice = "Check the goal in Work for feedback status or corrections.") }
        }
    }

    fun hideCompanion() {
        coachingGeneration++
        if (state.value.companion != null || state.value.studyOffer!=null) update { it.copy(companion = null,studyOffer=null) }
    }

    private fun offerStudy(row:ConversationDto,rid:UUID){
        val key=++coachingGeneration
        sessionWork{c,epoch->
            fun visible()=current(epoch) && foreground && state.value.destination==ChatDestination.Chat &&
                state.value.conversation?.id==row.id && key==coachingGeneration && state.value.useMemory &&
                !voice.captureActive && state.value.pending==null && !state.value.connecting
            if(!visible())return@sessionWork
            val res=api.studyBreak(c,row.scope_id,StudyBreak(rid,row.id))
            if(!visible())return@sessionWork
            if(res is ApiResult.Failure && res.reason==ApiFailure.Unauthorized){expire();return@sessionWork}
            val card=(res as? ApiResult.Success)?.value?.items?.singleOrNull()?:return@sessionWork
            if(card.active && card.until>System.currentTimeMillis() && (card.question?.length?:0) in 1..1280)
                update{it.copy(studyOffer=rid to card)}
        }
    }
    private fun optionalClosingLine(conversation: ConversationDto, request: UUID, typed: Boolean) {
        if (!typed || state.value.capabilities?.goal_coaching != COACH_PROTOCOL) {
            curiosity.afterReply(conversation, request)
            return
        }
        val key = ++coachingGeneration
        sessionWork { connection, epoch ->
            fun visible() = current(epoch) && key == coachingGeneration && foreground &&
                state.value.conversation?.id == conversation.id && state.value.destination == ChatDestination.Chat &&
                state.value.capabilities?.goal_coaching == COACH_PROTOCOL && state.value.pending == null &&
                !state.value.connecting && state.value.useMemory && !voice.captureActive
            suspend fun ask(body: CoachTurn): CoachCompanion? {
                if (!visible()) return null
                val response = try { api.companion(connection, request, body) }
                    catch (cancelled: CancellationException) { throw cancelled }
                    catch (_: Exception) { return null }
                if (!visible()) return null
                if (response is ApiResult.Failure && response.reason == ApiFailure.Unauthorized) {
                    expire()
                    return null
                }
                return (response as? ApiResult.Success)?.value?.takeIf {
                    it.version == COACH_PROTOCOL && it.request_id == request
                }
            }
            val initial = CoachTurn(UUID.randomUUID(), conversation.id, connection.dataEpoch ?: return@sessionWork, "reserve")
            val reservation = ask(initial) ?: return@sessionWork
            if (reservation.offer != null) return@sessionWork
            val id = reservation.reservation_id
            if (id == null) {
                if (!reservation.suppress_curiosity) curiosity.afterReply(conversation, request)
                return@sessionWork
            }
            if (id != initial.operation_id || !reservation.suppress_curiosity) return@sessionWork
            val final = ask(initial.copy(operation_id = UUID.randomUUID(), stage = "present", offer_id = id)) ?: return@sessionWork
            val offer = final.offer ?: return@sessionWork
            if (visible() && final.suppress_curiosity && final.reservation_id == null &&
                offer.id == id && offer.scope_id == conversation.scope_id && offer.revision > 0 &&
                offer.work_revision > 0 && offer.sequence >= 0 && offer.tactic in coachTactics &&
                offer.line.length in 1..640 && voiceTextValid(offer.line)) {
                update { it.copy(companion = final) }
            }
        }
    }
    val agents = AgentController(api, store, viewModelScope, { expire() })
    val episodes = EpisodeController(api, store, viewModelScope, { expire() })
    val expression = ExpressionController(api, store, viewModelScope, { expire() })
    val learning = LearningController(api, store, viewModelScope, { expire() })
    val voice = VoiceController(api, store, viewModelScope, { expire() }, voiceClock)
        .also {
            it.follows = { words -> calendar.follows(words) }
            it.askCalendar = { words -> (askReminder(words) || askCalendar(words, spoken = true)).also { taken ->
                if (taken && state.value.draft.isNotEmpty()) updateDraft("") // Typed words before the spoken ones were part of the question.
            } }
        }
    val security = SecurityController(api, store, viewModelScope, { expire() },
        { server, token -> rotateCredential(server, token) },
        { expire(null, "Saved server content was deleted. Local private recovery data was cleared. Backups and offline devices may retain copies.") })
    private val mutablePasswordSessions = MutableStateFlow<List<LoginSessionDto>>(emptyList())
    val passwordSessions = mutablePasswordSessions.asStateFlow()
    private var renewalJob: Job? = null
    private var reconnectJob: Job? = null
    private var reconnectAttempts = 0
    private var composerSave: Job? = null
    private var unsavedComposer: ComposerDraft? = null
    private var captureRenewalDeadline:Job?=null
    private var accessExpiresAt: Long? = null
    private var loginFamily:UUID?=null
    private var credential: ConnectionCredential? = null
    private var identity: SessionIdentity? = null
    private var generation = 0L
    private val jobs = mutableSetOf<Job>()
    private var pollJob: Job? = null
    private var streamJob: Job? = null
    private var foreground = true
    private val storage = Mutex()
    private val sessionRefresh=PasswordRefreshCoordinator.forStore(store)
    private var cleanupJob: Job? = null
    private var cleanupFailed = false
    private val drafts = mutableMapOf<UUID, Draft>()
    private var voiceComposerBase: Pair<UUID, String>? = null
    private var selection = 0L
    private var sourceSelection = 0L
    private var retryNotBefore = 0L
    private data class Draft(val text: String = "", val memory: Boolean = true, val at: String = "", val documents: Boolean = false)

    init { require(pollDelaysMs.isNotEmpty() && pollDelaysMs.size <= 12 && pollDelaysMs.all { it in 0..60_000 }); sessionRefresh.foreground(this,true) }
    override fun onCleared() { sessionRefresh.foreground(this,false); super.onCleared() }
    private fun update(block: (ChatState) -> ChatState) {
        val previous = mutableState.value.destination
        val previousConversation = mutableState.value.conversation?.id
        val updated = block(mutableState.value)
        mutableState.value = if (updated.destination != ChatDestination.Chat ||
            updated.conversation?.id != previousConversation) updated.copy(requestedPanel=null) else updated
        val next = mutableState.value
        readAloud.observe(next)
        if (previous == ChatDestination.PrivateHistory && next.destination != previous) privateHistory.clear()
        if (previous == ChatDestination.Observations && next.destination != previous) observations.clear()
        if (previous == ChatDestination.Bedtime && next.destination != previous) bedtime.clear()
        if (previous == ChatDestination.Connected && next.destination != previous) connected.clear()
        if (previous == ChatDestination.Station && next.destination != previous) station.clear()
        if (previous == ChatDestination.Personal && next.destination != previous) personal.clear()
        if (previous == ChatDestination.Study && next.destination != previous) study.clear()
        if (previous == ChatDestination.Selection && next.destination != previous) codeSession.clear()
        if (previous == ChatDestination.Debate && next.destination != previous) debate.clear()
        if (previous == ChatDestination.Vision && next.destination != previous) vision.clear()
        if (previous == ChatDestination.Life && next.destination != previous) life.clear()
        if (previous == ChatDestination.Journal && next.destination != previous) journal.clear()
        work.observeVisible(next.destination == ChatDestination.Work)
        edge.observeVisible(next.destination == ChatDestination.Edge)
        voice.context(next.conversation, next.destination == ChatDestination.Chat, next.pending != null)
        val conversationChanged = previousConversation != next.conversation?.id
        if (conversationChanged) reminders.clear()
        if (previous == ChatDestination.Chat && (next.destination != ChatDestination.Chat || conversationChanged)) {
            calendar.clear()
            readNext = null
            readAloud.stop()
            dictation.clear()
            streamJob?.cancel()
            mutableState.value = next.copy(streamConnected = false)
        }
        if ((previous != ChatDestination.Chat || conversationChanged) && next.destination == ChatDestination.Chat &&
            next.conversation?.id == next.pending?.message?.conversationId && foreground && next.pending != null) {
            connectStream()
        }
    }
    fun observeForeground(visible: Boolean) {
        if (!visible) readAloud.stop()
        if (!visible) dictation.clear()
        if (!visible) privateHistory.clear()
        if(visible && !foreground) refreshOffline()
        if (!visible) observations.clear()
        if (!visible) bedtime.clear()
        if (!visible) connected.clear()
        if (!visible) calendar.clear()
        if (!visible) station.clear()
        if (!visible) personal.clear()
        if (!visible) study.clear()
        if (!visible) codeSession.clear()
        if (!visible) debate.clear()
        if (!visible) vision.clear()
        if (!visible) life.clear()
        if (!visible) { hideCompanion(); journal.clear() }
        val resumed=visible && !foreground
        sessionRefresh.foreground(this,visible)
        foreground = visible
        if(!visible)modes.hold()
        if (!visible) {
            library.value?.verified=false
            reconnectJob?.cancel()
            unsavedComposer?.let { queueComposer(it, immediate = true) }
        } else if (resumed && state.value.canRetryConnection) connectionAvailable()
        else if(resumed) syncLibrary()
        voice.observeForeground(visible)
        scheduling.observeForeground(visible); reflection.observeForeground(visible); work.observeForeground(visible)
        edge.observeForeground(visible)
        // Join any in-flight service rotation before exposing private views or sending
        // a request with the access token that was current before backgrounding.
        if(resumed && accessExpiresAt!=null && credential!=null) { restore(); return }
        if (!visible) { renewalJob?.cancel(); renewalJob = null; streamJob?.cancel(); update { it.copy(streamConnected = false) } }
        else if (state.value.destination == ChatDestination.Chat && state.value.pending != null) reconcile()
        if (visible && accessExpiresAt?.let { it - System.currentTimeMillis() < 60_000 } == true) { renewSession(); return }
        if (visible && renewalJob == null && accessExpiresAt != null) scheduleRenewal(accessExpiresAt!!, generation)
        if (visible && credential != null) sessionWork { c, epoch -> value(api.me(c), epoch) }
    }
    private fun launchWork(block: suspend () -> Unit): Job {
        val launchedEpoch = generation
        return viewModelScope.launch {
        try { block() }
        catch (cancelled: CancellationException) { throw cancelled }
        catch (_: Exception) {
            if(current(launchedEpoch) && state.value.connecting && voice.captureActive && voice.state.value.longFormEnabled) {
                expire(ApiFailure.IncompatibleContract,"Recording stopped because sign-in could not be verified. Reconnect before continuing."); return@launch
            }
            if (current(launchedEpoch)) update { it.copy(connecting = false, creating = false, creatingProfile = false,
                upgrading = false, sourceLoading = false, traceLoading = false,
                conversations = it.conversations.copy(loading = false), profiles = it.profiles.copy(loading = false),
                scopes = it.scopes.copy(loading = false), events = it.events.copy(loading = false),
                pending = it.pending?.let { pending -> if (pending.phase == PendingPhase.Submitting) pending.copy(phase = PendingPhase.Unknown) else pending },
                fault = ApiFailure.IncompatibleContract, notice = "The operation could not be completed safely. Reconnect or refresh before continuing.") }
        }
        }.also { job -> jobs += job; job.invokeOnCompletion { jobs -= job } }
    }
    private fun current(epoch: Long) = epoch == generation
    private fun resetControllers() {
        security.reset()
        memory.reset()
        documents.reset()
        entities.reset()
        proposals.reset()
        agents.reset()
        research.reset()
        hideCompanion(); curiosity.reset(); curiosityTurns.clear(); scheduling.reset(); reflection.reset(); work.reset(); readAloud.stop(); readAloud.bind(null,false); dictation.bind(null,false); privateHistory.bind(null,false); observations.bind(null,false); bedtime.bind(null,false); connected.bind(null,false); calendar.attach(null,false); reminders.attach(null,false); modes.bind(null,false); station.bind(null,false); personal.bind(null,false); study.bind(null,false); codeSession.bind(null,false); debate.bind(null,false); vision.bind(null,false); life.bind(null,false); journal.bind(null, false); edge.reset()
        episodes.reset()
        expression.reset()
        learning.reset()
    }
    private fun resetMemory(preserveWake:Boolean=false,renewLibrary:Boolean=false) {
        if(renewLibrary && library.value?.mode=="Incognito") library.value?.verified=false else closeLibrary()
        removalNumber=0L
        openingConversation = null
        reconnectJob?.cancel()
        composerSave?.cancel()
        unsavedComposer = null
        voiceComposerBase = null
        mutablePasswordSessions.value = emptyList()
        renewalJob?.cancel(); renewalJob = null; accessExpiresAt = null; loginFamily=null
        captureRenewalDeadline?.cancel();captureRenewalDeadline=null
        resetControllers(); voice.reset(preserveWake)
        generation++; selection++; sourceSelection++
        jobs.toList().forEach { it.cancel() }; jobs.clear(); pollJob = null
        credential = null; identity = null; drafts.clear(); retryNotBefore = 0
    }
    private fun expire(reason: ApiFailure? = ApiFailure.Unauthorized, notice: String? = null) {
        resetMemory()
        mutableState.value = ChatState(fault = reason, notice = notice)
        clearDurably(reportSuccess = reason == null)
    }
    private fun clearDurably(reportSuccess: Boolean = false) {
        val previous = cleanupJob
        val epoch = generation
        // A subsequent Connect or Activity teardown must not cancel a requested logout.
        cleanupJob = viewModelScope.launch(NonCancellable) {
            previous?.join()
            try {
                storage.withLock { store.clear() }; cleanupFailed = false
                if (reportSuccess && current(epoch) && mutableState.value.account == null) update {
                    it.copy(notice = "Disconnected. Private drafts, sources and recovery state were cleared.")
                }
            } catch (_: Exception) {
                cleanupFailed = true
                if (current(epoch) && mutableState.value.account == null) update { it.copy(connecting = false,
                    fault = ApiFailure.IncompatibleContract,
                    notice = "Private data is hidden, but encrypted recovery data could not be removed. Resolve device storage before reconnecting.") }
            }
        }
    }
    private suspend fun awaitCleanup(): Boolean {
        cleanupJob?.join()
        if (!cleanupFailed) return true
        return try { storage.withLock { store.clear() }; cleanupFailed = false; true }
        catch (_: Exception) { false }
    }
    fun logout(all: Boolean = false) {
        val previous = credential
        val owner=identity; val family=loginFamily
        val revoke = accessExpiresAt != null || all
        if(previous==null || owner==null || !revoke) {expire(reason=null); return}
        // Hide/revoke local audio immediately, then join an in-flight rotation
        // before server sign-out and durable cleanup. Never revoke with an old
        // access token while the service is consuming its refresh replacement.
        resetMemory(); mutableState.value=ChatState(notice="Signing out. Private local data is being cleared.")
        val epoch = generation
        val before=cleanupJob
        cleanupJob=viewModelScope.launch(NonCancellable) {
            before?.join()
            val result=if(family!=null) sessionRefresh.logout(api,store,owner,family,previous,all,allowDebugHttp) else api.logoutSession(previous,all)
            try {
                storage.withLock {store.clear()}; cleanupFailed=false
                if(current(epoch)) update {it.copy(notice=if(result is ApiResult.Failure) "Local data cleared. Server sign-out was not confirmed. Reconnect and revoke the session or ask the local operator to reset your password." else "Signed out. Private local data cleared.")}
            } catch (_:Exception) {
                cleanupFailed=true
                if(current(epoch)) update {it.copy(fault=ApiFailure.IncompatibleContract,notice="Private data is hidden, but encrypted recovery data could not be removed. Resolve device storage before reconnecting.")}
            }
        }
    }
    fun disconnect() = expire(reason = null)

    fun retryConnection() {
        if (state.value.canRetryConnection && !state.value.connecting) restore()
    }

    fun connectionAvailable() {
        if(foreground) syncLibrary()
        if (foreground && state.value.canRetryConnection && reconnectAttempts < 3)
            scheduleReconnect(generation, 750)
    }

    private fun scheduleReconnect(epoch: Long, waitMs: Long) {
        reconnectJob?.cancel()
        reconnectJob = viewModelScope.launch {
            delay(waitMs)
            if (current(epoch) && foreground && state.value.canRetryConnection && reconnectAttempts < 3) {
                reconnectAttempts++
                restoreConnection(false)
            }
        }
    }

    private fun showConnectionFailure(epoch: Long, failure: ApiFailure, safeToRetry: Boolean) {
        if (!current(epoch)) return
        val banner = when {
            failure == ApiFailure.Tls -> "Connection cannot be verified"
            !safeToRetry -> "Sign in again"
            failure == ApiFailure.ServerNotReady || failure == ApiFailure.Http(503) -> "Server starting"
            failure in setOf(ApiFailure.Dns, ApiFailure.Unreachable, ApiFailure.Timeout) -> "Server offline"
            else -> "Connection cannot be verified"
        }
        val retryable = safeToRetry && (banner == "Server starting" || banner == "Server offline")
        dev.ada.assistant.audio.WakeAuthority.listener()?.let { grant ->
            if (retryable) dev.ada.assistant.audio.WakeAuthority.unreachable(grant)
            else dev.ada.assistant.audio.WakeAuthority.revokeLease(grant.leaseId)
        }
        update { it.copy(connecting = false, fault = failure, connectionBanner = banner, canRetryConnection = retryable) }
        if (retryable && foreground)
            listOf(2000L, 8000L, 30000L).getOrNull(reconnectAttempts)?.let { scheduleReconnect(epoch, it) }
    }

    fun restore(forceRotation:Boolean=false) {
        reconnectAttempts = 0
        restoreConnection(forceRotation)
    }

    private fun restoreConnection(forceRotation: Boolean) {
        val draft = unsavedComposer
        resetMemory(preserveWake=true,renewLibrary=true); mutableState.value = ChatState(connecting = true)
        val epoch = generation
        launchWork {
            if (!awaitCleanup()) { if (current(epoch)) expire(ApiFailure.IncompatibleContract, "Private recovery storage could not be cleared safely. Resolve device storage before reconnecting."); return@launchWork }
            val saved = try {
                storage.withLock {
                    if (!current(epoch)) return@launchWork
                    if (draft != null) store.saveComposerDraft(draft)
                    store.readCredential()
                }
            } catch (_: Exception) {
                if (current(epoch)) update { it.copy(connecting = false,
                    notice = "Secure storage is unavailable. The latest draft may be unsaved.") }
                return@launchWork
            }
            if (!current(epoch)) return@launchWork
            if (saved == null) {
                closeLibrary()
                storage.withLock { if (current(epoch)) store.clear() }
                update { it.copy(connecting = false, notice = "Connect with a current token. Unusable encrypted state is discarded.") }
                return@launchWork
            }
            if (saved.passwordSession) {
                if (saved.refreshPending) {
                    showConnectionFailure(epoch, ApiFailure.Unauthorized, false)
                    return@launchWork
                }
                val rotation = sessionRefresh.refresh(api,store,saved,allowDebugHttp,force=forceRotation)
                if (!current(epoch)) return@launchWork
                if (rotation is ApiResult.Failure) {
                    if (rotation.refreshDelivery == RefreshDelivery.Rejected) {
                        expire(ApiFailure.Unauthorized, "Sign in again")
                    } else {
                        showConnectionFailure(epoch, rotation.reason, rotation.refreshDelivery == RefreshDelivery.NotSent)
                    }
                    return@launchWork
                }
                val result = (rotation as ApiResult.Success).value
                establish(saved.identity.server, result.access_token, epoch, expectedOwner = saved.identity.owner,
                    refreshToken = result.refresh_token, expiresAt = result.access_expires_at, loginSessionId=result.session_id, passwordResult=result)
            } else establish(saved.identity.server, saved.token, epoch, expectedOwner = saved.identity.owner)
        }
    }

    fun passwordLogin(server: String, username: String, password: String) {
        resetMemory(); mutableState.value = ChatState(connecting = true); clearDurably()
        val epoch = generation
        launchWork {
            if (!awaitCleanup() || !current(epoch)) return@launchWork
            val result = value(api.passwordLogin(server, username, password, allowDebugHttp), epoch) ?: return@launchWork
            establish(server, result.access_token, epoch, refreshToken = result.refresh_token, expiresAt = result.access_expires_at, loginSessionId=result.session_id, passwordResult=result)
        }
    }
    fun loadPasswordSessions() = sessionWork { connection, epoch ->
        value(api.loginSessions(connection), epoch)?.let { mutablePasswordSessions.value = it }
    }
    fun revokePasswordSession(id: UUID) = sessionWork { connection, epoch ->
        if (value(api.revokeLoginSession(connection, id), epoch) != null && current(epoch)) restore()
    }
    fun changePassword(old: String, replacement: String) = sessionWork { connection, epoch ->
        if (value(api.changePassword(connection, old, replacement), epoch) != null && current(epoch))
            expire(null, "Password changed. Sign in again. Other password sessions were revoked.")
    }
    private fun scheduleRenewal(expiresAt: Long, epoch: Long) {
        renewalJob = viewModelScope.launch {
            val remaining = expiresAt - System.currentTimeMillis()
            delay((remaining - minOf(60_000, remaining / 2)).coerceAtLeast(1000))
            if (current(epoch) && foreground) renewSession()
        }
    }
    /** The open chat, or the first listed one, so opening ADA is enough to turn listening back on. */
    fun wakeConversation(): ConversationDto? = state.value.let { chat ->
        chat.conversation ?: chat.conversations.items.firstOrNull()?.takeIf { chat.account != null && chat.destination != ChatDestination.Chat }
    }
    fun armHelloAda(offlineAllowed: Boolean = false, ready: (Boolean) -> Unit) {
        val c=credential; val owner=identity; val row=wakeConversation()
        if(c==null || owner==null || row==null || !foreground || voice.captureActive || state.value.pending!=null) { ready(false); return }
        val epoch=generation
        launchWork {
            val user=value(api.me(c),epoch)
            if(!current(epoch) || !foreground || wakeConversation()?.id!=row.id || user==null || user.id!=owner.owner || user.data_epoch!=c.dataEpoch) { ready(false); return@launchWork }
            val until=accessExpiresAt ?: (System.currentTimeMillis()+120000)
            if(until<=System.currentTimeMillis()) { ready(false); return@launchWork }
            dev.ada.assistant.audio.WakeAuthority.arm(dev.ada.assistant.audio.WakeAuthority.Grant(owner,row.id,row.scope_id,user.data_epoch,until,persistent=true,sessionId=store.readCredential()?.loginSessionId,offlineAllowed=offlineAllowed))
            ready(true)
        }
    }
    fun renewSession() {
        if(voice.captureActive && voice.state.value.longFormEnabled && foreground && accessExpiresAt!=null) renewDuringCapture()
        else restore(forceRotation=true)
    }
    private fun renewDuringCapture() {
        if(state.value.connecting) return
        val owner=identity ?: return; val old=credential ?: return; val row=state.value.conversation ?: return
        val account=state.value.account ?: return
        renewalJob?.cancel(); renewalJob=null
        generation++; selection++; sourceSelection++
        jobs.toList().forEach {it.cancel()}; jobs.clear(); pollJob=null; streamJob=null
        drafts.clear(); mutablePasswordSessions.value=emptyList()
        resetControllers(); voice.hidePrivatePlayback()
        // Hide saved private views; keep only the current owner-controlled mic/editor
        // and Stop control alive. No new private request may use the old access token.
        mutableState.value=ChatState(account=account,conversation=row,capabilities=state.value.capabilities,
            destination=ChatDestination.Chat,connecting=true,draft=state.value.draft,
            notice="Renewing sign-in. Recording stays local; release or Stop still works.")
        val epoch=generation
        captureRenewalDeadline=viewModelScope.launch {
            delay(((accessExpiresAt ?: 0)-System.currentTimeMillis()).coerceAtLeast(1))
            if(current(epoch) && state.value.connecting) expire(ApiFailure.Unauthorized,"Recording stopped because sign-in renewal exceeded the current session expiry.")
        }
        launchWork {
            val saved=store.readCredential()
            if(saved==null || saved.identity!=owner || saved.dataEpoch!=old.dataEpoch || !saved.passwordSession) {if(current(epoch)) expire();return@launchWork}
            val renewal = sessionRefresh.refresh(api, store, saved, allowDebugHttp, force = true)
            if (!current(epoch)) return@launchWork
            if (renewal is ApiResult.Failure) {
                // Audio stops even when the readiness check proves the secret was never sent.
                if (renewal.refreshDelivery == RefreshDelivery.Rejected) {
                    expire(ApiFailure.Unauthorized, "Sign in again")
                } else {
                    resetMemory()
                    mutableState.value = ChatState(notice = "Recording stopped during sign-in renewal.")
                    reconnectAttempts = 0
                    showConnectionFailure(generation, renewal.reason, renewal.refreshDelivery == RefreshDelivery.NotSent)
                }
                return@launchWork
            }
            val rotated = (renewal as ApiResult.Success).value
            val next=ConnectionCredential.parse(owner.server,rotated.access_token,allowDebugHttp) ?: run {if(current(epoch)) expire(ApiFailure.IncompatibleContract);return@launchWork}
            next.dataEpoch=saved.dataEpoch
            val user=value(api.me(next),epoch) ?: run {if(current(epoch)) expire();return@launchWork}
            val owned=value(api.conversation(next,row.id),epoch) ?: run {if(current(epoch)) expire();return@launchWork}
            val features=value(api.capabilities(next),epoch) ?: run {if(current(epoch)) expire();return@launchWork}
            if(!current(epoch)) return@launchWork
            if(user.id!=owner.owner || user.data_epoch!=saved.dataEpoch || owned.id!=row.id || owned.scope_id!=row.scope_id) {expire();return@launchWork}
            if(!foreground || state.value.destination!=ChatDestination.Chat || state.value.conversation?.id!=row.id) {restore();return@launchWork}
            if(!voice.renewCaptureSession(next,owner,features,owned)) {expire(ApiFailure.IncompatibleContract);return@launchWork}
            credential=next; accessExpiresAt=rotated.access_expires_at; loginFamily=rotated.session_id
            captureRenewalDeadline?.cancel();captureRenewalDeadline=null
            setControllerSessions(next,owner,features)
            update {it.copy(connecting=false,conversation=owned,capabilities=features,notice=null,fault=null)}
            scheduleRenewal(rotated.access_expires_at,epoch); refreshEvents()
        }
    }

    fun connect(server: String, token: String) {
        resetMemory(); mutableState.value = ChatState(connecting = true)
        // An explicit connection is an account/server switch. Restore is the
        // separate identity-verified path that retains a recovery journal.
        clearDurably()
        val epoch = generation
        launchWork { establish(server, token, epoch) }
    }
    fun rotateCredential(server: String, token: String) {
        val previous = identity ?: run { connect(server, token); return }
        val normalized = ConnectionCredential.parse(server, token, allowDebugHttp)?.server?.toString()
        if (normalized != previous.server) { connect(server, token); return }
        resetMemory(); mutableState.value = ChatState(connecting = true)
        val epoch = generation
        launchWork { establish(server, token, epoch, expectedOwner = previous.owner) }
    }

    private fun setControllerSessions(connection:ConnectionCredential,verified:SessionIdentity,features:CapabilitiesDto) {
        memory.setVerifiedSession(connection, verified, features)
        documents.setVerifiedSession(connection, verified, features)
        entities.setVerifiedSession(connection, verified, features)
        proposals.setVerifiedSession(connection, verified, features)
        agents.setVerifiedSession(connection, verified, features)
        research.setVerifiedSession(connection, verified, features)
        curiosity.setVerifiedSession(connection, verified, features)
        scheduling.setVerifiedSession(connection, verified, features); reflection.setVerifiedSession(connection, verified, features); work.setVerifiedSession(connection, verified, features)
        readAloud.stop()
        readAloud.bind(connection,features.playback_protocol==LAPTOP_SPEECH)
        dictation.bind(connection, features.speech_protocol==LAPTOP_SPEECH)
        privateHistory.bind(connection, features.history_protocol == PRIVATE_HISTORY)
        observations.bind(connection, features.observation_protocol == OBSERVATIONS)
        bedtime.bind(connection, features.bedtime_protocol == BEDTIME)
        connected.bind(connection, features.connected_protocol == CONNECTED)
        calendar.attach(connection, features.connected_protocol == CONNECTED, features.gmail_read && features.mail_questions == MAIL_ASK)
        reminders.attach(connection, features.reminder_suggestions == REMINDER_ASK && features.scheduling_protocol == "ada-scheduling-v1")
        modes.bind(connection, features.outreach_protocol==OUTREACH)
        station.bind(connection, features.station_protocol==STATION)
        personal.bind(connection, features.personal_protocol==PERSONAL)
        study.bind(connection, features.study_protocol==STUDY); study.writing=features.study_questions==STUDY_WRITER
        codeSession.bind(connection, features.selection_protocol==SELECTION)
        debate.bind(connection, features.debate_protocol==DEBATE)
        vision.bind(connection, frameProcessor(features.frame_protocol)!=null)
        life.bind(connection, features.life_protocol==LIFE); life.writing=features.recap_writing==RECAP_WRITER
        journal.bind(connection, features.journal_protocol == JOURNAL)
        edge.setVerifiedSession(connection, verified, features)
        episodes.setVerifiedSession(connection, verified, features)
        expression.setVerifiedSession(connection, verified, features)
        learning.setVerifiedSession(connection, verified, features)
        security.setVerifiedSession(connection, verified, features)
    }
    private suspend fun establish(server: String, token: String, epoch: Long, expectedOwner: UUID? = null, refreshToken: String? = null, expiresAt: Long? = null, loginSessionId: UUID?=null, passwordResult:PasswordSessionDto?=null) {
        if (!awaitCleanup()) {
            if (current(epoch)) expire(ApiFailure.IncompatibleContract, "Secure cleanup could not be confirmed. Resolve device storage before connecting.")
            return
        }
        if (!current(epoch)) return
        val connection = ConnectionCredential.parse(server, token, allowDebugHttp)
        if (connection == null) {
            storage.withLock { if (current(epoch)) store.clear() }
            if (current(epoch)) update { it.copy(connecting = false, fault = ApiFailure.Validation) }
            return
        }
        val normalized = connection.server.toString()
        storage.withLock {
            if (!current(epoch)) return
            if (store.readCredential()?.identity?.server?.let { it != normalized } == true) store.clear()
        }
        fun <T> verifiedRead(result: ApiResult<T>): T? {
            if (expectedOwner != null && result is ApiResult.Failure && result.reason != ApiFailure.Unauthorized) {
                // These are GETs, after a successful credential swap or for a saved bearer.
                showConnectionFailure(epoch, result.reason, true)
                return null
            }
            return value(result, epoch)
        }
        val user = verifiedRead(api.me(connection)) ?: return
        if (user.data_epoch < 0) { expire(ApiFailure.IncompatibleContract); return }
        connection.dataEpoch = user.data_epoch
        if (!current(epoch)) return
        if (expectedOwner != null && user.id != expectedOwner) {
            expire(ApiFailure.Unauthorized, "The stored account does not match this token. Connect again; old recovery data was cleared.")
            return
        }
        val features = verifiedRead(api.capabilities(connection)) ?: return
        if (!current(epoch)) return
        if (features.api_version != "v1" || features.authority != "server" || !features.chat) {
            expire(ApiFailure.IncompatibleContract); return
        }
        val verified = SessionIdentity(normalized, user.id)
        // Purging encrypted drafts requires a verified identity even on a fresh device.
        // Never expose pending work until every removal was applied and acknowledged.
        val stored = StoredCredential(verified, refreshToken ?: token, user.data_epoch,
            passwordSession = refreshToken != null, loginSessionId = loginSessionId)
        try {
            storage.withLock {
                if (!current(epoch)) return
                val existing = store.readCredential()
                // A service renewal may have advanced the rotating family during /me.
                if (refreshToken != null && existing?.identity == verified &&
                    existing.passwordSession && existing.token != refreshToken)
                    throw SessionStorageException(SessionStoreFailure.PendingConflict)
                store.saveCredential(stored)
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            if (current(epoch)) expire(ApiFailure.IncompatibleContract, "Secure storage is unavailable. Reconnect after resolving the device storage issue.")
            return
        }
        if(features.conversation_library==CHAT_LIBRARY) {
            try { syncChatRemovals(connection,verified,epoch) }
            catch(_:SessionStorageException) {
                if(current(epoch)) update { it.copy(connecting=false,canRetryConnection=true,
                    connectionBanner="Could not verify conversation changes. Reconnect before reopening saved drafts.") }
                return
            }
        }
        val savedPending = try {
            storage.withLock {
                if (!current(epoch)) return
                val latest = store.readCredential()
                if (latest?.identity != verified || latest.dataEpoch != user.data_epoch ||
                    latest.token != stored.token || latest.loginSessionId != loginSessionId || latest.refreshPending) {
                    update { it.copy(connecting = false, canRetryConnection = true,
                        connectionBanner = "Session changed. Reconnect to verify saved drafts.") }
                    return
                }
                store.pending(verified)
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            if (current(epoch)) expire(ApiFailure.IncompatibleContract, "Secure storage is unavailable. Reconnect after resolving the device storage issue.")
            return
        }
        if (!current(epoch)) return
        credential = connection; identity = verified; accessExpiresAt = expiresAt; loginFamily=loginSessionId
        if(features.conversation_library!=CHAT_LIBRARY || library.value?.resume(connection,verified)==false) closeLibrary()
        if(passwordResult!=null) sessionRefresh.remember(store,StoredCredential(verified,refreshToken!!,user.data_epoch,true,false,loginSessionId),passwordResult)
        if (expiresAt != null && foreground) scheduleRenewal(expiresAt, epoch)
        dev.ada.assistant.audio.WakeAuthority.current()?.takeIf { it.identity==verified && it.dataEpoch==user.data_epoch }?.let { active ->
            dev.ada.assistant.audio.WakeAuthority.extend(active,active.copy(expiresAt=expiresAt ?: System.currentTimeMillis()+120000,sessionId=loginSessionId))
        }
        voice.setVerifiedSession(connection, verified, features)
        setControllerSessions(connection,verified,features)
        update { it.copy(connecting = false, account = AccountSummary(normalized, user.id, user.name, features.provider, features.model),
            capabilities = features, destination = ChatDestination.Conversations,
            fault = null, notice = null,
            useMemory = features.memory_in_chat,
            pending = savedPending?.let { message -> PendingState(message, PendingPhase.Unknown) },
            submittedMessages = savedPending?.let { mapOf(it.body.request_id to it) } ?: emptyMap()) }
        refreshConversations(); refreshProfiles(); refreshScopes()
        refreshOffline()
        if (savedPending != null) {
            openConversation(savedPending.conversationId)
            reconcile()
        }
    }

    private fun failure(result: ApiResult.Failure, epoch: Long) {
        if (!current(epoch)) return
        if (result.code=="private_content_deleted") {
            update { it.copy(connecting=false,notice="This conversation or reply was deleted. Refresh your library.") }
            syncLibrary()
            return
        }
        if (result.reason == ApiFailure.Unauthorized) { expire(); return }
        update { it.copy(connecting = false, fault = result.reason) }
    }
    private fun <T> value(result: ApiResult<T>, epoch: Long): T? {
        if (!current(epoch)) return null
        return when (result) {
            is ApiResult.Success -> result.value
            is ApiResult.Failure -> { failure(result, epoch); null }
        }
    }
    private fun sessionWork(block: suspend (ConnectionCredential, Long) -> Unit) {
        if(state.value.connecting) return
        val connection = credential ?: return
        val epoch = generation
        launchWork { if (current(epoch)) block(connection, epoch) }
    }
    fun reviewPromise(event:EventDto,kind:String){
        val selected=mutableState.value.conversation?.scope_id?:return
        if(!foreground || mutableState.value.capabilities?.outreach_protocol!=OUTREACH ||
            event !in mutableState.value.events.items)return
        navigate(ChatDestination.Work)
        work.fromPromise(event,selected,kind,mutableState.value.capabilities?.promise_suggestions==PROMISE_NOTICE)
    }
    fun saveNextAction(event: EventDto) {
        val selected = mutableState.value.conversation?.scope_id ?: return
        navigate(ChatDestination.Work)
        work.fromReply(event, selected)
    }
    fun requestPanel(panel: ChatPanel?) {
        if (state.value.destination == ChatDestination.Chat && state.value.conversation != null)
            update { it.copy(requestedPanel = panel) }
    }

    fun navigate(destination: ChatDestination) {
        hideCompanion()
        if (destination == ChatDestination.Edge && mutableState.value.capabilities?.device_draft_sync != EDGE_PROTOCOL) return
        if (destination == ChatDestination.PrivateHistory && (!foreground || !(state.value.capabilities?.history_protocol == PRIVATE_HISTORY))) return
        if (destination == ChatDestination.Observations && (!foreground || !(state.value.capabilities?.observation_protocol == OBSERVATIONS))) return
        if (destination == ChatDestination.Bedtime && (!foreground || !(state.value.capabilities?.bedtime_protocol == BEDTIME))) return
        if (destination == ChatDestination.Connected && (!foreground || !(state.value.capabilities?.connected_protocol == CONNECTED))) return
        if (destination == ChatDestination.Station && (!foreground || !(state.value.capabilities?.station_protocol==STATION))) return
        if (destination == ChatDestination.Personal && (!foreground || !(state.value.capabilities?.personal_protocol==PERSONAL))) return
        if (destination == ChatDestination.Study && (!foreground || !(state.value.capabilities?.study_protocol==STUDY))) return
        if (destination == ChatDestination.Selection && (!foreground || !(state.value.capabilities?.selection_protocol==SELECTION))) return
        if (destination == ChatDestination.Debate && (!foreground || !(state.value.capabilities?.debate_protocol==DEBATE))) return
        if (destination == ChatDestination.Vision && (!foreground || frameProcessor(state.value.capabilities?.frame_protocol)==null)) return
        if (destination == ChatDestination.Life && (!foreground || !(state.value.capabilities?.life_protocol==LIFE))) return
        if (destination == ChatDestination.Journal && (!foreground || state.value.capabilities?.journal_protocol != JOURNAL)) return
        if (destination == ChatDestination.Work && mutableState.value.capabilities?.work_protocol != WORK_PROTOCOL) return
        if (destination == ChatDestination.Reflection && mutableState.value.capabilities?.reflection_protocol != "ada-reflection-v1") return
        if (destination == ChatDestination.Reflection) reflection.refresh()
        if (destination == ChatDestination.Schedules) {
            if (mutableState.value.capabilities?.scheduling_protocol != "ada-scheduling-v1") return
            scheduling.activate(mutableState.value.conversation?.scope_id ?: mutableState.value.scopes.items.firstOrNull()?.id)
        }
        if (mutableState.value.account == null) return
        if (destination == ChatDestination.Research && mutableState.value.capabilities?.web_research != "ada-web-research-v1") return
        if (destination == ChatDestination.Curiosity) {
            if (mutableState.value.capabilities?.curiosity_protocol != "ada-curiosity-v1") return
            curiosity.activate(mutableState.value.conversation?.scope_id)
        }
        if (destination == ChatDestination.Tools && mutableState.value.capabilities?.hasAgentTools() != true) return
        if (destination == ChatDestination.Episodes && mutableState.value.capabilities?.hasEpisodes() != true) return
        if (destination == ChatDestination.Memory) {
            if (mutableState.value.capabilities?.structured_memory != true) return
            memory.activate()
        }
        if (destination == ChatDestination.Documents) {
            if (mutableState.value.capabilities?.let { it.document_uploads && it.document_ingestion == "text_markdown_v1" } != true) return
            documents.activate()
        }
        if (destination == ChatDestination.Entities) {
            if (mutableState.value.capabilities?.let { it.scoped_entities && it.entity_writes && it.entity_resolution == "explicit_aliases_v1" } != true) return
            entities.activate()
        }
        if (destination == ChatDestination.Proposals) {
            if (mutableState.value.capabilities?.let { it.memory_review && it.memory_proposals == "selected_sources_v1" && it.memory_provenance == "review-v1" } != true) return
            proposals.activate()
        }
        openedFromExplore = destination.takeIf { mutableState.value.destination == ChatDestination.Explore }
        update { it.copy(destination = destination, fault = null) }
    }
    /** The screen reached directly from Explore, so Back returns to the list it was opened from. */
    private var openedFromExplore: ChatDestination? = null
    fun back() {
        if (mutableState.value.destination == ChatDestination.Memory && memory.back()) return
        if (mutableState.value.destination == ChatDestination.Documents && documents.back()) return
        if (mutableState.value.destination == openedFromExplore) { navigate(ChatDestination.Explore); return }
        navigate(when (mutableState.value.destination) {
        ChatDestination.Retrieval -> ChatDestination.Sources
        ChatDestination.Entities -> ChatDestination.Memory
        ChatDestination.Proposals -> ChatDestination.Memory
        ChatDestination.Research -> if (mutableState.value.conversation == null) ChatDestination.Conversations else ChatDestination.Chat
        ChatDestination.Curiosity -> if (mutableState.value.conversation == null) ChatDestination.Conversations else ChatDestination.Chat
        ChatDestination.PrivateHistory, ChatDestination.Observations, ChatDestination.Bedtime, ChatDestination.Connected, ChatDestination.Station, ChatDestination.Personal, ChatDestination.Study, ChatDestination.Selection, ChatDestination.Debate, ChatDestination.Vision, ChatDestination.Life, ChatDestination.Journal, ChatDestination.Edge, ChatDestination.Work, ChatDestination.Reflection, ChatDestination.Schedules -> if (mutableState.value.conversation == null) ChatDestination.Conversations else ChatDestination.Chat
        ChatDestination.Tools -> if (mutableState.value.conversation == null) ChatDestination.Conversations else ChatDestination.Chat
        ChatDestination.Episodes -> if (mutableState.value.conversation == null) ChatDestination.Conversations else ChatDestination.Chat
        ChatDestination.Sources -> if (mutableState.value.conversation == null) ChatDestination.Conversations else ChatDestination.Chat
        else -> ChatDestination.Conversations
        })
    }

    private fun <T> merge(old: List<T>, page: List<T>, id: (T) -> UUID): List<T> {
        val rows = linkedMapOf<UUID, T>()
        old.forEach { rows[id(it)] = it }; page.forEach { rows[id(it)] = it }
        return rows.values.toList()
    }
    fun refreshConversations() = loadConversations(true)
    fun loadMoreConversations() = loadConversations(false)
    private fun loadConversations(refresh: Boolean) {
        val revision = removalRevision
        val page = mutableState.value.conversations
        if (page.loading || (!refresh && !page.hasMore)) return
        val offset = if (refresh) 0 else page.nextOffset
        update { it.copy(conversations = page.copy(loading = true), fault = null) }
        sessionWork { connection, epoch ->
            val response = api.conversations(connection, PAGE_SIZE, offset)
            if (!current(epoch) || revision != removalRevision) return@sessionWork
            val rows = value(response, epoch)
            if (!current(epoch)) return@sessionWork
            update { it.copy(conversations = if (rows == null) it.conversations.copy(loading = false) else ChatPage(
                merge(if (refresh) emptyList() else it.conversations.items, rows) { row -> row.id }, false, rows.size == PAGE_SIZE, offset + rows.size)) }
        }
    }
    fun refreshProfiles() = loadProfiles(true)
    fun loadMoreProfiles() = loadProfiles(false)
    private fun loadProfiles(refresh: Boolean) {
        val page = mutableState.value.profiles
        if (page.loading || (!refresh && !page.hasMore)) return
        val offset = if (refresh) 0 else page.nextOffset
        update { it.copy(profiles = page.copy(loading = true)) }
        sessionWork { connection, epoch ->
            val rows = value(api.personalities(connection, PAGE_SIZE, offset), epoch)
            if (!current(epoch)) return@sessionWork
            update { it.copy(profiles = if (rows == null) it.profiles.copy(loading = false) else ChatPage(
                merge(if (refresh) emptyList() else it.profiles.items, rows) { row -> row.id }, false, rows.size == PAGE_SIZE, offset + rows.size)) }
        }
    }
    fun refreshScopes() = loadScopes(true)
    fun loadMoreScopes() = loadScopes(false)
    private fun loadScopes(refresh: Boolean) {
        val revision = removalRevision
        val page = mutableState.value.scopes
        if (page.loading || (!refresh && !page.hasMore)) return
        val offset = if (refresh) 0 else page.nextOffset
        update { it.copy(scopes = page.copy(loading = true)) }
        sessionWork { connection, epoch ->
            val rows = value(api.scopes(connection, PAGE_SIZE, offset), epoch)
            if (!current(epoch) || revision != removalRevision) return@sessionWork
            update { it.copy(scopes = if (rows == null) it.scopes.copy(loading = false) else ChatPage(
                merge(if (refresh) emptyList() else it.scopes.items, rows) { row -> row.id }, false, rows.size == PAGE_SIZE, offset + rows.size)) }
        }
    }

    fun openConversation(id: UUID) {
        hideCompanion()
        val version = ++selection
        openingConversation = id
        val draft = drafts[id] ?: Draft(memory = mutableState.value.capabilities?.memory_in_chat == true)
        update { it.copy(conversation = null, events = ChatPage(loading = true), destination = ChatDestination.Chat,
            draft = draft.text, useMemory = draft.memory, asOf = draft.at, useDocuments = draft.documents, fault = null, notice = null) }
        sessionWork { connection, epoch ->
            val result = api.conversation(connection, id)
            if (!current(epoch) || version != selection) return@sessionWork
            val row = value(result, epoch)
            if (!current(epoch)) return@sessionWork
            if (row == null || row.id != id) {
                openingConversation = null
                update { it.copy(conversation = null, events = ChatPage(), destination = ChatDestination.Conversations,
                    fault = if (row == null) it.fault else ApiFailure.IncompatibleContract) }
                return@sessionWork
            }
            val owner = identity ?: return@sessionWork
            val recovered = if (drafts[id] == null) storage.withLock {
                connection.dataEpoch?.let { store.composerDraft(owner, it) }
            } else null
            if (!current(epoch) || version != selection || identity != owner) return@sessionWork
            openingConversation = null
            val restored = recovered?.takeIf { it.identity == owner && it.dataEpoch == connection.dataEpoch &&
                it.scope == row.scope_id && it.conversation == row.id && drafts[id] == null }
            update {
                if (restored == null) it.copy(conversation = row, events = ChatPage())
                else it.copy(conversation = row, events = ChatPage(), draft = restored.text,
                    useMemory = restored.useMemory, useDocuments = restored.useDocuments, asOf = restored.asOf)
            }
            curiosity.activate(row.scope_id, row.id)
            refreshEvents()
        }
    }
    fun refreshEvents() = loadEvents(true)
    fun loadMoreEvents() = loadEvents(false)
    private fun loadEvents(refresh: Boolean) {
        val row = mutableState.value.conversation ?: return
        val page = mutableState.value.events
        if (page.loading || (!refresh && !page.hasMore)) return
        val offset = if (refresh) 0 else page.nextOffset
        val version = selection
        update { it.copy(events = page.copy(loading = true)) }
        sessionWork { connection, epoch ->
            val result = api.events(connection, row.id, PAGE_SIZE, offset)
            if (!current(epoch) || version != selection) return@sessionWork
            val events = value(result, epoch)
            if (!current(epoch)) return@sessionWork
            if (events == null && result is ApiResult.Failure && result.reason in listOf(ApiFailure.Forbidden, ApiFailure.NotFound)) {
                update { it.copy(conversation = null, events = ChatPage(), sources = emptyMap(), trace = null, destination = ChatDestination.Conversations) }
                return@sessionWork
            }
            update { it.copy(events = if (events == null) it.events.copy(loading = false) else ChatPage(
                merge(if (refresh) emptyList() else it.events.items, events) { event -> event.id }, false, events.size == PAGE_SIZE, offset + events.size)) }
        }
    }

    fun quickChat(space: UUID? = null) {
        val current = state.value
        if (current.creationUncertain) {
            update { it.copy(destination = ChatDestination.NewConversation) }
            return
        }
        if (current.capabilities?.conversation_library != CHAT_LIBRARY) {
            beginCreate()
            return
        }
        if (current.account == null || current.creating || current.connecting) return
        val time = java.time.LocalDateTime.now().format(java.time.format.DateTimeFormatter.ofPattern("MMM d · HH:mm:ss"))
        val body = kotlinx.serialization.json.buildJsonObject {
            put("operation_id", kotlinx.serialization.json.JsonPrimitive(UUID.randomUUID().toString()))
            put("mode", kotlinx.serialization.json.JsonPrimitive("normal"))
            put("title", kotlinx.serialization.json.JsonPrimitive("Chat · $time"))
            if (space != null) put("scope_id", kotlinx.serialization.json.JsonPrimitive(space.toString()))
        }
        val revision = removalRevision
        update { it.copy(creating = true, fault = null, notice = null) }
        sessionWork { connection, epoch ->
            val response = api.library(connection, LibraryAction.new, body)
            if (!current(epoch)) return@sessionWork
            update { it.copy(creating = false) }
            if (revision != removalRevision) { refreshConversations(); return@sessionWork }
            if (response is ApiResult.Failure) {
                failure(response, epoch)
                if (current(epoch) && ambiguous(response.reason)) {
                    update { it.copy(creationUncertain = true, notice = "Check the conversation list before starting another chat.") }
                    refreshConversations()
                }
                return@sessionWork
            }
            val id = runCatching { UUID.fromString((response as ApiResult.Success).value.id) }.getOrNull()
            if (id == null) {
                update { it.copy(creationUncertain = true, notice = "Check the conversation list before starting another chat.") }
                refreshConversations()
                return@sessionWork
            }
            refreshConversations()
            refreshScopes()
            if (state.value.destination == current.destination) openConversation(id)
        }
    }

    fun createNamedSpace(name: String) {
        val label = name.trim()
        val s = state.value
        if (label.isEmpty() || label.length > 120 || s.connecting || s.savingSpace || s.account == null) return
        update { it.copy(savingSpace = true, spaceNotice = null) }
        sessionWork { connection, epoch ->
            try {
                val response = api.createScope(connection, ScopeInputDto(label))
                if (!current(epoch)) return@sessionWork
                val row = value(response, epoch)
                if (row == null) {
                    if (current(epoch)) update { it.copy(spaceNotice = "Could not verify creation. Refresh the list before trying again.") }
                    return@sessionWork
                }
                update { it.copy(scopes = it.scopes.copy(items = listOf(row) + it.scopes.items.filterNot { old -> old.id == row.id }),
                    newSpace = row.id, createScopeId = if (it.destination==ChatDestination.NewConversation) row.id else it.createScopeId) }
                when (state.value.destination) {
                    ChatDestination.Documents -> documents.useNewSpace(row)
                    ChatDestination.Memory -> memory.useNewSpace(row)
                    else -> Unit
                }
            } finally {
                if (current(epoch)) update { it.copy(savingSpace = false) }
            }
        }
    }

    fun beginCreate() {
        update { it.copy(destination = ChatDestination.NewConversation, createTitle = "",
            createProfileId = it.createProfileId?.takeIf { selected -> it.selectedProfile?.id == selected || it.profiles.items.any { row -> row.id == selected } }
                ?: it.profiles.items.firstOrNull()?.id,
            createScopeId = null, creationUncertain = false, fault = null, notice = null) }
        refreshProfiles(); refreshScopes()
    }
    fun updateCreateTitle(title: String) = update { it.copy(createTitle = title) }
    fun acknowledgeProfileReview() = update { it.copy(profileUncertain = false,
        notice = "After reviewing the style list, a new creation is a conscious action and may duplicate an earlier uncertain outcome.") }
    fun acknowledgeConversationReview() = update { it.copy(creationUncertain = false,
        notice = "After reviewing conversations, a new creation is a conscious action and may duplicate an earlier uncertain outcome.") }
    fun selectProfile(id: UUID) {
        val row = state.value.profiles.items.firstOrNull { it.id == id }
            ?: state.value.selectedProfile?.takeIf { it.id == id } ?: return
        update { it.copy(createProfileId = id, selectedProfile = row) }
    }
    fun selectScope(id: UUID?) = update { it.copy(createScopeId = id) }
    fun updateProfileDraft(body: PersonalityInputDto) {
        if (!state.value.creatingProfile) update { it.copy(profileDraft = body) }
    }
    fun createProfile(name: String, style: String = "conversational", warmth: String = "warm", detail: String = "balanced") {
        val current = mutableState.value
        if (current.account == null || current.creatingProfile || current.profileUncertain) return
        if (name.isBlank() || name.codePointCount(0, name.length) > 40 || !name.matches(Regex("[\\p{L}\\p{N}_ .-]+")) ||
            style !in listOf("direct", "conversational", "formal") || warmth !in listOf("reserved", "warm") || detail !in listOf("concise", "balanced", "detailed")) {
            update { it.copy(fault = ApiFailure.Validation) }; return
        }
        update { it.copy(creatingProfile = true, fault = null, notice = null) }
        sessionWork { connection, epoch ->
            val result = api.createPersonality(connection, PersonalityInputDto(name, style, warmth, detail))
            if (!current(epoch)) return@sessionWork
            when (result) {
                is ApiResult.Success -> {
                    update { it.copy(creatingProfile = false, createProfileId = result.value.id, selectedProfile = result.value,
                        notice = "The style was created and selected for a new conversation.") }
                    refreshProfiles()
                }
                is ApiResult.Failure -> {
                    failure(result, epoch); if (!current(epoch)) return@sessionWork
                    val unknown = ambiguous(result.reason)
                    update { it.copy(creatingProfile = false, profileUncertain = unknown,
                        notice = if (unknown) "The style creation outcome is unknown. Refresh styles and choose the created style before trying a new creation." else null) }
                    if (unknown) refreshProfiles()
                }
            }
        }
    }
    fun createConversation() {
        val current = mutableState.value
        if (current.account == null || current.creating || current.creationUncertain) return
        val profile = current.createProfileId
        if (profile == null || current.createTitle.isBlank() || current.createTitle.codePointCount(0, current.createTitle.length) > 120) {
            update { it.copy(fault = ApiFailure.Validation) }; return
        }
        val body = ConversationInputDto(profile, current.createTitle, current.createScopeId)
        update { it.copy(creating = true, fault = null, notice = null) }
        sessionWork { connection, epoch ->
            val result = api.createConversation(connection, body)
            if (!current(epoch)) return@sessionWork
            when (result) {
                is ApiResult.Success -> {
                    update { it.copy(creating = false) }; refreshConversations(); refreshScopes(); openConversation(result.value.id)
                }
                is ApiResult.Failure -> {
                    failure(result, epoch); if (!current(epoch)) return@sessionWork
                    val unknown = ambiguous(result.reason)
                    update { it.copy(creating = false, creationUncertain = unknown,
                        notice = if (unknown) "Creation may have succeeded. Refresh conversations and inspect the list before consciously starting another creation." else null) }
                    if (unknown) refreshConversations()
                }
            }
        }
    }
    fun upgradePrompt(quality: Boolean = false, identityUpgrade: Boolean = false) {
        val row = mutableState.value.conversation ?: return
        if (identityUpgrade && (quality || mutableState.value.pending != null ||
                mutableState.value.capabilities?.offersIdentity(row.prompt_version) != true)) return
        if (quality && mutableState.value.capabilities?.quality_prompt_version != "ada-baseline-v5") return
        if (mutableState.value.upgrading) return
        update { it.copy(upgrading = true, fault = null, notice = null) }
        sessionWork { connection, epoch ->
            val result = when {
                identityUpgrade -> api.upgradeIdentityPrompt(connection, row.id)
                quality -> api.upgradeQualityPrompt(connection, row.id)
                else -> api.upgradePrompt(connection, row.id)
            }
            if (!current(epoch)) return@sessionWork
            val checked = if (identityUpgrade && result is ApiResult.Success &&
                (result.value.id != row.id || result.value.prompt_version != "ada-baseline-v6" ||
                    result.value.revision <= row.revision)) ApiResult.Failure(ApiFailure.IncompatibleContract) else result
            value(checked, epoch)
            if (!current(epoch)) return@sessionWork
            if (state.value.conversation?.id != row.id) {
                update { it.copy(upgrading = false) }
                return@sessionWork
            }
            openConversation(row.id); refreshConversations()
            // Refresh resets transient feedback; publish the explicit operation's result afterward.
            update { it.copy(upgrading = false, notice = if (checked is ApiResult.Success) "Prompt updated for future replies. Completed answers and saved style remain unchanged."
                else "Prompt update was not confirmed. Refresh the conversation; an active request or changed history may require waiting.") }
        }
    }

    private fun saveDraft() {
        val s = mutableState.value
        val row = s.conversation ?: return
        if(s.capabilities?.connected_protocol==CONNECTED && (temporaryIntent(s.draft) || calendar.wantsMail(s.draft))){
            drafts.remove(row.id)
            credential?.dataEpoch?.let {epoch -> identity?.let {owner->
                queueComposer(ComposerDraft(owner,epoch,row.id,row.scope_id,"",false,false,""),true)
            }}
            return
        }
        drafts[row.id] = Draft(s.draft, s.useMemory, s.asOf, s.useDocuments)
        val owner = identity ?: return
        val epoch = credential?.dataEpoch ?: return
        if (s.draft.length > 8000 || s.asOf.length > 128 || !validUnicode(s.draft)) {
            update { it.copy(notice = "This draft exceeds secure recovery limits. Shorten it before leaving.") }
            return
        }
        queueComposer(ComposerDraft(owner, epoch, row.id, row.scope_id, s.draft,
            s.useMemory, s.useDocuments, s.asOf))
    }

    private fun queueComposer(draft: ComposerDraft, immediate: Boolean = false) {
        composerSave?.cancel()
        unsavedComposer = draft
        val epoch = generation
        composerSave = launchWork {
            if (!immediate) delay(300)
            try {
                storage.withLock {
                    if (!current(epoch) || unsavedComposer !== draft) return@launchWork
                    store.saveComposerDraft(draft)
                    if (unsavedComposer === draft) unsavedComposer = null
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                if (current(epoch)) update { it.copy(notice = "Draft recovery unavailable. This edit is only in memory.") }
            }
        }
    }
    fun updateDraft(text: String) { update { it.copy(draft = text, fault = null) }; saveDraft() }
    fun updateComposerDraft(text: String) {
        if (voice.captureActive || (voice.state.value.draft != null && state.value.pending != null)) return
        if (voice.state.value.draft != null && text.isEmpty()) { voice.clearDraft(); updateDraft("") } // Nothing left to review.
        else if (voice.state.value.draft != null) voice.edit(text) else updateDraft(text)
    }
    fun requestVoiceRecording(stopOnPause: Boolean = false): Boolean {
        val current = state.value; val row = current.conversation ?: return false
        if (!voice.requestRecording(current.draft, stopOnPause)) return false
        voiceComposerBase = row.id to current.draft
        return true
    }
    fun updateMemory(enabled: Boolean) { if (!enabled) hideCompanion(); update { it.copy(useMemory = enabled && it.capabilities?.memory_in_chat == true,
        useDocuments = it.useDocuments && enabled) }; saveDraft() }
    fun updateDocuments(enabled: Boolean) {
        update { it.copy(useDocuments = enabled && it.useMemory && it.capabilities?.document_retrieval == true &&
            it.capabilities.document_citations && it.conversation?.prompt_version in setOf("ada-baseline-v4", "ada-baseline-v5", "ada-baseline-v6")) }; saveDraft()
    }
    fun updateAsOf(instant: String) { if (instant.isNotBlank()) hideCompanion(); update { it.copy(asOf = instant) }; saveDraft() }
    private fun normalizedTime(value: String): String? {
        if (value.isBlank()) return null
        val parsed = OffsetDateTime.parse(value)
        require(parsed.nano % 1_000_000 == 0)
        val utc = parsed.toInstant()
        require(utc.atOffset(java.time.ZoneOffset.UTC).year in 1..9999)
        return utc.toString()
    }
    fun send() {
        if(state.value.connecting) return
        if (voice.captureActive || voice.state.value.draftLoading) return
        if (voice.state.value.draft != null) {
            voice.composerDraftForSend()?.let { sendInput(it.copy(approved = true), approveVoice = true) }
        } else sendInput()
    }
    fun refreshOffline(){
        val owner=identity ?: return
        val epoch=generation
        launchWork {
            val draft=storage.withLock {
                if(!current(epoch)) return@launchWork
                val row=store.offlineState()?.draft ?: return@launchWork
                if(row.target.identity!=owner || row.target.epoch!=credential?.dataEpoch) return@launchWork
                if(!row.fresh(row.target,System.currentTimeMillis())){
                    store.replaceOffline(row,null)
                    null
                } else row
            }
            if(current(epoch) && identity==owner && foreground)
                update { if(draft==null) it.copy(offlineDraft=null,notice="The offline draft expired and was removed.") else it.copy(offlineDraft=draft) }
        }
    }

    private fun offlineReady(owner:SessionIdentity,row:ConversationDto,draft:OfflineDraft?):Boolean {
        val chat=state.value
        return foreground && !chat.connecting && identity==owner &&
            accessExpiresAt?.let {it<=System.currentTimeMillis()}!=true &&
            chat.destination==ChatDestination.Chat && chat.conversation?.id==row.id &&
            chat.conversation.scope_id==row.scope_id && chat.pending==null && chat.offlineDraft==draft &&
            (draft==null || draft.target.identity==owner && draft.target.epoch==credential?.dataEpoch &&
                draft.target.scope==row.scope_id && draft.target.conversation==row.id)
    }

    fun editOffline(expected:OfflineDraft?,text:String?) {
        val owner=identity ?: return
        val row=state.value.conversation ?: return
        val dataEpoch=credential?.dataEpoch ?: return
        if(!offlineReady(owner,row,expected) || state.value.offlineBusy ||
            (text==null && expected==null) || (text!=null && !offlineTextAllowed(text))) return
        val epoch=generation
        update {it.copy(offlineBusy=true)}
        launchWork {
            try {
                val next=storage.withLock {
                    if(!current(epoch) || !offlineReady(owner,row,expected))return@launchWork
                    val target=store.chooseOffline(owner,dataEpoch,row.id,row.scope_id)
                    val now=System.currentTimeMillis()
                    val next=text?.let{
                        if(expected==null) target.newDraft(it,now)
                        else if(expected.fresh(target,now)) expected.edit(it) else null
                    }
                    if(!current(epoch))return@launchWork
                    store.replaceOffline(expected,next)
                    next
                }
                if(current(epoch))update {it.copy(offlineDraft=next,notice=when {
                    text==null->"Deleted the local draft."
                    next==null->"Draft expired. Nothing sent."
                    else->"Saved on this device for up to 24 hours. Reopen this chat and choose Send."
                })}
            } finally { if(current(epoch))update {it.copy(offlineBusy=false)} }
        }
    }

    fun sendOffline(draft:OfflineDraft) {
        val owner=identity ?: return
        val row=state.value.conversation ?: return
        val c=credential ?: return
        val epoch=generation
        fun ready()=current(epoch) && offlineReady(owner,row,draft) && draft.fresh(draft.target,System.currentTimeMillis())
        if(!ready() || state.value.offlineBusy) return
        update {it.copy(offlineBusy=true,notice="Checking the original ID and account…")}
        launchWork {
            try {
                val user=value(api.me(c),epoch) ?: return@launchWork
                if(user.id!=owner.owner || user.data_epoch!=draft.target.epoch){expire();return@launchWork}
                if(!ready()) return@launchWork
                val target=value(api.conversation(c,row.id),epoch) ?: return@launchWork
                if(target.id!=row.id || target.scope_id!=row.scope_id || !ready()) return@launchWork
                val status=api.request(c,draft.request)
                if(!ready()) return@launchWork
                val choice=dispatchChoice(draft,status)
                if(choice==DispatchChoice.Block){
                    if(status is ApiResult.Failure) failure(status,epoch)
                    if(current(epoch)) update {it.copy(notice="Could not verify the saved question. Nothing sent.")}
                    return@launchWork
                }
                val pending=draft.pending()
                storage.withLock {
                    if(!ready()) return@launchWork
                    store.promoteOffline(draft,System.currentTimeMillis())
                }
                if(!current(epoch)) return@launchWork
                val send=ready()
                update {it.copy(offlineDraft=null,pending=PendingState(pending,PendingPhase.Unknown),
                    submittedMessages=it.submittedMessages+(draft.request to pending),notice=null)}
                if(status is ApiResult.Success)consume(status.value,pending,epoch)
                else if(send)submit(pending,epoch)
                else reconcile()
            } finally { if(current(epoch))update {it.copy(offlineBusy=false)} }
        }
    }

    private val wakeDevice = UUID.randomUUID()
    internal fun wakeOwnerMatches(grant: WakeAuthority.Grant): Boolean {
        val chat=state.value
        return foreground && !chat.connecting && chat.destination==ChatDestination.Chat &&
            identity==grant.identity && credential?.dataEpoch==grant.dataEpoch &&
            chat.conversation?.id==grant.conversation && chat.conversation.scope_id==grant.scope &&
            chat.capabilities?.hasStreaming()==true &&
            WakeAuthority.current()?.leaseId==grant.leaseId
    }

    fun wakeSessionMatches(grant: WakeAuthority.Grant) =
        wakeOwnerMatches(grant) && state.value.capabilities?.hands_free_voice == HANDS_FREE

    suspend fun holdWake(grant:WakeAuthority.Grant):WakeLease? {
        val c=credential ?: return null
        val epoch=generation
        if(!wakeSessionMatches(grant)) return null
        val owner=value(api.me(c),epoch) ?: return null
        if(owner.id!=grant.identity.owner || owner.data_epoch!=grant.dataEpoch){expire();return null}
        if(!wakeSessionMatches(grant)) return null
        val lease=WakeLease(UUID.randomUUID(),wakeDevice,grant.dataEpoch)
        val held=value(api.reserveWake(c,grant.scope,lease),epoch) ?: return null
        return lease.takeIf { held.valid(lease) && wakeSessionMatches(grant) }
    }

    fun submitWake(grant:WakeAuthority.Grant,turn:SpokenTurn,visible:()->Boolean) {
        val body=ChatInputDto(turn.request_id,turn.content,use_memory=false)
        fun ready()=wakeSessionMatches(grant) && visible() && !voice.captureActive &&
            voice.state.value.draft==null && state.value.draft.isEmpty()
        if(!ready() || state.value.pending!=null || turn.device_id!=wakeDevice ||
            turn.scope_id!=grant.scope || turn.data_epoch!=grant.dataEpoch || !turn.valid(body)) return
        if(state.value.capabilities?.connected_protocol==CONNECTED && (temporaryIntent(turn.content) || calendar.wantsMail(turn.content))){
            update{it.copy(notice=TEMPORARY_NOTICE)}
            return
        }
        val message=PendingMessage(grant.identity,grant.conversation,body,spoken=turn)
        val epoch=generation
        hideCompanion()
        update { it.copy(pending=PendingState(message,PendingPhase.Journaling),notice=null,fault=null) }
        launchWork {
            try {
                storage.withLock {
                    if(!current(epoch)) return@launchWork
                    store.savePending(message)
                }
            } catch(_:Exception) {
                if(current(epoch)) update { it.copy(pending=null,notice="Could not secure the spoken request. Nothing sent.") }
                return@launchWork
            }
            if(!pendingCurrent(message, epoch)) return@launchWork
            if(!ready()){
                update { it.copy(pending=PendingState(message,PendingPhase.Missing),notice="Listening ended before submission. Discard the spoken draft.") }
                return@launchWork
            }
            update { it.copy(submittedMessages=it.submittedMessages+(body.request_id to message)) }
            submit(message,epoch)
        }
    }

    fun endorseSpoken(event:EventDto) {
        val row=state.value.conversation ?: return
        fun ready()=foreground && state.value.destination==ChatDestination.Chat &&
            state.value.conversation?.id==row.id && event in state.value.events.items &&
            event.trust_class==UNREVIEWED && event.role=="user" && event.request_status=="completed" &&
            state.value.capabilities?.hands_free_voice==HANDS_FREE
        if(!ready()) return
        sessionWork { c,epoch ->
            val req=SpokenEndorsement(UUID.randomUUID(),event.source_version_id,c.dataEpoch ?: return@sessionWork,voiceHash(event.content))
            if(!ready()) return@sessionWork
            val saved=value(api.endorseSpeech(c,row.scope_id,req),epoch) ?: return@sessionWork
            if(!ready()) return@sessionWork
            if(saved.id!=req.operation_id || saved.scope_id!=row.scope_id || saved.trust_class!="user_explicit" ||
                saved.content_hash!=req.expected_hash || saved.content!=event.content)
                update { it.copy(fault=ApiFailure.IncompatibleContract) }
            else update { it.copy(notice="Reviewed copy saved as a separate note. The spoken source is unchanged.") }
        }
    }

    /**
     * Answers a calendar or mail question in the open chat without saving or sending it as a message.
     * Returns whether it was taken. Reading only: changes keep their own page and tap.
     */
    fun askCalendar(question:String,spoken:Boolean):Boolean {
        val current=state.value
        val row=current.conversation ?: return false
        if(!foreground || current.destination!=ChatDestination.Chat || current.pending!=null ||
            current.capabilities?.connected_protocol!=CONNECTED) return false
        val after=current.submittedMessages.values.lastOrNull{it.conversationId==row.id}?.body?.request_id ?: current.events.items.lastOrNull()?.request_id
        if(!calendar.ask(row.scope_id,question,spoken,after=after))return false
        reminders.done()
        return true
    }
    /** Prepares a reminder for review in the open chat. Returns whether the words were taken. */
    fun askReminder(message:String):Boolean {
        val current=state.value
        val row=current.conversation ?: return false
        if(!foreground || current.destination!=ChatDestination.Chat || current.pending!=null || !reminders.ask(row.scope_id,message)) return false
        calendar.settle()
        return true
    }
    /** The owner meant an ordinary message, so the same words go through the usual send. */
    fun sendReminderAsMessage(message:String) {
        val current=state.value
        if(current.connecting || current.pending!=null || current.draft.isNotBlank() || voice.captureActive ||
            voice.state.value.draft!=null || voice.state.value.draftLoading) return
        reminders.clear()
        updateDraft(message)
        sendInput(reminder=false)
    }
    /** The owner's tap: these words were not a calendar question, so they go to ADA like any other message. */
    fun sendCalendarAsMessage(message:String) {
        val current=state.value
        if(current.connecting || current.pending!=null || current.draft.isNotBlank() || voice.captureActive ||
            voice.state.value.draft!=null || voice.state.value.draftLoading) return
        updateDraft(message)
        sendInput(reminder=false,connected=false)
    }
    /** A reply to words that were spoken into the message box, to be read aloud once it is complete. */
    var readNext:UUID?=null
        private set
    fun readTaken(request:UUID) { if(readNext==request) readNext=null }

    fun sendReviewedVoice() { if(!state.value.connecting) voice.approvedDraft()?.let { sendInput(it) } }
    private fun sendInput(voiceDraft: VoiceDraft? = null, approveVoice: Boolean = false, reminder: Boolean = true, connected: Boolean = true) {
        val current = mutableState.value
        val verified = identity ?: return
        val row = current.conversation ?: return
        if (current.pending != null || current.capabilities?.chat != true) return
        if (voiceDraft != null && (current.capabilities?.hasVoiceInput() != true || voiceDraft.identity != verified || voiceDraft.conversationId != row.id || voiceDraft.scopeId != row.scope_id)) return
        val content = if(voiceDraft != null) voiceDraft.contextText() ?: return else current.draft
        // Before the calendar check: "remind me about my meeting" asks for a reminder, not for events.
        if(reminder && askReminder(content)){
            if(voiceDraft!=null) voice.discard()
            else { update{it.copy(notice=null,draft="")}; saveDraft() }
            return
        }
        if(connected && current.capabilities?.connected_protocol==CONNECTED && (temporaryIntent(content) || calendar.wantsMail(content) || calendar.follows(content) ||
            voiceDraft!=null && (temporaryIntent(voiceDraft.transcript.original_text) || temporaryIntent(voiceDraft.reviewedText)))){
            val asked=askCalendar(content,spoken=voiceDraft!=null)
            // The first wording may have mentioned the calendar when the checked one no longer does.
            if(voiceDraft!=null && asked) voice.clearDraft()
            update{it.copy(notice=if(asked)null else TEMPORARY_NOTICE,draft="")}
            saveDraft()
            return
        }
        if ((current.useMemory && current.capabilities?.memory_in_chat != true) ||
            (current.useDocuments && (!current.useMemory || current.capabilities?.document_retrieval != true || !current.capabilities.document_citations || row.prompt_version !in setOf("ada-baseline-v4", "ada-baseline-v5", "ada-baseline-v6"))) ||
            (current.asOf.isNotBlank() && current.capabilities?.historical_memory_queries != true)) { invalidDraft(); return }
        val at = try { normalizedTime(current.asOf) } catch (_: DateTimeParseException) { invalidDraft(); return }
            catch (_: IllegalArgumentException) { invalidDraft(); return }
        if (content.isBlank() || content.codePointCount(0, content.length) > 4000 || content.contains('\u0000') ||
            !validUnicode(content)) { invalidDraft(); return }
        val longVoice = voiceDraft?.transcript?.isLong() == true
        if (longVoice && current.capabilities?.hasLongVoice() != true) return
        val message = PendingMessage(verified,row.id,ChatInputDto(UUID.randomUUID(),content,at,current.useMemory,current.useDocuments),voiceDraft?.transcript,voiceDraft?.scopeId,
            if(longVoice) voiceDraft?.reviewedText else null,if(longVoice && voiceDraft!!.reviewedText.codePointCount(0,voiceDraft.reviewedText.length)>4000) voiceDraft.contextStart ?: return else 0,
            if(longVoice) credential?.dataEpoch ?: return else null,voiceDraft?.conversationStyle ?: "listen")
        calendar.settle()
        reminders.done()
        // Reserve synchronously before starting a coroutine so a second tap cannot race persistence.
        update { it.copy(pending = PendingState(message, PendingPhase.Journaling), fault = null, notice = null) }
        readNext = if(voiceDraft != null) message.body.request_id else null
        val epoch = generation
        launchWork {
            try {
                storage.withLock {
                    if (!pendingCurrent(message, epoch)) return@launchWork
                    // Composer Send explicitly approves the displayed wording. Preserve
                    // the existing encrypted approval -> exact pending journal -> HTTP order.
                    if (approveVoice) store.saveVoiceDraft(requireNotNull(voiceDraft))
                    if (!pendingCurrent(message, epoch)) return@launchWork
                    store.savePending(message)
                    if (message.voiceTranscript == null && unsavedComposer?.conversation == row.id &&
                        unsavedComposer?.text == current.draft) {
                        composerSave?.cancel()
                        unsavedComposer = null
                    }
                }
            } catch (_: Exception) {
                if (current(epoch)) update { it.copy(pending = null, notice = "The request was not sent because secure recovery storage could not be saved.") }
                return@launchWork
            }
            if (!pendingCurrent(message, epoch)) return@launchWork
            voiceDraft?.let { voice.sent(it.transcript.transcript_id) }
            if (approveVoice && voiceComposerBase == (row.id to current.draft) && drafts[row.id]?.text == current.draft) {
                drafts[row.id] = Draft("", current.useMemory, current.asOf, current.useDocuments)
                if (mutableState.value.conversation?.id == row.id && mutableState.value.draft == current.draft) update { it.copy(draft = "") }
                voiceComposerBase = null
            }
            if (voiceDraft == null && drafts[row.id] == Draft(current.draft, current.useMemory, current.asOf, current.useDocuments)) {
                drafts[row.id] = Draft("", current.useMemory, current.asOf, current.useDocuments)
                if (mutableState.value.conversation?.id == row.id && mutableState.value.draft == content) update { it.copy(draft = "") }
            }
            update { it.copy(submittedMessages = it.submittedMessages + (message.body.request_id to message)) }
            hideCompanion()
            curiosityTurns += message.body.request_id
            submit(message, epoch)
        }
    }
    private fun invalidDraft() = update { it.copy(fault = ApiFailure.Validation, notice = "Use 1–4000 Unicode characters and a timezone-aware instant with millisecond precision.") }
    private fun validUnicode(text: String): Boolean {
        var index = 0
        while (index < text.length) {
            val character = text[index++]
            if (character.isLowSurrogate()) return false
            if (character.isHighSurrogate() && (index >= text.length || !text[index++].isLowSurrogate())) return false
        }
        return true
    }
    // A remote deletion can retire just this request without changing the signed-in session.
    private fun pendingCurrent(message: PendingMessage, epoch: Long): Boolean =
        current(epoch) && identity == message.identity &&
            state.value.pending?.message?.body?.request_id == message.body.request_id

    private suspend fun submit(message: PendingMessage, epoch: Long) {
        val connection = credential ?: return
        if (!pendingCurrent(message, epoch)) return
        update { it.copy(pending = PendingState(message, PendingPhase.Submitting), fault = null) }
        if (message.spoken!=null && (state.value.capabilities?.hands_free_voice!=HANDS_FREE ||
            state.value.capabilities?.hasStreaming()!=true || !message.spoken.valid(message.body) ||
            message.spoken.data_epoch!=connection.dataEpoch || state.value.conversation?.scope_id!=message.spoken.scope_id)) {
            update { it.copy(pending=PendingState(message,PendingPhase.Missing),fault=ApiFailure.IncompatibleContract) }
            return
        }
        if ((message.voiceTranscript?.isLong() == true && state.value.capabilities?.hasLongVoice() != true) || (message.voiceTranscript != null && state.value.capabilities?.hasVoiceInput() != true)) {
            update { it.copy(pending = PendingState(message, PendingPhase.Blocked), fault = ApiFailure.IncompatibleContract, notice = "This server does not support reviewed voice input. Keep the original request for recovery.") }; return
        }
        if (state.value.capabilities?.hasStreaming() == true) {
            val submission = if (message.spoken!=null) api.unreviewed(connection,message.conversationId,message.spoken) else if (message.voiceTranscript?.isLong() == true) api.submitLongVoice(connection,message.conversationId,longVoiceRequest(message)) else if (message.voiceTranscript != null) api.submitVoice(connection, message.conversationId, ReviewedVoiceInputDto.from(message)) else api.submitStream(connection, message.conversationId, message.body)
            if (!pendingCurrent(message, epoch)) return
            when (val streamed = submission) {
                is ApiResult.Success -> {
                    try { streamed.value.validate(message.body.request_id, message.conversationId) }
                    catch (_: Exception) { update { it.copy(pending = PendingState(message, PendingPhase.Unknown), fault = ApiFailure.IncompatibleContract) }; return }
                    update { it.copy(stream = streamed.value, stopping = streamed.value.stream_state == "cancel_requested") }
                    consume(streamed.value.result, message, epoch, false)
                    connectStream()
                }
                is ApiResult.Failure -> {
                    if (!current(epoch)) return
                    failure(streamed, epoch); if (!current(epoch)) return
                    if (streamed.reason == ApiFailure.TooLarge || streamed.reason == ApiFailure.Validation) {
                        storage.withLock { if (current(epoch)) store.removePending(message.identity, message.body.request_id) }
                        if (!pendingCurrent(message, epoch)) return
                        if (message.voiceTranscript != null) voice.rejected(message)
                        val notice = when (streamed.code) {
                            "stream_history_limit" -> "The server reported a retry limit. Check the original request before starting a new one. An older server may need an update."
                            "voice_history_limit", "long_voice_history_limit" -> "This older server limits voice history. Keep your draft for review and update the server."
                            else -> "The input was rejected. Edit and approve the review draft before submitting a new request."
                        }
                        update {
                            it.copy(pending = null, stream = null, stopping = false,
                                draft = if (message.spoken==null && message.voiceTranscript == null) message.body.content else it.draft,
                                notice = notice)
                        }
                    } else {
                        val phase = if (streamed.reason == ApiFailure.Conflict) PendingPhase.Conflict else PendingPhase.Unknown
                        update { it.copy(pending = PendingState(message, phase, failure = streamed.reason, code = streamed.code), notice = "Check the original request before retrying. A lost stream submission has an unknown outcome.") }
                        val wait = (streamed.reason as? ApiFailure.Busy)?.retryAfterSeconds
                        if (wait != null) retryNotBefore = deadline(wait)
                        if (streamed.code != "idempotency_key_reused") reconcile()
                    }
                }
            }
            return
        }
        val result = api.send(connection, message.conversationId, message.body)
        if (!pendingCurrent(message, epoch)) return
        when (result) {
            is ApiResult.Success -> consume(result.value, message, epoch)
            is ApiResult.Failure -> {
                if (!current(epoch)) return
                failure(result, epoch); if (!current(epoch)) return
                if (result.reason == ApiFailure.TooLarge || result.reason == ApiFailure.Validation) {
                    storage.withLock { if (current(epoch)) store.removePending(message.identity, message.body.request_id) }
                    if (!pendingCurrent(message, epoch)) return
                    if (mutableState.value.conversation?.id == message.conversationId && mutableState.value.draft.isEmpty()) {
                        update { it.copy(draft = message.body.content) }; saveDraft()
                    }
                    update { it.copy(pending = null, submittedMessages = it.submittedMessages - message.body.request_id,
                        notice = "The input was rejected. Edit the draft before submitting a new request.") }
                } else {
                    val phase = if (result.reason == ApiFailure.Conflict) PendingPhase.Conflict else PendingPhase.Unknown
                    update { it.copy(pending = PendingState(message, phase, failure = result.reason, code = result.code),
                        notice = if (phase == PendingPhase.Conflict) "The saved request or conversation changed. Refresh history and check the original request before retrying." else "The request outcome is unknown. Checking its original ID does not submit a second message.") }
                    if (result.reason == ApiFailure.Conflict && mutableState.value.conversation?.id == message.conversationId) refreshEvents()
                    val wait = (result.reason as? ApiFailure.Busy)?.retryAfterSeconds
                    if (wait != null) retryNotBefore = deadline(wait)
                    // This server ID represents different bytes/options. Its status
                    // cannot be presented as the answer to this local reservation.
                    if (result.code != "idempotency_key_reused") reconcile()
                }
            }
        }
    }
    private fun deadline(seconds: Long): Long {
        val now = System.currentTimeMillis()
        return if (seconds > (Long.MAX_VALUE - now) / 1000) Long.MAX_VALUE else now + seconds.coerceAtLeast(0) * 1000
    }
    private suspend fun consume(response: RequestDto, message: PendingMessage, epoch: Long, startReconcile: Boolean = true) {
        if (!pendingCurrent(message, epoch)) return
        if(response.input_trust!=(if(message.spoken==null) "user_explicit" else UNREVIEWED)){
            update { it.copy(stream=null,pending=PendingState(message,PendingPhase.Conflict),fault=ApiFailure.IncompatibleContract) }
            return
        }
        val conflictCode = mutableState.value.pending?.code
        if (response.request_id != message.body.request_id || response.conversation_id != message.conversationId) {
            update { it.copy(pending = PendingState(message, PendingPhase.Unknown, failure = ApiFailure.IncompatibleContract), fault = ApiFailure.IncompatibleContract) }
            reconcile(); return
        }
        when (response.observedState) {
            ObservedRequestState.Completed -> {
                if (response.response == null) {
                    update { it.copy(pending = PendingState(message, PendingPhase.Unknown, failure = ApiFailure.IncompatibleContract)) }
                    reconcile(); return
                }
                // Remove only this identity/UUID, after the completed response can be reconciled.
                update { it.copy(sources = it.sources + (response.request_id to response), pending = PendingState(message, PendingPhase.Blocked, response)) }
                try { storage.withLock { if (current(epoch)) store.removePending(message.identity, message.body.request_id) } }
                catch (_: Exception) {
                    if (current(epoch)) update { it.copy(notice = "The answer was received, but recovery storage could not be cleared. Check the same request again before sending another message.") }
                    return
                }
                if (!pendingCurrent(message, epoch)) return
                update { it.copy(pending = null, stream = null, streamConnected = false, stopping = false, fault = null, notice = null) }
                if (message.voiceTranscript != null) voice.refreshHistory()
                if (message.voiceTranscript != null && voice.state.value.conversationPlayback) voice.play(response.request_id)
                if (mutableState.value.conversation?.id == message.conversationId) refreshEvents()
                refreshConversations()
                if (curiosityTurns.remove(response.request_id) && message.voiceTranscript?.isLong()!=true) {
                    mutableState.value.conversation?.takeIf { it.id == message.conversationId }?.let {
                        if(message.voiceTranscript==null && message.spoken==null && state.value.capabilities?.study_protocol==STUDY &&
                            studyBreak(message.body.content)) offerStudy(it,response.request_id)
                        else optionalClosingLine(it, response.request_id, message.voiceTranscript == null)
                    }
                }
            }
            ObservedRequestState.Failed -> update { it.copy(pending = PendingState(message,
                if (conflictCode == "retry_history_changed") PendingPhase.Conflict else PendingPhase.Failed, response, code = conflictCode),
                notice = if (conflictCode == "retry_history_changed") "The conversation changed, so this failed request cannot be retried with its old context. Refresh history and consciously start a new message."
                    else if (response.error_code == "request_cancelled") "Generation stopped. Any partial text is incomplete. Retry uses the original snapshot and request ID."
                    else "Generation failed. Retry uses the original message, request ID and options.", stopping = false) }
            ObservedRequestState.Running -> update { it.copy(pending = PendingState(message, PendingPhase.Running, response, code = conflictCode), notice = "ADA is generating. Leaving this screen stops no server work.") }
            ObservedRequestState.Unknown -> update { it.copy(pending = PendingState(message, PendingPhase.Unknown, response, code = conflictCode), notice = "The server reported an unfamiliar request state. Keep the original ID and check again.") }
        }
        if (startReconcile && response.observedState in listOf(ObservedRequestState.Running, ObservedRequestState.Unknown)) reconcile()
    }
    fun reconcile() {
        if (state.value.pending?.code == "idempotency_key_reused") return
        if (state.value.capabilities?.hasStreaming() == true) { connectStream(); return }
        legacyReconcile()
    }
    private fun connectStream() {
        if (streamJob?.isActive == true || state.value.capabilities?.hasStreaming() != true) return
        if (state.value.pending?.code == "idempotency_key_reused") return
        val message = state.value.pending?.message ?: return
        val connection = credential ?: return
        val epoch = generation
        // A restore can read terminal state while another screen is visible, but never attaches a background observer.
        streamJob = launchWork {
            for (attempt in 0..3) {
                val pause = maxOf(if (attempt > 0) 1000L shl (attempt - 1) else 0L, (retryNotBefore - System.currentTimeMillis()).coerceAtLeast(0))
                if (pause > 60_000) { update { it.copy(notice = "Wait before checking the original stream again.") }; return@launchWork }
                if (pause > 0) delay(pause)
                if (!pendingCurrent(message, epoch)) return@launchWork
                val checked = api.streamStatus(connection, message.body.request_id)
                if (!pendingCurrent(message, epoch)) return@launchWork
                val snapshot = when (checked) {
                    is ApiResult.Success -> checked.value
                    is ApiResult.Failure -> {
                        failure(checked, epoch); if (!current(epoch)) return@launchWork
                        (checked.reason as? ApiFailure.Busy)?.retryAfterSeconds?.let { retryNotBefore = deadline(it) }
                        if (checked.reason == ApiFailure.NotFound) { legacyReconcile(); return@launchWork }
                        update { it.copy(streamConnected = false, notice = "Stream connection lost. Checking keeps the original request; it does not resubmit.") }
                        if (checked.reason !in setOf(ApiFailure.Timeout, ApiFailure.Unreachable)) return@launchWork
                        continue
                    }
                }
                snapshot.validate(message.body.request_id, message.conversationId)
                update { it.copy(stream = snapshot, stopping = snapshot.stream_state == "cancel_requested") }
                consume(snapshot.result, message, epoch, false)
                if (snapshot.result.status != "running") return@launchWork
                if (!snapshot.available) { legacyReconcile(); return@launchWork }
                if (!foreground || state.value.destination != ChatDestination.Chat || state.value.conversation?.id != message.conversationId) return@launchWork
                val accumulator = StreamAccumulator(snapshot)
                update { it.copy(streamConnected = true, notice = "Receiving a provisional reply. Source cards are confirmed only when it completes.") }
                var reconnect = false
                try {
                    api.streamEvents(connection, message.body.request_id, snapshot.attempt, snapshot.sequence).collect { event ->
                        if (!pendingCurrent(message, epoch)) return@collect
                        when(event) {
                            is ApiResult.Success -> {
                                accumulator.accept(event.value)
                                update { it.copy(stream = snapshot.copy(sequence = accumulator.sequence, provisional = accumulator.text, stream_state = accumulator.state), stopping = accumulator.state == "cancel_requested") }
                            }
                            is ApiResult.Failure -> {
                                failure(event, epoch)
                                (event.reason as? ApiFailure.Busy)?.retryAfterSeconds?.let { retryNotBefore = deadline(it) }
                                if (event.reason == ApiFailure.Unauthorized || event.reason == ApiFailure.Forbidden) throw CancellationException()
                                reconnect = true
                            }
                        }
                    }
                } catch (_: StreamGap) { reconnect = true }
                finally { if (pendingCurrent(message, epoch)) update { it.copy(streamConnected = false) } }
                // Terminal publication is authoritative; no partial event constructs a RequestDto or citations.
                if (pendingCurrent(message, epoch) && accumulator.state !in setOf("running", "cancel_requested")) {
                    val terminal = api.streamStatus(connection, message.body.request_id)
                    if (!pendingCurrent(message, epoch)) return@launchWork
                    when(terminal) {
                        is ApiResult.Success -> { terminal.value.validate(message.body.request_id, message.conversationId); update { it.copy(stream = terminal.value, stopping = false) }; consume(terminal.value.result, message, epoch, false) }
                        is ApiResult.Failure -> { failure(terminal, epoch); reconnect = true }
                    }
                    if (!reconnect) return@launchWork
                }
            }
            if (current(epoch) && state.value.pending != null) update { it.copy(streamConnected = false, notice = "Reconnect paused. Check the saved request to resume; no new message was sent.") }
        }
    }
    fun stopGeneration() {
        val stream = state.value.stream ?: return
        val message = state.value.pending?.message ?: return
        val connection = credential ?: return
        if (state.value.capabilities?.hasStreaming() != true || !stream.available || stream.request_id != message.body.request_id || stream.stream_state != "running" || state.value.stopping || identity != message.identity) return
        val epoch = generation
        update { it.copy(stopping = true, notice = "Requesting Stop. Capacity remains occupied until the provider stops.") }
        launchWork {
            val receipt = api.cancelGeneration(connection, stream.request_id, stream.attempt)
            if (!pendingCurrent(message, epoch)) return@launchWork
            when(receipt) {
                is ApiResult.Success -> {
                    if (!current(epoch) || identity != message.identity) return@launchWork
                    require(receipt.value.request_id == stream.request_id && receipt.value.attempt == stream.attempt && receipt.value.outcome in setOf("requested", "already_terminal"))
                    update { it.copy(notice = if (receipt.value.outcome == "requested") "Stop requested; waiting for provider shutdown." else "The request already ended. Checking its original result.") }
                    reconcile()
                }
                is ApiResult.Failure -> { failure(receipt, epoch); if (current(epoch)) update { it.copy(stopping = false, notice = "Stop delivery is unknown. Check the original request; repeating Stop targets only this attempt.") }; reconcile() }
            }
        }
    }
    private fun legacyReconcile() {
        if (pollJob?.isActive == true) return
        if (mutableState.value.pending?.code == "idempotency_key_reused") return
        val message = mutableState.value.pending?.message ?: return
        val connection = credential ?: return
        val epoch = generation
        pollJob = launchWork {
            val start = System.currentTimeMillis()
            val budget = 60_000L
            for (pause in pollDelaysMs) {
                val required = maxOf(pause, (retryNotBefore - System.currentTimeMillis()).coerceAtLeast(0))
                if (required > budget || System.currentTimeMillis() - start + required > budget) {
                    update { it.copy(notice = "ADA requested a longer wait. Check the original request after the retry interval; it was not submitted again.") }; break
                }
                if (required > 0) delay(required)
                if (!pendingCurrent(message, epoch)) return@launchWork
                val result = api.request(connection, message.body.request_id)
                if (!pendingCurrent(message, epoch)) return@launchWork
                when (result) {
                    is ApiResult.Success -> {
                        consume(result.value, message, epoch, false)
                        if (!current(epoch) || mutableState.value.pending == null || mutableState.value.pending?.phase in listOf(PendingPhase.Failed, PendingPhase.Conflict, PendingPhase.Blocked)) return@launchWork
                    }
                    is ApiResult.Failure -> {
                        failure(result, epoch); if (!current(epoch)) return@launchWork
                        if (result.code=="private_content_deleted") {
                            return@launchWork
                        }
                        if (result.reason == ApiFailure.NotFound) {
                            update { it.copy(pending = PendingState(message, PendingPhase.Missing, failure = result.reason), notice = if(message.spoken!=null) "No spoken request found. Discard it and start again." else "No request with this ID is available to the verified account. You may explicitly submit the saved message with its same ID.") }; return@launchWork
                        }
                        if (result.reason == ApiFailure.Forbidden) {
                            update { it.copy(pending = PendingState(message, PendingPhase.Blocked, failure = result.reason), events = ChatPage(), sources = emptyMap(), trace = null) }; return@launchWork
                        }
                        val wait = (result.reason as? ApiFailure.Busy)?.retryAfterSeconds
                        if (wait != null) retryNotBefore = deadline(wait)
                        update { it.copy(pending = PendingState(message, PendingPhase.Unknown, failure = result.reason)) }
                    }
                }
            }
        }
    }
    fun retry() = explicitSubmit(PendingPhase.Failed)
    fun resubmitSamePayload() = explicitSubmit(PendingPhase.Missing)
    /** Explicitly leave a known failed/rejected/absent local reservation; never cancel server work. */
    fun discardPending() {
        val pending = mutableState.value.pending ?: return
        if (pending.phase !in listOf(PendingPhase.Failed, PendingPhase.Missing, PendingPhase.Conflict)) return
        pollJob?.cancel(); pollJob = null
        val epoch = generation
        update { it.copy(pending = pending.copy(phase = PendingPhase.Blocked)) }
        launchWork {
            try { storage.withLock { if (current(epoch)) store.removePending(pending.message.identity, pending.message.body.request_id) } }
            catch (_: Exception) {
                if (current(epoch)) update { it.copy(pending = pending, notice = "Secure recovery state could not be cleared. Check the saved request before continuing.") }
                return@launchWork
            }
            if (!current(epoch)) return@launchWork
            update { it.copy(pending = null, stream = null, streamConnected = false, stopping = false, submittedMessages = it.submittedMessages - pending.message.body.request_id,
                draft = if (pending.message.spoken==null && it.conversation?.id == pending.message.conversationId && it.draft.isEmpty()) pending.message.body.content else it.draft,
                notice = "The previous request was not canceled or rewritten. Edit the draft and Send to consciously create a new request ID.") }
            saveDraft()
        }
    }
    private fun explicitSubmit(required: PendingPhase) {
        val pending = mutableState.value.pending ?: return
        if (pending.message.spoken!=null || pending.phase != required || identity != pending.message.identity) return
        if (System.currentTimeMillis() < retryNotBefore) { update { it.copy(notice = "Wait for the server's retry interval before trying again.") }; return }
        pollJob?.cancel(); pollJob = null
        update { it.copy(pending = pending.copy(phase = PendingPhase.Submitting), fault = null) }
        val epoch = generation
        val connection = credential ?: return
        launchWork {
            val profile = api.me(connection)
            if (!pendingCurrent(pending.message, epoch)) return@launchWork
            val owner = value(profile, epoch) ?: run {
                if (current(epoch)) update { it.copy(pending = pending.copy(phase = PendingPhase.Blocked), notice = "Reconnection could not be verified. The saved request was not submitted again.") }
                return@launchWork
            }
            if (owner.id != pending.message.identity.owner) { expire(); return@launchWork }
            try { storage.withLock { if (!pendingCurrent(pending.message, epoch)) return@launchWork; store.savePending(pending.message) } }
            catch (_: Exception) {
                if (current(epoch)) update { it.copy(pending = pending.copy(phase = PendingPhase.Blocked), notice = "Secure recovery storage could not be verified. The saved request was not submitted again.") }
                return@launchWork
            }
            submit(pending.message, epoch)
        }
    }
    fun openSources(requestId: UUID, label: String? = null) {
        val version = ++sourceSelection
        update { it.copy(destination = ChatDestination.Sources, sourceRequestId = requestId, sourceLabel = label,
            sourceLoading = !it.sources.containsKey(requestId), trace = null, traceMissing = false, fault = null) }
        if (mutableState.value.sources.containsKey(requestId)) return
        sessionWork { connection, epoch ->
            val result = api.request(connection, requestId)
            if (!current(epoch) || version != sourceSelection) return@sessionWork
            val row = value(result, epoch)
            if (!current(epoch)) return@sessionWork
            update { it.copy(sourceLoading = false, sources = if (row != null && row.request_id == requestId) it.sources + (requestId to row) else it.sources,
                fault = if (row != null && row.request_id != requestId) ApiFailure.IncompatibleContract else it.fault) }
        }
    }
    fun loadTrace() {
        val id = mutableState.value.sourceRequestId ?: return
        if (mutableState.value.traceLoading) return
        val version = sourceSelection
        update { it.copy(destination = ChatDestination.Retrieval, traceLoading = true, traceMissing = false, fault = null) }
        sessionWork { connection, epoch ->
            val result = api.trace(connection, id)
            if (!current(epoch) || version != sourceSelection) return@sessionWork
            val row = value(result, epoch)
            if (!current(epoch)) return@sessionWork
            update { it.copy(traceLoading = false, trace = row?.takeIf { trace -> trace.request_id == id },
                traceMissing = result is ApiResult.Failure && result.reason == ApiFailure.NotFound,
                fault = if (row != null && row.request_id != id) ApiFailure.IncompatibleContract else it.fault) }
        }
    }
    private fun ambiguous(reason: ApiFailure) = reason == ApiFailure.Timeout || reason == ApiFailure.Unreachable || reason == ApiFailure.IncompatibleContract || reason is ApiFailure.Http || reason == ApiFailure.Provider
    companion object { private const val PAGE_SIZE = 50 }
}
