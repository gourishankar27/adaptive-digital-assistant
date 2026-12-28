package dev.ada.assistant.audio

import dev.ada.assistant.data.*

sealed interface WakeCheck {
    data class Verified(val grant: WakeAuthority.Grant) : WakeCheck
    data object Offline : WakeCheck
    data object Revoked : WakeCheck
    data object UiRotating : WakeCheck
}

/** Only authentication and owned conversation metadata. No transcript or content calls. */
class WakeSessionMaintainer(private val api: AdaApi, private val store: SessionStore, private val debug: Boolean) {
    private val rotations = PasswordRefreshCoordinator.forStore(store)

    private fun classify(error: ApiFailure) = when (error) {
        ApiFailure.Dns, ApiFailure.Timeout, ApiFailure.Unreachable, ApiFailure.ServerNotReady,
        ApiFailure.Http(503), is ApiFailure.Busy -> WakeCheck.Offline
        else -> WakeCheck.Revoked
    }

    suspend fun verify(grant: WakeAuthority.Grant): WakeCheck {
        val saved = store.readCredential() ?: return WakeCheck.Revoked
        if (saved.identity != grant.identity || saved.dataEpoch != grant.dataEpoch ||
            (grant.sessionId != null && saved.loginSessionId != grant.sessionId)) return WakeCheck.Revoked

        val token: String
        val expires: Long
        var sessionId = saved.loginSessionId
        if (saved.passwordSession) {
            when (val refreshed = rotations.refresh(api,store,saved,debug,background = true)) {
                is ApiResult.Failure -> {
                    if (refreshed.reason is ApiFailure.Busy &&
                        refreshed.refreshDelivery == RefreshDelivery.UiOwnsRotation && !saved.refreshPending)
                        return WakeCheck.UiRotating
                    return if (refreshed.refreshDelivery == RefreshDelivery.NotSent)
                        classify(refreshed.reason) else WakeCheck.Revoked
                }
                is ApiResult.Success -> {
                    token = refreshed.value.access_token
                    expires = minOf(refreshed.value.access_expires_at,refreshed.value.expires_at)
                    sessionId = refreshed.value.session_id
                }
            }
        } else {
            token = saved.token
            expires = System.currentTimeMillis() + 120000
        }
        val access = ConnectionCredential.parse(grant.identity.server,token,debug) ?: return WakeCheck.Revoked
        access.dataEpoch = grant.dataEpoch
        when (val me = api.me(access)) {
            is ApiResult.Failure -> return classify(me.reason)
            is ApiResult.Success -> if (me.value.id != grant.identity.owner ||
                me.value.data_epoch != grant.dataEpoch) return WakeCheck.Revoked
        }
        when (val conversation = api.conversation(access,grant.conversation)) {
            is ApiResult.Failure -> return classify(conversation.reason)
            is ApiResult.Success -> if (conversation.value.id != grant.conversation ||
                conversation.value.scope_id != grant.scope) return WakeCheck.Revoked
        }
        val latest = store.readCredential() ?: return WakeCheck.Revoked
        if (latest.identity != grant.identity || latest.dataEpoch != grant.dataEpoch ||
            latest.loginSessionId != sessionId || latest.refreshPending ||
            latest.passwordSession != saved.passwordSession ||
            (!saved.passwordSession && latest.token != saved.token)) return WakeCheck.Revoked
        return WakeCheck.Verified(grant.copy(expiresAt = expires,sessionId = sessionId,suspended = false))
    }
}
