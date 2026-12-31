package dev.ada.assistant.data

import java.util.UUID
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

private class SpokenDisk:SessionDisk {
    var data:ByteArray?=null
    override fun read(maxBytes:Int)=data?.copyOf()
    override fun write(bytes:ByteArray){data=bytes.copyOf()}
    override fun delete(){data=null}
}
private class SpokenKey:SessionKeys {
    private var key:SecretKey?=null
    override fun existing()=key
    override fun create()=KeyGenerator.getInstance("AES").apply{init(256)}.generateKey().also{key=it}
    override fun delete(){key=null}
}
class HandsFreeTest {
    @Test fun cannotPromoteOrCrossEpochAfterDeath()=runTest {
        val disk=SpokenDisk()
        val crypto=AesGcmSessionCipher(SpokenKey())
        val store=EncryptedSessionStore(disk,crypto,true)
        val owner=SessionIdentity("https://fixture.invalid/",UUID.randomUUID())
        store.saveCredential(StoredCredential(owner,"fixture"))
        val lease=WakeLease(UUID.randomUUID(),UUID.randomUUID(),0)
        val spoken=lease.turn(UUID.randomUUID(),"A synthetic spoken request",2200)
        val pending=PendingMessage(owner,UUID.randomUUID(),ChatInputDto(spoken.request_id,spoken.content,use_memory=false),spoken=spoken)
        for(bad in listOf(pending.copy(body=pending.body.copy(use_memory=true)),pending.copy(spoken=spoken.copy(transcript="Other")),pending.copy(spoken=spoken.copy(data_epoch=3)))) {
            try { store.savePending(bad);fail() } catch(_:SessionStorageException){}
        }
        store.savePending(pending)
        assertFalse(disk.data!!.decodeToString().contains(spoken.content))
        assertEquals(pending,EncryptedSessionStore(disk,crypto,true).pending(owner))
    }
    @Test fun lockAndSilenceAndShortRequestsStayPrivate(){
        val trial=HandsFreeGate(true,true,true,true,true,true)
        assertTrue(trial.mayListen())
        assertFalse(trial.copy(unlocked=false).mayListen())
        assertFalse(trial.copy(verified=false).mayListen())
        assertFalse(trial.copy(privateDisplay=false).mayListen())
        assertFalse(trial.copy(foreground=false).mayListen())
        assertFalse(trial.copy(optIn=false).mayListen())
        assertFalse(trial.copy(idle=false).mayListen())
        for(text in listOf("","go","my calendar","check Gmail","send a message","stop listening","x".repeat(4096))) assertFalse(eligibleSpoken(text))
        assertTrue(eligibleSpoken("Explain a triangle"))
        assertEquals("drop",captureDeadline(8001,null))
        assertEquals("finish",captureDeadline(6100,1000))
        assertEquals("wait",captureDeadline(5400,500))
    }
}