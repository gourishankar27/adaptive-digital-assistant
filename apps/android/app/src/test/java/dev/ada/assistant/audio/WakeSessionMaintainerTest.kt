package dev.ada.assistant.audio

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class WakeSessionMaintainerTest {
    private val row = adaJson.decodeFromString<ConversationDto>(fixture("conversation-current.json"))
    private val identity = SessionIdentity("https://ada.test/",UUID.randomUUID())
    private val grant = WakeAuthority.Grant(identity,row.id,row.scope_id,0,1000,true,offlineAllowed=true)
    private var saved: StoredCredential? = StoredCredential(identity,"synthetic-local")
    private var me: ApiResult<MeDto> = ApiResult.Success(MeDto(identity.owner,"Demo"))
    private var conversation: ApiResult<ConversationDto> = ApiResult.Success(row)
    private val calls = mutableListOf<String>()

    private inline fun <reified T> denyOtherCalls() = java.lang.reflect.Proxy.newProxyInstance(
        T::class.java.classLoader,arrayOf(T::class.java)
    ) { _,method,_ -> throw AssertionError("Unexpected call: ${method.name}") } as T

    private val store = object : SessionStore by denyOtherCalls<SessionStore>() {
        override val coordinationKey: String? = null
        override suspend fun readCredential() = saved
    }
    private val api = object : AdaApi by denyOtherCalls<AdaApi>() {
        override suspend fun me(connection:ConnectionCredential):ApiResult<MeDto> {
            calls += "me"
            return me
        }
        override suspend fun conversation(connection:ConnectionCredential,id:UUID):ApiResult<ConversationDto> {
            calls += "conversation"
            return conversation
        }
    }
    private val sessions = WakeSessionMaintainer(api,store,false)

    @Test fun offlineReconnectVerifiesBothReadsWithoutSubmission() = runTest {
        me = ApiResult.Failure(ApiFailure.Unreachable)
        assertEquals(WakeCheck.Offline,sessions.verify(grant))
        assertEquals(listOf("me"),calls)
        me = ApiResult.Success(MeDto(identity.owner,"Demo"))
        conversation = ApiResult.Failure(ApiFailure.Timeout)
        assertEquals(WakeCheck.Offline,sessions.verify(grant))
        conversation = ApiResult.Success(row)
        val ready = sessions.verify(grant.copy(suspended = true)) as WakeCheck.Verified
        assertFalse(ready.grant.suspended)
        assertEquals(grant.leaseId,ready.grant.leaseId)
        assertEquals(listOf("me","me","conversation","me","conversation"),calls)
    }

    @Test fun revocationOwnerScopeEpochAndTlsFailClosed() = runTest {
        for (reason in listOf(ApiFailure.Unauthorized,ApiFailure.Forbidden,ApiFailure.Tls,ApiFailure.NotFound)) {
            me = ApiResult.Failure(reason)
            assertEquals(WakeCheck.Revoked,sessions.verify(grant))
        }
        me = ApiResult.Success(MeDto(identity.owner,"Demo",1))
        assertEquals(WakeCheck.Revoked,sessions.verify(grant))
        me = ApiResult.Success(MeDto(UUID.randomUUID(),"Demo"))
        assertEquals(WakeCheck.Revoked,sessions.verify(grant))
        me = ApiResult.Success(MeDto(identity.owner,"Demo"))
        conversation = ApiResult.Success(row.copy(scope_id = UUID.randomUUID()))
        assertEquals(WakeCheck.Revoked,sessions.verify(grant))
        saved = null
        assertEquals(WakeCheck.Revoked,sessions.verify(grant))
        saved = StoredCredential(identity,"synthetic-local",0,true,true,UUID.randomUUID())
        assertEquals(WakeCheck.Revoked,sessions.verify(grant))
    }
}
