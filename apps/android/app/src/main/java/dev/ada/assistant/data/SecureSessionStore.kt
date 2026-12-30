@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)

package dev.ada.assistant.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.system.Os
import android.system.OsConstants
import android.util.AtomicFile
import dev.ada.assistant.BuildConfig
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.security.KeyStore
import java.security.MessageDigest
import java.time.OffsetDateTime
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** Construct this identity from the normalized connection and authenticated /me response. */
@Serializable
data class SessionIdentity(val server: String, val owner: UUID) {
    init {
        val parsed = ConnectionCredential.parse(server, "identity-validation", true)
        require(parsed != null && parsed.server.toString() == server && server.length <= 2048) {
            "Invalid session identity"
        }
    }
}

@Serializable
class StoredCredential(val identity: SessionIdentity, val token: String, val dataEpoch: Long = 0, val passwordSession: Boolean = false,
    val refreshPending:Boolean=false, val loginSessionId:UUID?=null) {
    init {
        require(ConnectionCredential.parse(identity.server, token, true) != null) { "Invalid stored credential" }
        require(dataEpoch >= 0)
        require(passwordSession || (!refreshPending && loginSessionId==null))
    }
    override fun toString() = "StoredCredential(redacted)"
}

/** In password mode token contains ONLY rotating refresh material; access stays in memory. */

/** Immutable exact reservation; changing an option/content requires a consciously new request. */
@Serializable
data class PendingMessage(val identity: SessionIdentity, val conversationId: UUID, val body: ChatInputDto,
    val voiceTranscript: TranscriptInputDto? = null, val voiceScopeId: UUID? = null,
    val longReviewedText: String? = null, val longContextStart: Int = 0, val longDataEpoch: Long? = null, val longConversationStyle: String = "listen", val spoken:SpokenTurn?=null) {
    override fun toString() = "PendingMessage(redacted)"
}

/** At most one unsent editor buffer. Never a pending operation or evidence. */
@Serializable
data class ComposerDraft(
    val identity: SessionIdentity,
    val dataEpoch: Long,
    val conversation: UUID,
    val scope: UUID,
    val text: String,
    val useMemory: Boolean = false,
    val useDocuments: Boolean = false,
    val asOf: String = "",
) {
    init {
        require(dataEpoch >= 0 && text.length <= 8000 && asOf.length <= 128)
        require(text.toByteArray().toString(Charsets.UTF_8) == text)
    }
    override fun toString() = "ComposerDraft(redacted)"
}

interface SessionStore {
    suspend fun forgetChats(identity:SessionIdentity,epoch:Long,chats:Set<UUID>,requests:Set<UUID>) {
        throw SessionStorageException()
    }
    suspend fun places(identity:SessionIdentity,epoch:Long):PlaceBook?=null
    suspend fun savePlaces(identity:SessionIdentity,epoch:Long,expected:PlaceBook?,book:PlaceBook?){throw SessionStorageException()}
    suspend fun offlineState():OfflineState?=null
    suspend fun chooseOffline(identity:SessionIdentity,epoch:Long,conversation:UUID,scope:UUID):OfflineTarget=throw SessionStorageException()
    suspend fun replaceOffline(old:OfflineDraft?,next:OfflineDraft?) { throw SessionStorageException() }
    suspend fun promoteOffline(draft:OfflineDraft,now:Long) { throw SessionStorageException() }
    suspend fun composerDraft(identity: SessionIdentity, dataEpoch: Long): ComposerDraft? = null
    suspend fun saveComposerDraft(draft: ComposerDraft) { throw SessionStorageException() }
    val coordinationKey:String? get()=null
    /** Production implementations must compare and replace atomically. Default serves in-memory test adapters. */
    suspend fun replaceCredential(expected:StoredCredential,replacement:StoredCredential):Boolean {
        if(readCredential()?.sameRefreshCredential(expected)!=true) return false
        saveCredential(replacement); return true
    }
    suspend fun scheduleJournal(identity: SessionIdentity): ScheduleJournal? = null
    suspend fun saveScheduleOperation(identity: SessionIdentity, operation: SchedulePending) { throw SessionStorageException() }
    suspend fun removeScheduleOperation(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun edgeJournal(identity:SessionIdentity):EdgeJournal?=null
    suspend fun saveEdgeOperation(identity:SessionIdentity,operation:EdgePending) { throw SessionStorageException() }
    suspend fun removeEdgeOperation(identity:SessionIdentity,operationId:UUID) { throw SessionStorageException() }
    suspend fun saveEdgeDraft(identity:SessionIdentity,draft:EdgeLocalDraft?) { throw SessionStorageException() }
    suspend fun acknowledgeEdgeProposal(identity:SessionIdentity,id:UUID) { throw SessionStorageException() }
    suspend fun workJournal(identity: SessionIdentity): WorkJournal? = null
    suspend fun saveWorkOperation(identity: SessionIdentity, operation: WorkPending) { throw SessionStorageException() }
    suspend fun removeWorkOperation(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun reflectionJournal(identity: SessionIdentity): ReflectionJournal? = null
    suspend fun saveReflectionOperation(identity: SessionIdentity, operation: ReflectionPending) { throw SessionStorageException() }
    suspend fun removeReflectionOperation(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun curiosityJournal(identity: SessionIdentity): CuriosityJournal? = null
    suspend fun saveCuriosityOperation(identity: SessionIdentity, operation: CuriosityPending) { throw SessionStorageException() }
    suspend fun removeCuriosityOperation(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun securityJournal(identity: SessionIdentity): SecurityJournal? = null
    suspend fun saveSecurityJournal(journal: SecurityJournal) { throw SessionStorageException() }
    suspend fun removeSecurityJournal(identity: SessionIdentity, operation: UUID) { throw SessionStorageException() }
    suspend fun voiceDraft(identity: SessionIdentity): VoiceDraft? = null
    suspend fun saveVoiceDraft(draft: VoiceDraft) { throw SessionStorageException() }
    suspend fun removeVoiceDraft(identity: SessionIdentity, transcript: UUID) { throw SessionStorageException() }
    suspend fun expressionJournal(identity: SessionIdentity): ExpressionJournal? = null
    suspend fun learningJournal(identity: SessionIdentity): LearningJournal? = null
    suspend fun saveLearningJournal(journal: LearningJournal) { throw SessionStorageException() }
    suspend fun removeLearningJournal(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun saveExpressionJournal(journal: ExpressionJournal) { throw SessionStorageException() }
    suspend fun removeExpressionJournal(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun consolidationJournal(identity: SessionIdentity): ConsolidationJournal? = null
    suspend fun saveConsolidationJournal(journal: ConsolidationJournal) { throw SessionStorageException() }
    suspend fun removeConsolidationJournal(identity: SessionIdentity, jobId: UUID) { throw SessionStorageException() }
    suspend fun researchJournal(identity: SessionIdentity): ResearchJournal? = null
    suspend fun saveResearchJournal(journal: ResearchJournal) { throw SessionStorageException() }
    suspend fun removeResearchJournal(identity: SessionIdentity, runId: UUID) { throw SessionStorageException() }
    suspend fun agentJournal(identity: SessionIdentity): AgentJournal? = null
    suspend fun saveAgentJournal(journal: AgentJournal) { throw SessionStorageException() }
    suspend fun removeAgentJournal(identity: SessionIdentity, runId: UUID) { throw SessionStorageException() }
    /** Stored identity is a recovery binding, never proof that the token is still authorized. */
    suspend fun readCredential(): StoredCredential?
    /** Call only after /me and capabilities verify the owner and server. */
    suspend fun saveCredential(credential: StoredCredential)
    suspend fun clear()
    suspend fun pending(identity: SessionIdentity): PendingMessage?
    /** Must succeed before POST; a different pending reservation is never overwritten. */
    suspend fun savePending(message: PendingMessage)
    suspend fun removePending(identity: SessionIdentity, requestId: UUID)
    suspend fun memoryPending(identity: SessionIdentity): PendingMemory? = null
    /** Must commit the exact identity/scope-bound reservation before either memory POST. */
    suspend fun saveMemoryPending(pending: PendingMemory) { throw SessionStorageException() }
    suspend fun removeMemoryPending(identity: SessionIdentity, claimId: UUID) { throw SessionStorageException() }
    suspend fun documentPending(identity: SessionIdentity): PendingDocument? = null
    suspend fun saveDocumentPending(pending: PendingDocument) { throw SessionStorageException() }
    suspend fun removeDocumentPending(identity: SessionIdentity, uploadId: UUID) { throw SessionStorageException() }
    suspend fun entityPending(identity: SessionIdentity): PendingEntity? = null
    suspend fun saveEntityPending(pending: PendingEntity) { throw SessionStorageException() }
    suspend fun removeEntityPending(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun proposalPending(identity: SessionIdentity): PendingProposal? = null
    suspend fun saveProposalPending(pending: PendingProposal) { throw SessionStorageException() }
    suspend fun removeProposalPending(identity: SessionIdentity, operationId: UUID) { throw SessionStorageException() }
    suspend fun proposalDraft(identity: SessionIdentity): ProposalDraft? = null
    suspend fun saveProposalDraft(draft: ProposalDraft) { throw SessionStorageException() }
    suspend fun removeProposalDraft(identity: SessionIdentity) { throw SessionStorageException() }
}

enum class SessionStoreFailure { Unavailable, IdentityMismatch, PendingConflict, InvalidPayload }
class SessionStorageException(val failure: SessionStoreFailure = SessionStoreFailure.Unavailable) :
    IOException(when (failure) {
        SessionStoreFailure.Unavailable -> "Secure session storage is unavailable. Reconnect before sending."
        SessionStoreFailure.IdentityMismatch -> "The request belongs to a different connection. Reconnect before sending."
        SessionStoreFailure.PendingConflict -> "Resolve the existing pending request before sending another."
        SessionStoreFailure.InvalidPayload -> "The pending request cannot be stored. Check the message and time options."
    }) // No nested exception, input, credential, private text or filesystem path is exposed.

/** Only the Keystore-backed implementation is wired by production clients. */
class AndroidSessionStore(context: Context) : SessionStore by EncryptedSessionStore(
    AtomicSessionDisk(File(context.applicationContext.noBackupFilesDir, FILE_NAME)),
    AesGcmSessionCipher(AndroidSessionKeys(KEY_ALIAS)),
    BuildConfig.DEBUG,
) {
    override val coordinationKey:String=File(context.applicationContext.noBackupFilesDir,FILE_NAME).canonicalPath
    companion object {
        internal const val FILE_NAME = "ada-secure-session-v1.bin"
        internal const val KEY_ALIAS = "ada.secure-session.aes-gcm.v1"
    }
}

/** Preserves the Phase 03 token interface without introducing another persistence format. */
class SessionTokenStorageAdapter(private val sessions: SessionStore) : SecureTokenStorage {
    override suspend fun save(server: String, owner: UUID, token: String) =
        sessions.saveCredential(StoredCredential(SessionIdentity(server, owner), token))
    override suspend fun load(server: String, owner: UUID): String? =
        sessions.readCredential()?.takeIf { !it.passwordSession && it.identity == SessionIdentity(server, owner) }?.token
    override suspend fun clear() = sessions.clear()
}

@Serializable
private data class PersistedSession(
    val version: Int = 19,
    val credential: StoredCredential,
    val pending: PendingMessage? = null,
    val memoryPending: PendingMemory? = null,
    val documentPending: PendingDocument? = null,
    val entityPending: PendingEntity? = null,
    val proposalPending: PendingProposal? = null,
    val proposalDraft: ProposalDraft? = null,
    val agentJournal: AgentJournal? = null,
    val researchJournal: ResearchJournal? = null,
    val curiosityJournal: CuriosityJournal? = null,
    val scheduleJournal: ScheduleJournal? = null,
    val reflectionJournal: ReflectionJournal? = null,
    val workJournal: WorkJournal? = null,
    val edgeJournal:EdgeJournal?=null,
    val consolidationJournal: ConsolidationJournal? = null,
    val expressionJournal: ExpressionJournal? = null,
    val learningJournal: LearningJournal? = null,
    val voiceDraft: VoiceDraft? = null,
    val securityJournal: SecurityJournal? = null,
    @OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)
    @kotlinx.serialization.EncodeDefault(kotlinx.serialization.EncodeDefault.Mode.NEVER)
    val composerDraft: ComposerDraft? = null,
    @OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)
    @kotlinx.serialization.EncodeDefault(kotlinx.serialization.EncodeDefault.Mode.NEVER)
    val placeBook:PlaceBook?=null,
    val offline:OfflineState?=null,
)

internal interface SessionDisk {
    fun read(maxBytes: Int): ByteArray?
    /** Atomic commit: an interrupted write preserves the previously committed bytes. */
    fun write(bytes: ByteArray)
    fun delete()
}
internal interface SessionKeys {
    fun existing(): SecretKey?
    fun create(): SecretKey
    fun delete()
}
internal interface SessionCipher {
    fun encrypt(plaintext: ByteArray): ByteArray
    fun decrypt(ciphertext: ByteArray): ByteArray
    fun deleteKey()
}

internal class EncryptedSessionStore(
    private val disk: SessionDisk,
    private val cipher: SessionCipher,
    private val allowDebugHttp: Boolean,
) : SessionStore {
    override suspend fun replaceCredential(expected:StoredCredential,replacement:StoredCredential):Boolean = transaction {
        val previous=read() ?: return@transaction false
        if(!previous.credential.sameRefreshCredential(expected)) return@transaction false
        require(expected.identity==replacement.identity && expected.dataEpoch==replacement.dataEpoch)
        validateCredential(replacement)
        write(previous.copy(credential=replacement)); true
    }
    companion object {
        internal const val MAX_PLAINTEXT_BYTES = 1024 * 1024
        internal const val MAX_FILE_BYTES = MAX_PLAINTEXT_BYTES + 128
        // AtomicFile itself does not serialize callers. All instances in this app process share this lock.
        private val transactions = Mutex()
    }
    private val json = Json { encodeDefaults = true; explicitNulls = true; ignoreUnknownKeys = false }
    override suspend fun securityJournal(identity: SessionIdentity): SecurityJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.securityJournal }
    override suspend fun saveSecurityJournal(journal: SecurityJournal) = transaction {
        val previous = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.credential.identity != journal.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.securityJournal != null && previous.securityJournal != journal) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(securityJournal = journal))
    }
    override suspend fun removeSecurityJournal(identity: SessionIdentity, operation: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.securityJournal?.operation == operation) write(previous.copy(securityJournal = null))
    }
    private suspend fun <T> transaction(block: () -> T): T = withContext(Dispatchers.IO) {
        transactions.withLock { block() }
    }

    override suspend fun readCredential(): StoredCredential? = transaction { read()?.credential }
    override suspend fun places(identity:SessionIdentity,epoch:Long)=transaction{
        read()?.takeIf{it.credential.identity==identity && it.credential.dataEpoch==epoch}?.placeBook
    }
    override suspend fun savePlaces(identity:SessionIdentity,epoch:Long,expected:PlaceBook?,book:PlaceBook?)=transaction {
        val previous=read()
        if(previous==null || previous.credential.identity!=identity || previous.credential.dataEpoch!=epoch)
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if(previous.placeBook!=expected)throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(placeBook=book))
    }
    override suspend fun offlineState()=transaction { read()?.offline }
    override suspend fun forgetChats(identity:SessionIdentity,epoch:Long,chats:Set<UUID>,requests:Set<UUID>) = transaction {
        val saved=read() ?: throw SessionStorageException()
        if(saved.credential.identity!=identity || saved.credential.dataEpoch!=epoch)
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val next=saved.copy(
            offline=saved.offline?.takeUnless { it.target.conversation in chats },
            composerDraft=saved.composerDraft?.takeUnless { it.conversation in chats },
            voiceDraft=saved.voiceDraft?.takeUnless { it.conversationId in chats },
            agentJournal=saved.agentJournal?.takeUnless { it.conversationId in chats },
            pending=saved.pending?.takeUnless { it.conversationId in chats || it.body.request_id in requests })
        if(next!=saved) write(next)
    }
    override suspend fun chooseOffline(identity:SessionIdentity,epoch:Long,conversation:UUID,scope:UUID)=transaction {
        val saved=read() ?: throw SessionStorageException()
        if(saved.credential.identity!=identity || saved.credential.dataEpoch!=epoch)
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val previous=saved.offline
        val target=OfflineTarget(identity,epoch,previous?.target?.device ?: UUID.randomUUID(),conversation,scope)
        if(previous?.target!=target) {
            if(previous?.draft!=null) throw SessionStorageException(SessionStoreFailure.PendingConflict)
            write(saved.copy(offline=OfflineState(target)))
        }
        target
    }
    override suspend fun replaceOffline(old:OfflineDraft?,next:OfflineDraft?)=transaction {
        val saved=read() ?: throw SessionStorageException()
        val state=saved.offline ?: throw SessionStorageException()
        if(state.draft!=old || next!=null && (next.target!=state.target || saved.pending!=null ||
            old!=null && (next.createdAt!=old.createdAt || next.request==old.request)))
            throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(saved.copy(offline=state.copy(draft=next)))
    }
    override suspend fun promoteOffline(draft:OfflineDraft,now:Long)=transaction {
        val saved=read() ?: throw SessionStorageException()
        val state=saved.offline ?: throw SessionStorageException()
        if(state.draft!=draft || !draft.fresh(state.target,now) || saved.pending!=null)
            throw SessionStorageException(SessionStoreFailure.PendingConflict)
        val pending=draft.pending()
        validatePending(pending)
        write(saved.copy(pending=pending,offline=state.copy(draft=null)))
    }
    override suspend fun composerDraft(identity: SessionIdentity, dataEpoch: Long) = transaction {
        read()?.composerDraft?.takeIf { it.identity == identity && it.dataEpoch == dataEpoch }
    }

    override suspend fun saveComposerDraft(draft: ComposerDraft) = transaction {
        val saved = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (saved.credential.identity != draft.identity || saved.credential.dataEpoch != draft.dataEpoch)
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (draft.text.isEmpty() && saved.composerDraft?.conversation != draft.conversation) return@transaction
        write(saved.copy(composerDraft = draft.takeIf { it.text.isNotEmpty() }))
    }
    override suspend fun scheduleJournal(identity: SessionIdentity): ScheduleJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.scheduleJournal }
    override suspend fun saveScheduleOperation(identity: SessionIdentity, operation: SchedulePending) = transaction {
        val previous = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.credential.identity != identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val operations = previous.scheduleJournal?.operations ?: emptyList()
        val old = operations.find { it.operationId == operation.operationId }
        if (old != null && old != operation) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        val journal = ScheduleJournal(identity, if (old == null) operations + operation else operations)
        try { validateScheduleJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        write(previous.copy(scheduleJournal = journal))
    }
    override suspend fun removeScheduleOperation(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity != identity) return@transaction
        val remaining = previous.scheduleJournal?.operations?.filter { it.operationId != operationId } ?: return@transaction
        write(previous.copy(scheduleJournal = if (remaining.isEmpty()) null else ScheduleJournal(identity, remaining)))
    }
    override suspend fun edgeJournal(identity: SessionIdentity): EdgeJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.edgeJournal }
    override suspend fun saveEdgeOperation(identity: SessionIdentity, operation: EdgePending) = transaction {
        val previous = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.credential.identity != identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val operations = previous.edgeJournal?.operations ?: emptyList()
        val old = operations.find { it.operationId == operation.operationId }
        if (old != null && old != operation) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        val journal = (previous.edgeJournal ?: EdgeJournal(identity)).copy(operations = if (old == null) operations + operation else operations)
        try { validateEdgeJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        write(previous.copy(edgeJournal = journal))
    }
    override suspend fun removeEdgeOperation(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity != identity) return@transaction
        val remaining = previous.edgeJournal?.operations?.filter { it.operationId != operationId } ?: return@transaction
        write(previous.copy(edgeJournal = previous.edgeJournal?.copy(operations = remaining)))
    }
    override suspend fun saveEdgeDraft(identity:SessionIdentity,draft:EdgeLocalDraft?) = transaction {
        val previous=read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if(previous.credential.identity!=identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val journal=(previous.edgeJournal ?: EdgeJournal(identity)).copy(draft=draft)
        validateEdgeJournal(journal);write(previous.copy(edgeJournal=journal))
    }
    override suspend fun acknowledgeEdgeProposal(identity:SessionIdentity,id:UUID) = transaction {
        val previous=read() ?: return@transaction
        if(previous.credential.identity!=identity) return@transaction
        val journal=previous.edgeJournal ?: return@transaction
        write(previous.copy(edgeJournal=journal.copy(operations=journal.operations.filter{it.operationId!=id},draft=journal.draft?.takeUnless{it.proposalId==id},lastProposal=id)))
    }
    override suspend fun workJournal(identity: SessionIdentity): WorkJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.workJournal }
    override suspend fun saveWorkOperation(identity: SessionIdentity, operation: WorkPending) = transaction {
        val previous = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.credential.identity != identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val operations = previous.workJournal?.operations ?: emptyList()
        val old = operations.find { it.operationId == operation.operationId }
        if (old != null && old != operation) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        val journal = WorkJournal(identity, if (old == null) operations + operation else operations)
        try { validateWorkJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        write(previous.copy(workJournal = journal))
    }
    override suspend fun removeWorkOperation(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity != identity) return@transaction
        val remaining = previous.workJournal?.operations?.filter { it.operationId != operationId } ?: return@transaction
        write(previous.copy(workJournal = if (remaining.isEmpty()) null else WorkJournal(identity, remaining)))
    }
    override suspend fun reflectionJournal(identity: SessionIdentity): ReflectionJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.reflectionJournal }
    override suspend fun saveReflectionOperation(identity: SessionIdentity, operation: ReflectionPending) = transaction {
        val previous = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.credential.identity != identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val operations = previous.reflectionJournal?.operations ?: emptyList()
        val old = operations.find { it.operationId == operation.operationId }
        if (old != null && old != operation) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        val journal = ReflectionJournal(identity, if (old == null) operations + operation else operations)
        try { validateReflectionJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        write(previous.copy(reflectionJournal = journal))
    }
    override suspend fun removeReflectionOperation(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity != identity) return@transaction
        val remaining = previous.reflectionJournal?.operations?.filter { it.operationId != operationId } ?: return@transaction
        write(previous.copy(reflectionJournal = if (remaining.isEmpty()) null else ReflectionJournal(identity, remaining)))
    }
    override suspend fun curiosityJournal(identity: SessionIdentity): CuriosityJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.curiosityJournal }
    override suspend fun saveCuriosityOperation(identity: SessionIdentity, operation: CuriosityPending) = transaction {
        val previous = read() ?: throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.credential.identity != identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val operations = previous.curiosityJournal?.operations ?: emptyList()
        val old = operations.find { it.operationId == operation.operationId }
        if (old != null && old != operation) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        val journal = CuriosityJournal(identity, if (old == null) operations + operation else operations)
        try { validateCuriosityJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        write(previous.copy(curiosityJournal = journal))
    }
    override suspend fun removeCuriosityOperation(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity != identity) return@transaction
        val remaining = previous.curiosityJournal?.operations?.filter { it.operationId != operationId } ?: return@transaction
        write(previous.copy(curiosityJournal = if (remaining.isEmpty()) null else CuriosityJournal(identity, remaining)))
    }
    override suspend fun voiceDraft(identity: SessionIdentity): VoiceDraft? = transaction { read()?.takeIf { it.credential.identity == identity }?.voiceDraft }
    override suspend fun saveVoiceDraft(draft: VoiceDraft) = transaction {
        try { validateVoiceDraft(draft) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        val previous = read()
        if (previous == null || previous.credential.identity != draft.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        previous.voiceDraft?.let {
            val extending = !it.approved && draft.transcript.isLong() && it.transcript.isLong() &&
                it.transcript.transcript_id == draft.transcript.transcript_id &&
                it.transcript.segments == draft.transcript.segments.take(it.transcript.segments.size) &&
                it.transcript.duration_ms <= draft.transcript.duration_ms &&
                it.transcript.modelSha256 == draft.transcript.modelSha256 && it.transcript.engine_version == draft.transcript.engine_version
            if (it.conversationId != draft.conversationId || it.scopeId != draft.scopeId || (it.transcript != draft.transcript && !extending)) {
                throw SessionStorageException(SessionStoreFailure.PendingConflict)
            }
        }
        if (previous.pending?.voiceTranscript?.transcript_id == draft.transcript.transcript_id) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(voiceDraft = draft))
    }
    override suspend fun removeVoiceDraft(identity: SessionIdentity, transcript: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.voiceDraft?.transcript?.transcript_id == transcript) write(previous.copy(voiceDraft = null))
    }
    override suspend fun learningJournal(identity: SessionIdentity): LearningJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.learningJournal }
    override suspend fun saveLearningJournal(journal: LearningJournal) = transaction {
        try { validateLearningJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        val previous = read()
        if (previous == null || previous.credential.identity != journal.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.learningJournal != null && previous.learningJournal != journal) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(learningJournal = journal))
    }
    override suspend fun removeLearningJournal(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.learningJournal?.operationId == operationId) write(previous.copy(learningJournal = null))
    }
    override suspend fun expressionJournal(identity: SessionIdentity): ExpressionJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.expressionJournal }
    override suspend fun saveExpressionJournal(journal: ExpressionJournal) = transaction {
        try { validateExpressionJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        val previous = read()
        if (previous == null || previous.credential.identity != journal.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.expressionJournal != null && previous.expressionJournal != journal) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(expressionJournal = journal))
    }
    override suspend fun removeExpressionJournal(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.expressionJournal?.operationId == operationId) write(previous.copy(expressionJournal = null))
    }
    override suspend fun consolidationJournal(identity: SessionIdentity): ConsolidationJournal? = transaction { read()?.takeIf { it.credential.identity == identity }?.consolidationJournal }
    override suspend fun saveConsolidationJournal(journal: ConsolidationJournal) = transaction {
        try { validateConsolidationJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        val previous = read()
        if (previous == null || previous.credential.identity != journal.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.consolidationJournal != null && previous.consolidationJournal != journal) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(consolidationJournal = journal))
    }
    override suspend fun removeConsolidationJournal(identity: SessionIdentity, jobId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.consolidationJournal?.jobId == jobId) write(previous.copy(consolidationJournal = null))
    }
    override suspend fun researchJournal(identity: SessionIdentity): ResearchJournal? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.researchJournal
    }
    override suspend fun saveResearchJournal(journal: ResearchJournal) = transaction {
        try { validateResearchJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        val previous = read()
        if (previous == null || previous.credential.identity != journal.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        previous.researchJournal?.let { old ->
            if (old.copy(operation = null, cancelRequested = false) != journal.copy(operation = null, cancelRequested = false) || (old.cancelRequested && !journal.cancelRequested) ||
                (old.operation != null && journal.operation != null && old.operation != journal.operation)) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        }
        write(previous.copy(researchJournal = journal))
    }
    override suspend fun removeResearchJournal(identity: SessionIdentity, runId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.researchJournal?.runId == runId) write(previous.copy(researchJournal = null))
    }
    override suspend fun agentJournal(identity: SessionIdentity): AgentJournal? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.agentJournal
    }
    override suspend fun saveAgentJournal(journal: AgentJournal) = transaction {
        try { validateAgentJournal(journal) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        val previous = read()
        if (previous == null || previous.credential.identity != journal.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        previous.agentJournal?.let { old ->
            if (old.copy(operation = null) != journal.copy(operation = null) ||
                (old.operation != null && journal.operation != null && old.operation != journal.operation)) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        }
        write(previous.copy(agentJournal = journal))
    }
    override suspend fun removeAgentJournal(identity: SessionIdentity, runId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.agentJournal?.runId == runId) write(previous.copy(agentJournal = null))
    }
    override suspend fun pending(identity: SessionIdentity): PendingMessage? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.pending?.takeIf { it.identity == identity }
    }
    override suspend fun memoryPending(identity: SessionIdentity): PendingMemory? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.memoryPending?.takeIf { it.reservation.identity == identity }
    }
    override suspend fun documentPending(identity: SessionIdentity): PendingDocument? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.documentPending?.takeIf { it.identity == identity }
    }
    override suspend fun entityPending(identity: SessionIdentity): PendingEntity? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.entityPending?.takeIf { it.identity == identity }
    }
    override suspend fun proposalPending(identity: SessionIdentity): PendingProposal? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.proposalPending?.takeIf { it.identity == identity }
    }
    override suspend fun proposalDraft(identity: SessionIdentity): ProposalDraft? = transaction {
        read()?.takeIf { it.credential.identity == identity }?.proposalDraft?.takeIf { it.identity == identity }
    }
    override suspend fun saveCredential(credential: StoredCredential) = transaction {
        validateCredential(credential)
        val previous = read()
        val sameIdentity = previous?.credential?.identity == credential.identity && previous?.credential?.dataEpoch == credential.dataEpoch
        write(PersistedSession(credential = credential,
            placeBook = previous?.placeBook?.takeIf { sameIdentity },
            offline = previous?.offline?.takeIf { sameIdentity },
            composerDraft = previous?.composerDraft?.takeIf { sameIdentity },
            pending = previous?.pending?.takeIf { sameIdentity && it.identity == credential.identity },
            memoryPending = previous?.memoryPending?.takeIf { sameIdentity && it.reservation.identity == credential.identity },
            documentPending = previous?.documentPending?.takeIf { sameIdentity && it.identity == credential.identity },
            entityPending = previous?.entityPending?.takeIf { sameIdentity && it.identity == credential.identity },
            proposalPending = previous?.proposalPending?.takeIf { sameIdentity && it.identity == credential.identity },
            proposalDraft = previous?.proposalDraft?.takeIf { sameIdentity && it.identity == credential.identity },
            researchJournal = previous?.researchJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            curiosityJournal = previous?.curiosityJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            scheduleJournal = previous?.scheduleJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            reflectionJournal = previous?.reflectionJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            workJournal = previous?.workJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            edgeJournal = previous?.edgeJournal?.takeIf { sameIdentity && it.identity==credential.identity },
            agentJournal = previous?.agentJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            consolidationJournal = previous?.consolidationJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            expressionJournal = previous?.expressionJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            learningJournal = previous?.learningJournal?.takeIf { sameIdentity && it.identity == credential.identity },
            voiceDraft = previous?.voiceDraft?.takeIf { sameIdentity && it.identity == credential.identity },
            securityJournal = previous?.securityJournal?.takeIf { sameIdentity && it.identity == credential.identity },
        ))
    }
    override suspend fun savePending(message: PendingMessage) = transaction {
        validatePending(message)
        val previous = read()
        if (previous == null || previous.credential.identity != message.identity) {
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        }
        if (previous.pending != null && previous.pending != message) {
            throw SessionStorageException(SessionStoreFailure.PendingConflict)
        }
        if(message.spoken!=null && message.spoken.data_epoch!=previous.credential.dataEpoch) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        val voice = message.voiceTranscript
        if(voice?.isLong()==true && message.longDataEpoch!=previous.credential.dataEpoch) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (voice != null && previous.pending == null) {
            val draft = previous.voiceDraft
            if (draft == null || !draft.approved || draft.identity != message.identity ||
                draft.conversationId != message.conversationId || draft.scopeId != message.voiceScopeId ||
                draft.transcript != voice || draft.reviewedText != (message.longReviewedText ?: message.body.content)) {
                throw SessionStorageException(SessionStoreFailure.InvalidPayload)
            }
            if(voice.isLong() && (draft.contextText()!=message.body.content || draft.conversationStyle!=message.longConversationStyle ||
                (draft.reviewedText.codePointCount(0,draft.reviewedText.length)>4000 && draft.contextStart!=message.longContextStart))) throw SessionStorageException(SessionStoreFailure.InvalidPayload)
        }
        write(previous.copy(pending = message, voiceDraft = if (voice != null) null else previous.voiceDraft,
            composerDraft = previous.composerDraft?.takeUnless {
                voice == null && message.spoken==null && it.conversation == message.conversationId && it.text == message.body.content
            }))
    }
    override suspend fun removePending(identity: SessionIdentity, requestId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.pending?.identity == identity &&
            previous.pending.body.request_id == requestId) {
            write(previous.copy(pending = null))
        }
    }
    override suspend fun saveMemoryPending(pending: PendingMemory) = transaction {
        validateMemoryPending(pending)
        val previous = read()
        if (previous == null || previous.credential.identity != pending.reservation.identity) {
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        }
        previous.memoryPending?.let { committed ->
            if (committed.reservation != pending.reservation ||
                (committed.source != null && committed.source != pending.source)) {
                throw SessionStorageException(SessionStoreFailure.PendingConflict)
            }
        }
        write(previous.copy(memoryPending = pending))
    }
    override suspend fun removeMemoryPending(identity: SessionIdentity, claimId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.memoryPending?.reservation?.identity == identity &&
            previous.memoryPending.reservation.claimId == claimId) {
            write(previous.copy(memoryPending = null))
        }
    }
    override suspend fun saveDocumentPending(pending: PendingDocument) = transaction {
        validateDocument(pending)
        val previous = read()
        if (previous == null || previous.credential.identity != pending.identity) {
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        }
        if (previous.documentPending != null && previous.documentPending != pending) {
            throw SessionStorageException(SessionStoreFailure.PendingConflict)
        }
        write(previous.copy(documentPending = pending))
    }
    override suspend fun removeDocumentPending(identity: SessionIdentity, uploadId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.documentPending?.identity == identity &&
            previous.documentPending.uploadId == uploadId) write(previous.copy(documentPending = null))
    }
    override suspend fun saveEntityPending(pending: PendingEntity) = transaction {
        validateEntityPending(pending)
        val previous = read()
        if (previous == null || previous.credential.identity != pending.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.entityPending != null && previous.entityPending != pending) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(entityPending = pending))
    }
    override suspend fun removeEntityPending(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.entityPending?.identity == identity && previous.entityPending.operationId == operationId) write(previous.copy(entityPending = null))
    }
    override suspend fun clear() = transaction { destroy() }
    override suspend fun saveProposalPending(pending: PendingProposal) = transaction {
        validateProposalPending(pending)
        val previous = read()
        if (previous == null || previous.credential.identity != pending.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        if (previous.proposalPending != null && previous.proposalPending != pending) throw SessionStorageException(SessionStoreFailure.PendingConflict)
        write(previous.copy(proposalPending = pending))
    }
    override suspend fun removeProposalPending(identity: SessionIdentity, operationId: UUID) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity && previous.proposalPending?.operationId == operationId) write(previous.copy(proposalPending = null))
    }
    override suspend fun saveProposalDraft(draft: ProposalDraft) = transaction {
        validateProposalDraft(draft)
        val previous = read()
        if (previous == null || previous.credential.identity != draft.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        write(previous.copy(proposalDraft = draft))
    }
    override suspend fun removeProposalDraft(identity: SessionIdentity) = transaction {
        val previous = read() ?: return@transaction
        if (previous.credential.identity == identity) write(previous.copy(proposalDraft = null))
    }

    private fun validateCredential(credential: StoredCredential) {
        if (ConnectionCredential.parse(credential.identity.server, credential.token, allowDebugHttp) == null) {
            throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
        }
    }
    private fun validatePending(message: PendingMessage) {
        message.spoken?.let {
            if(message.voiceTranscript!=null || !it.valid(message.body)) throw SessionStorageException(SessionStoreFailure.InvalidPayload)
        }
        if (message.voiceTranscript?.isLong() == true) {
            try { longVoiceRequest(message) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        } else if (message.longReviewedText != null || message.longDataEpoch != null || message.longContextStart != 0) throw SessionStorageException(SessionStoreFailure.InvalidPayload)

        if ((message.voiceTranscript == null) != (message.voiceScopeId == null)) throw SessionStorageException(SessionStoreFailure.InvalidPayload)
        message.voiceTranscript?.let {
            try { validateTranscript(it) } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        }
        val body = message.body
        val content = body.content
        var index = 0
        while (index < content.length) {
            val char = content[index]
            if (char.isHighSurrogate()) {
                if (index + 1 >= content.length || !content[index + 1].isLowSurrogate()) {
                    throw SessionStorageException(SessionStoreFailure.InvalidPayload)
                }
                index += 2
            } else {
                if (char.isLowSurrogate() || char == '\u0000') throw SessionStorageException(SessionStoreFailure.InvalidPayload)
                index++
            }
        }
        if (content.isBlank() || content.codePointCount(0, content.length) !in 1..4000) {
            throw SessionStorageException(SessionStoreFailure.InvalidPayload)
        }
        body.as_of?.let {
            try {
                if (it.length > 64 || OffsetDateTime.parse(it).nano % 1_000_000 != 0) {
                    throw SessionStorageException(SessionStoreFailure.InvalidPayload)
                }
            } catch (_: Exception) { throw SessionStorageException(SessionStoreFailure.InvalidPayload) }
        }
    }

    private fun read(): PersistedSession? {
        var plaintext: ByteArray? = null
        try {
            val bytes = disk.read(MAX_FILE_BYTES) ?: return null
            plaintext = cipher.decrypt(bytes)
            if (plaintext.size > MAX_PLAINTEXT_BYTES) throw IOException("Invalid session record")
            val snapshot = json.decodeFromString<PersistedSession>(plaintext.toString(Charsets.UTF_8))
            if (snapshot.version < 10 && (snapshot.voiceDraft != null || snapshot.pending?.voiceTranscript != null || snapshot.pending?.voiceScopeId != null)) throw IOException("Unsupported session record")
            if (snapshot.version !in 1..23 || (snapshot.version<23 && snapshot.placeBook!=null) || (snapshot.version<22 && snapshot.offline!=null) || (snapshot.version<21 && snapshot.pending?.spoken!=null) || (snapshot.version < 20 && snapshot.composerDraft != null) || (snapshot.version < 19 && (snapshot.credential.refreshPending || snapshot.credential.loginSessionId!=null || snapshot.voiceDraft?.transcript?.isLong() == true || snapshot.pending?.voiceTranscript?.isLong() == true)) || (snapshot.version < 18 && (snapshot.edgeJournal != null || snapshot.documentPending?.mediaType == "application/pdf")) || (snapshot.version < 17 && snapshot.workJournal != null) || (snapshot.version < 16 && snapshot.reflectionJournal != null) || (snapshot.version < 15 && snapshot.scheduleJournal != null) || (snapshot.version < 14 && snapshot.curiosityJournal != null) || (snapshot.version < 13 && snapshot.researchJournal != null) || (snapshot.version < 12 && snapshot.credential.passwordSession) || (snapshot.version < 11 && snapshot.securityJournal != null) || (snapshot.version == 1 && snapshot.memoryPending != null) ||
                (snapshot.version < 3 && snapshot.documentPending != null) || (snapshot.version < 4 && snapshot.entityPending != null) ||
                (snapshot.version < 5 && (snapshot.proposalPending != null || snapshot.proposalDraft != null)) || (snapshot.version < 6 && snapshot.agentJournal != null) || (snapshot.version < 7 && snapshot.consolidationJournal != null) || (snapshot.version < 8 && snapshot.expressionJournal != null) || (snapshot.version < 9 && snapshot.learningJournal != null)) {
                throw IOException("Unsupported session record")
            }
            validateCredential(snapshot.credential)
            snapshot.offline?.let {
                if(it.target.identity!=snapshot.credential.identity || it.target.epoch!=snapshot.credential.dataEpoch ||
                    (it.draft!=null && it.draft.request==snapshot.pending?.body?.request_id)) throw IOException("Offline binding")
            }
            snapshot.composerDraft?.let {
                if (it.identity != snapshot.credential.identity || it.dataEpoch != snapshot.credential.dataEpoch)
                    throw IOException("Mismatched draft")
            }
            snapshot.scheduleJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateScheduleJournal(it)
            }
            snapshot.edgeJournal?.let { require(it.identity==snapshot.credential.identity);validateEdgeJournal(it) }
            snapshot.workJournal?.let {
                if (it.identity != snapshot.credential.identity) throw SessionStorageException(SessionStoreFailure.IdentityMismatch)
                validateWorkJournal(it)
            }
            snapshot.reflectionJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateReflectionJournal(it)
            }
            snapshot.curiosityJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateCuriosityJournal(it)
            }
            if (snapshot.securityJournal?.identity?.let { it != snapshot.credential.identity } == true) throw IOException("Invalid session binding")
            snapshot.voiceDraft?.let {
                if (it.identity != snapshot.credential.identity || snapshot.pending?.voiceTranscript?.transcript_id == it.transcript.transcript_id) throw IOException("Invalid session binding")
                validateVoiceDraft(it)
            }
            snapshot.pending?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                if(it.spoken!=null && it.spoken.data_epoch!=snapshot.credential.dataEpoch) throw IOException("Invalid spoken binding")
                validatePending(it)
            }
            snapshot.memoryPending?.let {
                if (it.reservation.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateMemoryPending(it)
            }
            snapshot.documentPending?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateDocument(it)
            }
            snapshot.entityPending?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateEntityPending(it)
            }
            snapshot.proposalPending?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateProposalPending(it)
            }
            snapshot.proposalDraft?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateProposalDraft(it)
            }
            snapshot.researchJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateResearchJournal(it)
            }
            snapshot.agentJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateAgentJournal(it)
            }
            snapshot.consolidationJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateConsolidationJournal(it)
            }
            snapshot.expressionJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateExpressionJournal(it)
            }
            snapshot.learningJournal?.let {
                if (it.identity != snapshot.credential.identity) throw IOException("Invalid session binding")
                validateLearningJournal(it)
            }
            return snapshot
        } catch (error: Exception) {
            if (error is CancellationException) throw error
            // Key loss, tampering and unknown local formats fail closed: reconnect, never replay.
            destroy()
            return null
        } finally { plaintext?.fill(0) }
    }
    private fun write(snapshot: PersistedSession) {
        var plaintext: ByteArray? = null
        try {
            plaintext = json.encodeToString(snapshot.copy(version = if(snapshot.placeBook!=null) 23 else if(snapshot.offline!=null) 22 else if(snapshot.pending?.spoken!=null) 21 else if (snapshot.composerDraft == null) 19 else 20)).toByteArray(Charsets.UTF_8)
            if (plaintext.size > MAX_PLAINTEXT_BYTES) throw SessionStorageException(SessionStoreFailure.InvalidPayload)
            val ciphertext = cipher.encrypt(plaintext)
            if (ciphertext.size > MAX_FILE_BYTES) throw SessionStorageException(SessionStoreFailure.InvalidPayload)
            disk.write(ciphertext)
        } catch (error: Exception) {
            if (error is CancellationException || error is SessionStorageException) throw error
            throw SessionStorageException()
        } finally { plaintext?.fill(0) }
    }
    private fun destroy() {
        var failed = false
        try { disk.delete() } catch (_: Exception) { failed = true }
        // Crypto-shredding also protects an undeletable damaged record. No key read is required.
        try { cipher.deleteKey() } catch (_: Exception) { failed = true }
        if (failed) throw SessionStorageException()
    }
}

internal class AndroidSessionKeys(private val alias: String) : SessionKeys {
    private fun store() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    override fun existing(): SecretKey? = store().getKey(alias, null) as? SecretKey
    override fun create(): SecretKey = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
        init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
            .setUserAuthenticationRequired(false)
            .build())
    }.generateKey()
    override fun delete() { store().deleteEntry(alias) }
}

internal class AesGcmSessionCipher(private val keys: SessionKeys) : SessionCipher {
    private val header = byteArrayOf(0x41, 0x44, 0x41, 0x53, 0x01)
    override fun encrypt(plaintext: ByteArray): ByteArray {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, keys.existing() ?: keys.create())
        cipher.updateAAD(header)
        val iv = cipher.iv
        require(iv.size == 12) { "Invalid session IV" }
        return header + iv + cipher.doFinal(plaintext)
    }
    override fun decrypt(ciphertext: ByteArray): ByteArray {
        require(ciphertext.size >= header.size + 12 + 16 && ciphertext.copyOfRange(0, header.size).contentEquals(header)) {
            "Invalid encrypted session"
        }
        val key = keys.existing() ?: throw IOException("Session key is unavailable")
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, ciphertext.copyOfRange(header.size, header.size + 12)))
        cipher.updateAAD(header)
        return cipher.doFinal(ciphertext, header.size + 12, ciphertext.size - header.size - 12)
    }
    override fun deleteKey() = keys.delete()
}

internal class AtomicSessionDisk(private val file: File) : SessionDisk {
    private val atomic = AtomicFile(file)
    override fun read(maxBytes: Int): ByteArray? {
        if (!file.exists() && !File(file.path + ".bak").exists()) return null
        atomic.openRead().use { stream ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(4096)
            while (true) {
                val count = stream.read(buffer)
                if (count < 0) break
                if (output.size() + count > maxBytes) throw IOException("Session file bound exceeded")
                output.write(buffer, 0, count)
            }
            return output.toByteArray()
        }
    }
    override fun write(bytes: ByteArray) {
        var stream: FileOutputStream? = null
        try {
            stream = atomic.startWrite()
            stream.write(bytes)
            stream.fd.sync() // A failed fsync prevents network submission by throwing to the caller.
            atomic.finishWrite(stream)
            stream = null // finishWrite owns/closed it; post-commit failures must not remove the committed record.
            val directory = Os.open(checkNotNull(file.parentFile).path, OsConstants.O_RDONLY, 0)
            try { Os.fsync(directory) } finally { Os.close(directory) }
            // AtomicFile may log a rename error instead of throwing. Verify the committed ciphertext.
            if (!MessageDigest.isEqual(read(EncryptedSessionStore.MAX_FILE_BYTES), bytes)) {
                throw IOException("Session commit failed")
            }
        } catch (error: Exception) {
            stream?.let { atomic.failWrite(it) }
            throw error
        }
    }
    override fun delete() {
        atomic.delete()
        if (listOf(file, File(file.path + ".bak"), File(file.path + ".new")).any { it.exists() }) {
            throw IOException("Session file removal failed")
        }
    }
}
