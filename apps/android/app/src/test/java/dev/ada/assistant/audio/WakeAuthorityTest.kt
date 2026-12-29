package dev.ada.assistant.audio

import dev.ada.assistant.data.SessionIdentity
import java.util.UUID
import org.junit.Assert.*
import org.junit.After
import org.junit.Test

class WakeAuthorityTest {
    @Test fun localWakeSurvivesOutageButPrivateGrantDoesNot() {
        val original = grant().copy(offlineAllowed = true)
        WakeAuthority.arm(original, 1000)
        assertTrue(WakeAuthority.offline(original))
        assertNull(WakeAuthority.current(1100))
        val local = WakeAuthority.listener(9_000_000)!!
        assertTrue(local.suspended)
        assertFalse(WakeAuthority.extend(original, original.copy(expiresAt = 12000), 1100))
        assertFalse(WakeAuthority.verified(local, local.copy(scope = UUID.randomUUID(), expiresAt = 12000), 3000))
        assertTrue(WakeAuthority.verified(local, local.copy(suspended = false, expiresAt = 12000), 3000))
        assertNotNull(WakeAuthority.current(4000))
        assertFalse(WakeAuthority.offline(local))
        assertNotNull(WakeAuthority.current(4000))
        WakeAuthority.revoke()
        assertNull(WakeAuthority.listener(4001))
        assertFalse(WakeAuthority.verified(local,original.copy(expiresAt=12000),4001))
    }

    @Test fun noOfflineListeningByDefaultAndOldStopCannotDisarmReplacement() {
        val old = grant()
        WakeAuthority.arm(old,1000)
        assertFalse(WakeAuthority.offline(old))
        assertNull(WakeAuthority.listener(1100))
        val next = grant()
        WakeAuthority.arm(next,1000)
        WakeAuthority.revokeLease(old.leaseId)
        assertEquals(next,WakeAuthority.current(1100))
        assertFalse(WakeAuthority.extend(next,next.copy(offlineAllowed=true),1100))
        assertNull(WakeAuthority.listener(2001))
    }

    @Test fun aDroppedConnectionKeepsAnOrdinaryGrantOnlyUntilItsVerifiedExpiry() {
        val value = grant()
        WakeAuthority.arm(value,1000)
        assertTrue(WakeAuthority.unreachable(value,1100))
        assertEquals(value,WakeAuthority.current(1999))
        assertFalse(WakeAuthority.expired(value.leaseId,1999))
        assertNull(WakeAuthority.listener(2000))
        assertFalse(WakeAuthority.unreachable(value,2000))
        assertTrue(WakeAuthority.expired(value.leaseId,2000))
        assertFalse(WakeAuthority.expired(UUID.randomUUID(),2000))
        assertFalse(WakeAuthority.verified(value,value.copy(expiresAt=9000),2001))
        WakeAuthority.revoke()
        assertFalse("Signing out is not an outage",WakeAuthority.expired(value.leaseId,2000))
    }

    @Test fun offlineTrialStillSuspendsPrivateUseWhenUnreachable() {
        val value = grant().copy(offlineAllowed = true)
        WakeAuthority.arm(value,1000)
        assertTrue(WakeAuthority.unreachable(value,1100))
        assertNull(WakeAuthority.current(1100))
        assertTrue(WakeAuthority.listener(1100)!!.suspended)
        assertFalse(WakeAuthority.expired(value.leaseId,9000))
    }

    private fun grant()=WakeAuthority.Grant(SessionIdentity("https://ada.test/",UUID.randomUUID()),UUID.randomUUID(),UUID.randomUUID(),0,2000,true,UUID.randomUUID())
    @After fun clear() { WakeAuthority.stopped=null; WakeAuthority.revoke() }
    @Test fun extensionPreservesLeaseOwnerScopeEpochAndSessionFamily() {
        val original=grant(); WakeAuthority.arm(original,1000)
        for(changed in listOf(original.copy(leaseId=UUID.randomUUID()),original.copy(conversation=UUID.randomUUID()),original.copy(scope=UUID.randomUUID()),original.copy(dataEpoch=1),original.copy(sessionId=UUID.randomUUID()),original.copy(persistent=false))) {
            assertFalse(WakeAuthority.extend(original,changed.copy(expiresAt=5000),1000))
        }
        assertTrue(WakeAuthority.extend(original,original.copy(expiresAt=5000),1000))
        assertEquals(original.leaseId,WakeAuthority.current(2500)!!.leaseId)
    }
    @Test fun revokedExpiredOrReplacedLeaseCannotBeResurrectedByLateHttp() {
        val original=grant(); WakeAuthority.arm(original,1000); WakeAuthority.revoke()
        assertFalse(WakeAuthority.extend(original,original.copy(expiresAt=5000),1000))
        WakeAuthority.arm(original,1000)
        assertFalse(WakeAuthority.extend(original,original.copy(expiresAt=5000),2001))
        val replacement=grant(); WakeAuthority.arm(replacement,1000)
        assertFalse(WakeAuthority.extend(original,original.copy(expiresAt=5000),1000))
        assertEquals(replacement.leaseId,WakeAuthority.current(1000)!!.leaseId)
    }
}
